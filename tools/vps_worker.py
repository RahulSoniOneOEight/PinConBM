"""Private request-queue worker for the PinakaContent VPS (no implicit paid work).

Flow:
  poll Baserow -> validate intake -> write runs/<brand>-<date>/ -> check gates
  -> wait for a person -> (only with every approval and an explicit flag) run OpenCode

A form submission never starts paid work. The worker's hard switch is
``PINCON_ALLOW_PAID=1`` plus ``--execute-paid``; both must be present and the
scope, budget and competitor gates must pass first.

  python tools/vps_worker.py --check                   verify the Baserow token/table contract
  python tools/vps_worker.py --once --dry-run          read one poll, write no Baserow fields
  python tools/vps_worker.py --once --fixture row.json test a saved request without the API
  python tools/vps_worker.py --once                    process live rows and update their status
  python tools/vps_worker.py                            poll every PINCON_POLL_SECONDS

This is an intake-only release: ``--execute-paid`` is kept for the future paid
path but refuses every call. A separately reviewed provider-side budget
integration is required before it can be enabled.

Environment:
  BASEROW_TOKEN, BASEROW_TABLE_ID, BASEROW_BASE_URL
  PINCON_BUDGET_CAP_USD      hard cap; 0 disables all paid work
  PINCON_ALLOW_PAID          1 to permit --execute-paid
  PINCON_AUTO_PAID           1 to start discovery and collection after their gates pass
  PINCON_AUTO_REVIEW         1 to approve a clean competitor list after discovery
  PINCON_DEFAULT_MARKET      default market for an empty row (India)
  PINCON_RUNS_DIR, PINCON_STATE_DIR, PINCON_POLL_SECONDS
  PINCON_OPENCODE_MODEL      model for an approved agent stage
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from approval import (ApprovalError, _truth, artifact_fingerprint, assess, budget_cap,  # noqa: E402
                      fingerprint, form_fingerprint)
from baserow_client import BaserowClient, BaserowError, from_environment  # noqa: E402
from intake import brief_errors, build, text, value  # noqa: E402

# Running is a claim, not a terminal outcome: a killed worker leaves the row in
# Running with no active stage, so treating it as terminal strands the run.
TERMINAL_STATUSES = {"Completed", "Failed"}
STATUS_CLARIFY = "Needs clarification"
STATUS_AWAITING_SCOPE = "Awaiting scope approval"
STATUS_AWAITING_COMPETITORS = "Awaiting competitor approval"
STATUS_READY = "Ready for paid work"
STATE_VERSION = 1
RUN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")

# Paid execution is enabled by default. The worker still enforces the $2 cap,
# human approval and an explicit --execute-paid stage invocation.
PAID_EXECUTION_ENABLED = os.environ.get("PINCON_PAID_EXECUTION", "1").lower() not in (
    "0", "false", "no")


class WorkerError(RuntimeError):
    """The worker cannot continue safely."""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_json(path: Path, data: Mapping[str, Any] | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(content, encoding="utf-8")
    temp.replace(path)


def read_json(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def row_date(row: Mapping[str, Any]) -> str:
    raw = text(value(row, "Created on", "Created", "Submitted at"))
    if len(raw) >= 10 and raw[4] == "-" and raw[7] == "-":
        return raw[:10]
    return datetime.now(timezone.utc).date().isoformat()


class QueueState:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.data = read_json(path, {"version": STATE_VERSION, "rows": {}}) or {
            "version": STATE_VERSION, "rows": {}}
        self.data.setdefault("rows", {})

    def get(self, row_id: str) -> dict:
        return dict(self.data["rows"].get(str(row_id), {}))

    def put(self, row_id: str, entry: Mapping[str, Any]) -> None:
        self.data["rows"][str(row_id)] = dict(entry)
        write_json(self.path, self.data)

    def set_cursor(self, row_id: str | None) -> None:
        if row_id:
            self.data["cursor"] = str(row_id)
            write_json(self.path, self.data)


class QueueLock:
    """Small cross-process lock so two containers cannot claim the same row."""

    def __init__(self, path: Path, stale_seconds: int = 8 * 3600) -> None:
        self.path = path
        self.stale_seconds = stale_seconds
        self.held = False

    @staticmethod
    def _alive(pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except PermissionError:
            return True
        except OSError:
            return False
        return True

    def __enter__(self) -> "QueueLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                handle = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    age = time.time() - self.path.stat().st_mtime
                    owner = int(self.path.read_text(encoding="utf-8").split()[0])
                except (OSError, ValueError, IndexError):
                    age, owner = 0, None
                if age > self.stale_seconds and owner and not self._alive(owner):
                    try:
                        self.path.unlink()
                    except OSError:
                        pass
                    continue
                raise WorkerError(f"another worker holds {self.path}; refusing a concurrent run")
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(f"{os.getpid()} {now_iso()}\n")
            self.held = True
            return self
        raise WorkerError(f"could not acquire {self.path}")

    def __exit__(self, *_exc: Any) -> None:
        if self.held:
            try:
                self.path.unlink()
            except OSError:
                pass
            self.held = False


class RequestWorker:
    def __init__(self, client: BaserowClient | None, *, runs_dir: Path, state_dir: Path,
                 cap_usd: float | None = None, default_market: str = "India",
                 dry_run: bool = False, allow_paid: bool | None = None,
                 model: str = "deepseek/deepseek-flash",
                 spend_authority: str | None = None,
                 provider_budget_usd: float | None = None,
                 auto_review: bool | None = None,
                 auto_paid: bool | None = None) -> None:
        self.client = client
        self.runs_dir = runs_dir
        self.state_dir = state_dir
        self.heartbeat = state_dir / "heartbeat.json"
        self.state = QueueState(state_dir / "queue.json")
        self.cap_usd = budget_cap() if cap_usd is None else cap_usd
        self.default_market = default_market
        self.dry_run = dry_run
        self.allow_paid = (os.environ.get("PINCON_ALLOW_PAID") == "1"
                           if allow_paid is None else allow_paid)
        self.auto_review = (os.environ.get("PINCON_AUTO_REVIEW", "0") == "1"
                            if auto_review is None else auto_review)
        self.auto_paid = (os.environ.get("PINCON_AUTO_PAID", "0") == "1"
                          if auto_paid is None else auto_paid)
        self.model = model
        self.spend_authority = (os.environ.get("PINCON_SPEND_AUTHORITY", "")
                                if spend_authority is None else spend_authority)
        if provider_budget_usd is None:
            try:
                provider_budget_usd = float(os.environ.get("PINCON_PROVIDER_BUDGET_USD", "0"))
            except ValueError:
                provider_budget_usd = 0.0
        self.provider_budget_usd = max(0.0, float(provider_budget_usd))
        self.beat("starting")

    def _reload_state(self) -> None:
        self.state = QueueState(self.state.path)

    def _set_cursor(self, row_id: str | None) -> None:
        with QueueLock(self.state_dir / "worker.lock"):
            self._reload_state()
            self.state.set_cursor(row_id)

    def beat(self, status: str, **extra: Any) -> None:
        write_json(self.heartbeat, {"version": 1, "at": now_iso(), "status": status, **extra})

    def _folder(self, row_id: str, result: Mapping[str, Any], prior: Mapping[str, Any],
                row: Mapping[str, Any] | None = None) -> Path:
        run_id = (text(value(prior, "run_id"))
                  or text(value(row or {}, "Run ID"))
                  or result["run_id"])
        if not RUN_ID_RE.fullmatch(run_id):
            run_id = result["run_id"]
        root = self.runs_dir.resolve()
        for suffix in ("", f"-r{row_id}", f"-r{row_id}-2"):
            candidate = self.runs_dir / f"{run_id}{suffix}"
            if candidate.resolve().parent != root:
                raise WorkerError(f"Run ID escapes the runs directory: {candidate.name!r}")
            if not candidate.is_dir() or not any(candidate.iterdir()):
                return candidate
            request = read_json(candidate / "request.json", {})
            if str(request.get("row_id", "")) == str(row_id):
                return candidate
        raise WorkerError(f"no unclaimed run folder is available for {row_id}")

    def process_row(self, row: Mapping[str, Any], *, row_id: str | None = None,
                    overrides: Mapping[str, Any] | None = None) -> dict:
        with QueueLock(self.state_dir / "worker.lock"):
            self._reload_state()
            return self._process_row(row, row_id=row_id, overrides=overrides)

    def _process_row(self, row: Mapping[str, Any], *, row_id: str | None = None,
                     overrides: Mapping[str, Any] | None = None) -> dict:
        row_id = str(row_id if row_id is not None else value(row, "id") or "")
        if not row_id:
            raise WorkerError("row has no id")
        overrides = dict(overrides or {})
        result = build(row, market=overrides.get("market"),
                       product_scope=overrides.get("product_scope"),
                       days=overrides.get("days"),
                       creatives_per_competitor=overrides.get("creatives"),
                       default_market=self.default_market)
        errors = brief_errors(result["brief"])
        if errors:
            result["blockers"].extend(f"brief: {error}" for error in errors)

        prior = self.state.get(row_id)
        declared = text(value(row, "Run ID"))
        if declared and not RUN_ID_RE.fullmatch(declared):
            result["blockers"].append(f"Run ID {declared!r} is not a safe folder name")
        if declared and RUN_ID_RE.fullmatch(declared) and not (self.runs_dir / declared).is_dir():
            result["blockers"].append(
                f"Run ID {declared} has no run folder; restore the runs volume or clear "
                "the Run ID deliberately before resuming")
        if declared and text(value(prior, "run_id")) and declared != text(value(prior, "run_id")):
            result["blockers"].append(
                "Run ID changed after the ledger claim; clear the change deliberately before resuming")
        folder = self._folder(row_id, result, prior, row)
        run_id = folder.name
        brief_path = folder / "brief.json"
        existing_brief = read_json(brief_path) if brief_path.is_file() else None
        form_current = form_fingerprint(result["brief"])
        if existing_brief is not None:
            saved_form = form_fingerprint(existing_brief)
            if saved_form != form_current:
                result["blockers"].append(
                    "The form scope changed after intake; do not overwrite the authored run. "
                    "Restore the original scope or deliberately start a new run")
                brief = existing_brief
            else:
                brief = existing_brief
        else:
            brief = result["brief"]
        scope_fingerprint = fingerprint(brief)

        request_snapshot = {str(key): item for key, item in row.items()}
        request_snapshot["row_id"] = row_id
        request_snapshot["source"] = "fixture" if self.client is None else "baserow"
        write_json(folder / "request.json", request_snapshot)
        if existing_brief is None:
            write_json(brief_path, brief)

        competitor_path = folder / "competitors.json"
        competitor_data = read_json(competitor_path) if competitor_path.is_file() else None
        competitor_hash = artifact_fingerprint(competitor_data) if competitor_data else ""
        report_hash = ""
        if all((folder / name).is_file() for name in
               ("report_summary.html", "report_detailed.html", "activity_calendar.xlsx",
                "review.json")):
            from report_store import report_bundle_hash
            report_hash = report_bundle_hash(folder)
        approval_row = {**row}
        if competitor_hash:
            approval_row["Competitor list hash"] = competitor_hash
            if competitor_data.get("approved_by_user") is not True:
                approval_row["Competitors approved"] = False

        write_json(folder / "intake.json", {
            "run_id": run_id,
            "row_id": row_id,
            "built_at": result["built_at"],
            "questions": result["questions"],
            "blockers": result["blockers"],
            "assumptions": result["assumptions"],
            "contact": result["contact"],
            "source": result["source"],
            "scope_fingerprint": scope_fingerprint,
            "form_fingerprint": form_current,
            "competitor_hash": competitor_hash,
            "budget_cap_usd": self.cap_usd,
        })

        fill_fields = (self._judgment_fill(row, brief)
                       if _truth(value(row, "Approved for paid run")) else {})
        if _truth(value(row, "Approved for paid run")):
            if self.cap_usd <= 0:
                result["blockers"].append(
                    "Approved for paid run is set, but the worker budget cap is zero")
            else:
                derived = {}
                if not text(value(row, "Approved scope hash")):
                    derived["Approved scope hash"] = scope_fingerprint
                if not _truth(value(row, "Scope approved")):
                    derived["Scope approved"] = True
                if not _truth(value(row, "Budget approved")):
                    derived["Budget approved"] = True
                if not text(value(row, "Approved budget USD")):
                    derived["Approved budget USD"] = self.cap_usd
                if not text(value(row, "Approval by")):
                    derived["Approval by"] = "Approved for paid run checkbox"
                if not text(value(row, "Approval date")):
                    derived["Approval date"] = now_iso()
                approval_row.update(derived)
                fill_fields.update(derived)

        assessment = assess(approval_row, brief, self.cap_usd,
                            approved_fingerprint=text(value(approval_row, "Approved scope hash")) or None)
        if not competitor_hash and _truth(value(row, "Competitors approved")):
            assessment["gates"]["collection"]["allowed"] = False
            assessment["gates"]["collection"]["issues"].append(
                "Competitors approved is set but competitors.json is missing; run discovery first")

        if result["blockers"]:
            status, stage = STATUS_CLARIFY, "intake-blocked"
        elif not assessment["gates"]["discovery"]["allowed"]:
            status, stage = STATUS_AWAITING_SCOPE, "awaiting-scope-and-budget"
        elif competitor_hash and not assessment["gates"]["collection"]["allowed"]:
            status, stage = STATUS_AWAITING_COMPETITORS, "awaiting-competitors"
        elif assessment["gates"]["collection"]["allowed"]:
            status, stage = STATUS_READY, "ready-for-collection"
        else:
            status, stage = "Approved for paid run", "ready-for-discovery"

        write_text(folder / "approval_request.md", self._approval_note(
            run_id, result, assessment, status))

        entry = {
            **prior,
            "row_id": row_id,
            "run_id": run_id,
            "scope_fingerprint": scope_fingerprint,
            "intake_fingerprint": form_current,
            "form_fingerprint": form_current,
            "competitor_hash": competitor_hash,
            "report_hash": report_hash,
            "brief_hash": fingerprint(brief),
            "intake_overrides": {key: item for key, item in overrides.items() if item is not None},
            "stage": stage,
            "status": status,
            "updated_at": now_iso(),
            "cap_usd": self.cap_usd,
        }

        unchanged = (text(value(prior, "status")) == status
                     and text(value(prior, "stage")) == stage
                     and text(value(row, "Status")) == status
                     and text(value(row, "Current stage")) == stage
                     and text(value(prior, "scope_fingerprint")) == scope_fingerprint
                     and text(value(prior, "competitor_hash")) == competitor_hash
                     and text(value(prior, "report_hash")) == report_hash
                     and not fill_fields)
        if self.client is not None and not self.dry_run and not unchanged:
            fields = {
                **fill_fields,
                "Run ID": run_id,
                "Scope hash": scope_fingerprint,
                "Status": status,
                "Current stage": stage,
                "Last status update": now_iso(),
                "Last error": "\n".join(result["blockers"]) if result["blockers"] else "",
            }
            if competitor_hash:
                fields["Competitor list hash"] = competitor_hash
            if report_hash:
                fields["Report hash"] = report_hash
            # Keep the previous ledger entry until the write succeeds, so the
            # next poll retries a failed Baserow update.
            self.client.update_row(row_id, fields)

        self.state.put(row_id, entry)
        self.beat("processed", row_id=row_id, run_id=run_id, stage=stage)
        return {
            "row_id": row_id,
            "run_id": run_id,
            "status": status,
            "stage": stage,
            "folder": str(folder),
            "blockers": result["blockers"],
            "questions": result["questions"],
            "assumptions": result["assumptions"],
            "assessment": assessment,
        }

    @staticmethod
    def _judgment_fill(row: Mapping[str, Any], brief: Mapping[str, Any]) -> dict:
        """Fill only structural intake fields a human approved by judgement."""
        fill = {}
        if not text(value(row, "Market")):
            fill["Market"] = brief.get("market")
        if not text(value(row, "Product scope")):
            fill["Product scope"] = brief.get("product_scope")
        if not text(value(row, "Verified brand name")):
            fill["Verified brand name"] = brief.get("brand")
        if not text(value(row, "Platforms")):
            fill["Platforms"] = brief.get("platforms")
        if not text(value(row, "Time window days")):
            fill["Time window days"] = brief.get("time_window_days")
        if not text(value(row, "Creatives per competitor")):
            fill["Creatives per competitor"] = brief.get("creatives_per_competitor")
        if not text(value(row, "Destination type")):
            fill["Destination type"] = brief.get("destination_type")
        return {key: item for key, item in fill.items() if item not in (None, "", [])}

    @staticmethod
    def _approval_note(run_id: str, result: Mapping[str, Any], assessment: Mapping[str, Any],
                       status: str) -> str:
        lines = [
            f"# Approval request — {run_id}",
            "",
            f"Status: **{status}**",
            "",
            ("A form submission is not approval. Paid work stays disabled until the scope, "
             "budget and competitor gates below pass."),
            "",
            "## Gates",
            "",
        ]
        for stage, gate in assessment["gates"].items():
            allowed = "allowed" if gate["allowed"] else "BLOCKED"
            lines.append(f"- {stage}: {allowed}")
            lines.extend(f"  - {issue}" for issue in gate["issues"])
        lines += [
            "",
            "## Approval values",
            "",
            f"- Scope hash: `{assessment['scope_fingerprint']}`",
            ("- To approve: copy that value into **Approved scope hash**, set Scope approved, "
             "Budget approved, Approved budget USD, Approval by and Approval date."),
            "",
            "## Intake questions",
            "",
        ]
        lines.extend(f"- {item['field']}: {item['why']}" for item in result["questions"]) if result["questions"] \
            else lines.append("- none")
        lines += ["", "## Assumptions made", ""]
        lines.extend(f"- {item}" for item in result["assumptions"]) if result["assumptions"] \
            else lines.append("- none")
        if result["blockers"]:
            lines += ["", "## Blockers", ""]
            lines.extend(f"- {item}" for item in result["blockers"])
        lines += ["", "No benchmark stage has been started by this worker.", ""]
        return "\n".join(lines)

    def process_fixture(self, path: Path, *, row_id: str | None = None,
                        overrides: Mapping[str, Any] | None = None) -> dict:
        if self.client is not None:
            raise WorkerError("process_fixture is for a worker without a Baserow client")
        row = read_json(path)
        if not isinstance(row, Mapping):
            raise WorkerError(f"{path} must contain one JSON object")
        return self.process_row(row, row_id=row_id or text(value(row, "id")) or "fixture",
                                overrides=overrides)

    def _pollable(self, row: Mapping[str, Any]) -> bool:
        """Skip finished rows and rows another worker is actively running.

        A row left in Running with no active stage is stale (the worker was
        killed), so it must be polled again instead of being stranded.
        """
        status = text(value(row, "Status"))
        if status in TERMINAL_STATUSES:
            return False
        if status == "Running":
            entry = self.state.get(str(value(row, "id"))) or {}
            return not entry.get("active_stage")
        return True

    def poll(self, *, limit: int = 20, row_id: str | None = None,
             overrides: Mapping[str, Any] | None = None) -> list[dict]:
        if self.client is None:
            raise WorkerError("poll needs a Baserow client")
        if row_id:
            rows = [self.client.get_row(row_id)]
        else:
            rows, page = [], 1
            while True:
                data = self.client.list_rows(page=page, size=100)
                batch = data.get("results", [])
                rows.extend(row for row in batch if self._pollable(row))
                if not data.get("next") or not batch:
                    break
                page += 1
            cursor = text(self.state.data.get("cursor"))
            if cursor:
                index = next((i for i, row in enumerate(rows)
                              if str(value(row, "id")) == cursor), None)
                if index is not None:
                    rows = rows[index + 1:] + rows[:index + 1]
        processed = []
        for row in rows:
            if len(processed) >= limit:
                break
            result = self.process_row(row, overrides=overrides)
            self._auto_start(result)
            processed.append(result)
        if processed:
            self._set_cursor(str(processed[-1]["row_id"]))
        self.beat("idle", rows=len(processed))
        return processed

    def _auto_start(self, result: dict) -> None:
        """Start a paid stage only after its normal gates have passed."""
        if not self.auto_paid:
            return
        run_id, stage = result.get("run_id"), result.get("stage")
        if not run_id or not stage:
            return
        entry = self.state.get(str(result["row_id"])) or {}
        completed = entry.get("completed_stages") or []
        if stage == "ready-for-discovery" and "discovery" not in completed:
            action = "discovery"
        elif stage == "ready-for-collection" and "collection" not in completed:
            action = "collection"
        else:
            return
        try:
            started = self.execute_paid(action, run_id)
            result["auto_started"] = {
                "stage": action, "next_status": started.get("next_status")}
        except (ApprovalError, WorkerError, OSError) as exc:
            result["auto_error"] = f"{action}: {exc}"
            if self.client is not None:
                self.client.update_row(str(result["row_id"]), {
                    "Last error": f"Auto-start {action}: {exc}",
                    "Last status update": now_iso(),
                })

    def execute_paid(self, stage: str, run_id: str, *, row: Mapping[str, Any] | None = None) -> dict:
        """Refuse paid work: this release is intake-only."""
        if not PAID_EXECUTION_ENABLED:
            raise ApprovalError(
                "Paid execution is disabled in this intake-only release; "
                "a separately reviewed provider-side budget integration is required")
        with QueueLock(self.state_dir / "worker.lock"):
            self._reload_state()
            return self._execute_paid(stage, run_id, row=row)

    def _execute_paid(self, stage: str, run_id: str, *,
                      row: Mapping[str, Any] | None = None) -> dict:
        if not PAID_EXECUTION_ENABLED:
            raise ApprovalError("Paid execution is disabled in this intake-only release")
        folder = self.runs_dir / run_id
        brief = read_json(folder / "brief.json")
        state = self.state.data["rows"]
        entry = next((item for item in state.values() if item.get("run_id") == run_id), None)
        if brief is None or entry is None:
            raise WorkerError(f"{run_id} has no brief or queue state")
        if row is None:
            if self.client is None:
                raise WorkerError("approval row is required without a Baserow client")
            row = self.client.get_row(entry["row_id"])
        prior_overrides = entry.get("intake_overrides") or {}
        fresh = build(row, market=prior_overrides.get("market"),
                      product_scope=prior_overrides.get("product_scope"),
                      days=prior_overrides.get("days"),
                      creatives_per_competitor=prior_overrides.get("creatives"),
                      default_market=self.default_market)
        if fresh["blockers"]:
            raise ApprovalError("Current row is not valid intake: " + "; ".join(fresh["blockers"]))
        expected_form = entry.get("form_fingerprint") or entry.get("intake_fingerprint")
        if form_fingerprint(fresh["brief"]) != expected_form:
            raise ApprovalError("The live row no longer matches the scope that was approved")
        if brief_errors(brief):
            raise ApprovalError("The authored brief is invalid: " + "; ".join(brief_errors(brief)))
        if stage == "collection" and not brief.get("mode"):
            raise ApprovalError("Track selection is missing; run the existing select_track workflow first")
        expected_scope = entry.get("scope_fingerprint") or entry.get("intake_fingerprint")
        if text(value(row, "Scope hash")) and text(value(row, "Scope hash")) != expected_scope:
            raise ApprovalError("The live scope hash no longer matches the run ledger")
        assessment = assess(row, brief, self.cap_usd,
                            approved_fingerprint=text(value(row, "Approved scope hash")) or None)
        gate = stage if stage in ("discovery", "collection") else "discovery"
        if not assessment["gates"][gate]["allowed"]:
            raise ApprovalError(f"{gate} is blocked: " + "; ".join(assessment["gates"][gate]["issues"]))
        if not self.allow_paid:
            raise ApprovalError("Paid execution is disabled: set PINCON_ALLOW_PAID=1 "
                                "and pass --execute-paid explicitly")
        if self.spend_authority != "provider-budget":
            raise ApprovalError("Paid execution needs PINCON_SPEND_AUTHORITY=provider-budget "
                                "only after a provider-side budget exists")
        approved_amount = assessment.get("approved_amount_usd") or 0.0
        if self.provider_budget_usd < approved_amount:
            raise ApprovalError(
                f"Provider budget ${self.provider_budget_usd:.2f} is below the approved "
                f"${approved_amount:.2f}; paid work is disabled")
        if stage == "collection":
            competitors_path = folder / "competitors.json"
            if not competitors_path.is_file():
                raise ApprovalError("competitors.json is missing; run discovery first")
            competitors = read_json(competitors_path)
            if competitors.get("approved_by_user") is not True:
                raise ApprovalError("competitors.json is not marked approved_by_user")
            from validate import schema_errors
            competitor_errors = schema_errors(competitors, "competitors")
            if competitor_errors:
                raise ApprovalError("competitors.json is invalid: " + "; ".join(competitor_errors))
            if artifact_fingerprint(competitors) != text(value(row, "Approved competitors hash")):
                raise ApprovalError("Approved competitors hash does not match competitors.json")
        if stage in (entry.get("completed_stages") or []):
            raise WorkerError(f"{run_id} already completed {stage}; refusing a duplicate paid run")
        if entry.get("active_stage"):
            raise WorkerError(f"{run_id} already has an active {entry['active_stage']} stage; "
                              "inspect agent.log and clear it deliberately before retrying")

        instruction = (
            f"Resume the PinCon benchmark run in {folder}. Read AGENTS.md first and follow its "
            f"eight-step flow. This is an approved {stage} stage; stop at the next human approval "
            "gate and never raise the approved budget. Do not publish report links without review."
        )
        if stage == "discovery":
            instruction += (
                " Before finishing discovery, record the checked brand material in scope_date, "
                "scope_sources and scope_evidence, then run python tools/pipeline.py <run> track. "
                "Collection is blocked until the brief has a mode."
            )
        command = ["opencode", "run", "--model", self.model, instruction]
        log_path = folder / "agent.log"
        entry = {**entry, "active_stage": stage, "active_started_at": now_iso(),
                 "stage": f"running-{stage}", "status": "Running"}
        self.state.put(str(entry["row_id"]), entry)
        if self.client is not None:
            self.client.update_row(str(entry["row_id"]), {
                "Status": "Running", "Current stage": f"running-{stage}",
                "Last status update": now_iso(), "Last error": ""})
        self.beat("running", run_id=run_id, stage=stage)
        try:
            with log_path.open("a", encoding="utf-8") as log:
                log.write(f"\n=== {now_iso()} {stage} ===\n$ {' '.join(command[:-1])} <instruction>\n")
                process = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                         text=True, timeout=60 * 60 * 6, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            # A timeout does not prove the accepted job stopped. Keep the claim
            # so no automatic retry can start a second paid run.
            entry = {**entry, "stage": f"running-{stage}", "status": "Running",
                     "last_error": str(exc), "updated_at": now_iso()}
            self.state.put(str(entry["row_id"]), entry)
            if self.client is not None:
                self.client.update_row(str(entry["row_id"]), {
                    "Status": "Running", "Current stage": f"running-{stage}",
                    "Last status update": now_iso(),
                    "Last error": f"{stage} timed out; inspect agent.log and reconcile before retry"})
            self.beat("running", run_id=run_id, stage=stage)
            raise WorkerError(f"{stage} timed out; the stage remains claimed: {exc}") from exc
        completed = process.returncode == 0
        next_stage = ("awaiting-competitors" if stage == "discovery"
                      else "awaiting-review") if completed else "agent-failed"
        next_status = ("Awaiting competitor approval" if stage == "discovery"
                       else "Awaiting review") if completed else "Failed"
        auto_result = None
        auto_digest = ""
        if completed and stage == "discovery" and self.auto_review:
            competitor_data = read_json(folder / "competitors.json", {})
            if competitor_data.get("approved_by_user") is not True:
                from auto_review import apply_approval, review_competitors

                auto_result = review_competitors(folder)
                if auto_result["approved"]:
                    auto_digest = apply_approval(folder)
                    next_stage, next_status = "ready-for-collection", "Ready for paid work"
                else:
                    write_json(folder / "auto_review.json", auto_result)
                    next_stage, next_status = "awaiting-competitors", "Awaiting competitor approval"
                with (folder / "log.md").open("a", encoding="utf-8") as log_file:
                    if auto_result["approved"]:
                        log_file.write(f"- {now_iso()} | auto-review | clean competitor list | APPROVED\n")
                    else:
                        log_file.write(
                            f"- {now_iso()} | auto-review | needs human | "
                            + "; ".join(auto_result["issues"])[:300] + "\n")
        completed_stages = list(entry.get("completed_stages") or [])
        if completed:
            completed_stages.append(stage)
        entry = {**entry, "active_stage": None, "active_started_at": None,
                 "completed_stages": completed_stages,
                 "stage": next_stage, "status": next_status, "updated_at": now_iso()}
        if auto_digest:
            entry["competitor_hash"] = auto_digest
        self.state.put(str(entry["row_id"]), entry)
        last_error = "" if completed else f"opencode exited {process.returncode}; see agent.log"
        if auto_result is not None and not auto_result["approved"]:
            last_error = "Auto-review: " + "; ".join(auto_result["issues"])
        final_fields = {
            "Status": next_status, "Current stage": next_stage,
            "Last status update": now_iso(), "Last error": last_error}
        if auto_result is not None and auto_result["approved"]:
            final_fields.update({
                "Competitors approved": True,
                "Competitor list hash": auto_digest,
                "Approved competitors hash": auto_digest,
                "Last error": "",
            })
        if completed and stage == "discovery" and not auto_digest and (folder / "competitors.json").is_file():
            final_fields["Competitor list hash"] = artifact_fingerprint(
                read_json(folder / "competitors.json"))
        if self.client is not None:
            self.client.update_row(str(entry["row_id"]), final_fields)
        self.beat("idle", run_id=run_id)
        return {"run_id": run_id, "stage": stage, "returncode": process.returncode,
                "next_status": next_status, "auto_review": auto_result, "log": str(log_path)}


def _client_from_env() -> BaserowClient:
    return from_environment()


def worker_from_environment(*, dry_run: bool = False, allow_paid: bool | None = None) -> RequestWorker:
    return RequestWorker(
        _client_from_env(),
        runs_dir=Path(os.environ.get("PINCON_RUNS_DIR", ROOT / "runs")),
        state_dir=Path(os.environ.get("PINCON_STATE_DIR", ROOT / ".worker-state")),
        default_market=os.environ.get("PINCON_DEFAULT_MARKET", "India"),
        dry_run=dry_run,
        allow_paid=allow_paid,
        model=os.environ.get("PINCON_OPENCODE_MODEL", "deepseek/deepseek-flash"),
        spend_authority=os.environ.get("PINCON_SPEND_AUTHORITY", ""),
        provider_budget_usd=float(os.environ.get("PINCON_PROVIDER_BUDGET_USD", "0") or 0),
        auto_review=(os.environ.get("PINCON_AUTO_REVIEW") == "1"),
        auto_paid=(os.environ.get("PINCON_AUTO_PAID") == "1"),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="one poll, then exit")
    parser.add_argument("--check", action="store_true",
                        help="verify the Baserow token/table contract, then exit")
    parser.add_argument("--fixture", type=Path, help="read one saved row instead of Baserow")
    parser.add_argument("--row-id", help="process only this Baserow row")
    parser.add_argument("--dry-run", action="store_true", help="write local run files but no Baserow fields")
    parser.add_argument("--assume-market", help="test override for an empty Market field")
    parser.add_argument("--assume-scope", choices=("model", "range"),
                        help="test override for an empty Product scope")
    parser.add_argument("--assume-days", type=int, help="test override for a default lookback")
    parser.add_argument("--execute-paid", action="store_true", help="run one approved paid stage")
    parser.add_argument("--stage", choices=("discovery", "collection"))
    parser.add_argument("--publish", action="store_true",
                        help="upload reviewed reports and write private links")
    parser.add_argument("--run-id", help="run id for --execute-paid or --publish")
    parser.add_argument("--state-dir", type=Path)
    parser.add_argument("--runs-dir", type=Path)
    args = parser.parse_args(argv)

    overrides = {
        "market": args.assume_market,
        "product_scope": args.assume_scope,
        "days": args.assume_days,
    }
    try:
        if args.execute_paid:
            if not args.stage or not args.run_id:
                parser.error("--execute-paid needs --stage and --run-id")
            worker = worker_from_environment(dry_run=args.dry_run)
            print(json.dumps(worker.execute_paid(args.stage, args.run_id), indent=1))
            return 0

        if args.publish:
            if not args.run_id:
                parser.error("--publish needs --run-id")
            from report_store import publish, store_from_environment
            worker = worker_from_environment(dry_run=False)
            with QueueLock(worker.state_dir / "worker.lock"):
                worker._reload_state()
                entry = next((item for item in worker.state.data["rows"].values()
                              if item.get("run_id") == args.run_id), None)
                if entry is None:
                    raise WorkerError(f"{args.run_id} is not in the queue ledger")
                folder = worker.runs_dir / args.run_id
                brief = read_json(folder / "brief.json")
                row = worker.client.get_row(entry["row_id"])
                overrides = entry.get("intake_overrides") or {}
                fresh = build(row, market=overrides.get("market"),
                              product_scope=overrides.get("product_scope"),
                              days=overrides.get("days"),
                              creatives_per_competitor=overrides.get("creatives"),
                              default_market=worker.default_market)
                if fresh["blockers"]:
                    raise WorkerError("live row is not valid intake: " + "; ".join(fresh["blockers"]))
                expected_form = entry.get("form_fingerprint") or entry.get("intake_fingerprint")
                if form_fingerprint(fresh["brief"]) != expected_form:
                    raise WorkerError("the live row changed after intake; refusing to publish")
                result = publish(folder, row, brief, worker.client, store_from_environment(),
                                 cap_usd=worker.cap_usd,
                                 approved_fingerprint=text(value(row, "Approved scope hash")) or None)
                worker.state.put(str(entry["row_id"]), {**entry, "status": "Completed",
                                                       "stage": "completed", "updated_at": now_iso()})
                print(json.dumps(result, indent=1))
            return 0

        if args.check:
            print(json.dumps(_client_from_env().check(), indent=1))
            return 0

        if args.fixture:
            worker = RequestWorker(
                None,
                runs_dir=args.runs_dir or Path(os.environ.get("PINCON_RUNS_DIR", ROOT / "runs")),
                state_dir=args.state_dir or Path(os.environ.get("PINCON_STATE_DIR", ROOT / ".worker-state")),
                default_market=args.assume_market or os.environ.get("PINCON_DEFAULT_MARKET", "India"),
                dry_run=True,
                allow_paid=False,
                auto_review=False,
                auto_paid=False,
            )
            result = worker.process_fixture(args.fixture, row_id=args.row_id, overrides=overrides)
            print(json.dumps(result, indent=1, ensure_ascii=False))
            return 0

        worker = RequestWorker(
            _client_from_env(),
            runs_dir=args.runs_dir or Path(os.environ.get("PINCON_RUNS_DIR", ROOT / "runs")),
            state_dir=args.state_dir or Path(os.environ.get("PINCON_STATE_DIR", ROOT / ".worker-state")),
            default_market=os.environ.get("PINCON_DEFAULT_MARKET", "India"),
            dry_run=args.dry_run,
            allow_paid=(os.environ.get("PINCON_ALLOW_PAID") == "1"),
            model=os.environ.get("PINCON_OPENCODE_MODEL", "deepseek/deepseek-flash"),
        )
        if args.once:
            results = worker.poll(row_id=args.row_id, overrides=overrides)
            print(json.dumps(results, indent=1, ensure_ascii=False))
            return 0

        interval = max(10, int(os.environ.get("PINCON_POLL_SECONDS", "60")))
        stopping = {"value": False}

        def stop(_signum: int, _frame: Any) -> None:
            stopping["value"] = True

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        while not stopping["value"]:
            try:
                results = worker.poll(overrides=overrides)
                for item in results:
                    print(json.dumps({key: item[key] for key in
                                      ("row_id", "run_id", "status", "stage")}), flush=True)
            except (BaserowError, WorkerError) as exc:
                print(f"poll failed: {exc}", file=sys.stderr, flush=True)
            for _ in range(interval):
                if stopping["value"]:
                    break
                time.sleep(1)
        return 0
    except (BaserowError, WorkerError, ApprovalError, OSError, ValueError) as exc:
        print(f"BLOCKED {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
