"""Human approval and budget gates for a Baserow request (no model calls).

A form submission is never approval. Scope and budget must be explicitly set by
a person, the scope must still match the brief the person approved, and the
approved amount must fit the deployment's hard budget cap.

  python tools/approval.py row.json brief.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

sys.path.insert(0, str(Path(__file__).resolve().parent))
from intake import text, value  # noqa: E402

DEFAULT_CAP_USD = 0.0
APPROVAL_SCOPE_VERSION = 1
SCOPE_FIELDS = (
    "brand",
    "product",
    "product_type",
    "product_scope",
    "market",
    "platforms",
    "time_window_days",
    "creatives_per_competitor",
    "brand_creatives",
    "brand_links",
    "competitors_given",
    "destination_type",
    "landing_url",
    "campaign_goal",
    "target_audience",
    "success_metric",
    "constraints",
    "notes",
    "brand_positioning",
    "strategy_status",
    "positioning",
    "jobs",
    "entry_points",
    "insight",
)

# The form cannot supply the structured strategy fields. They change the
# approval hash, but they must not look like a changed form scope when the
# agent adds them to an existing run.
FORM_SCOPE_FIELDS = tuple(
    name for name in SCOPE_FIELDS
    if name not in ("positioning", "jobs", "entry_points", "insight")
)


class ApprovalError(ValueError):
    """An approval or budget is missing, stale or too large."""


def fingerprint(brief: Mapping[str, Any]) -> str:
    """Hash every field a person approves as scope; changing any invalidates approval."""
    scope = {"_scope_version": APPROVAL_SCOPE_VERSION}
    scope.update({name: brief.get(name) for name in SCOPE_FIELDS})
    return artifact_fingerprint(scope)


def form_fingerprint(brief: Mapping[str, Any]) -> str:
    """Hash only the scope the intake form can control.

    Structured strategy fields are authored after intake; they still belong to
    the approval hash, but must not trigger the "form scope changed" guard.
    """
    scope = {"_form_scope_version": 1}
    scope.update({name: brief.get(name) for name in FORM_SCOPE_FIELDS})
    return artifact_fingerprint(scope)


def artifact_fingerprint(value: Any) -> str:
    """Stable content hash for a brief scope or an approved competitor list."""
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _timestamp(raw: Any) -> datetime | None:
    candidate = text(raw)
    if not candidate:
        return None
    try:
        parsed = datetime.fromisoformat(candidate.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _amount(raw: Any) -> float | None:
    try:
        amount = float(text(raw))
    except (TypeError, ValueError):
        return None
    return amount if amount > 0 else None


def _truth(raw: Any) -> bool:
    """Accept only a real true/1/yes, never the string 'false'."""
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return raw == 1
    return text(raw).strip().lower() in ("true", "1", "yes")


def budget_cap(environment: Mapping[str, str] | None = None) -> float:
    import os
    source = environment if environment is not None else os.environ
    try:
        return max(0.0, float(source.get("PINCON_BUDGET_CAP_USD", DEFAULT_CAP_USD)))
    except ValueError:
        return 0.0


def assess(row: Mapping[str, Any], brief: Mapping[str, Any], cap_usd: float,
           approved_fingerprint: str | None = None,
           now: datetime | None = None) -> dict:
    """Return the gates for discovery, collection and publishing a report.

    ``spend_permitted`` is the only switch that may allow a paid model call.
    A test or fixture row cannot turn it on by setting a status label.
    """
    now = now or datetime.now(timezone.utc)
    issues: list[str] = []
    current = fingerprint(brief)
    approved_scope = _truth(value(row, "Scope approved"))
    approved_budget = _truth(value(row, "Budget approved"))
    approved_run = _truth(value(row, "Approved for paid run"))
    approved_competitors = _truth(value(row, "Competitors approved"))
    review_passed = _truth(value(row, "Review passed"))
    approver = text(value(row, "Approval by"))
    approved_at = _timestamp(value(row, "Approval date"))
    amount = _amount(value(row, "Approved budget USD"))

    if not approved_scope:
        issues.append("Scope approved is not set")
    if not approved_budget:
        issues.append("Budget approved is not set")
    if not approved_run:
        issues.append("Approved for paid run is not set")
    if not approver:
        issues.append("Approval by is empty; record which person approved")
    if approved_at is None:
        issues.append("Approval date is missing or not a date")
    elif approved_at > now:
        issues.append("Approval date is in the future")
    if amount is None:
        issues.append("Approved budget USD must be greater than zero")
    elif cap_usd <= 0:
        issues.append("This worker has no PINCON_BUDGET_CAP_USD; paid work is disabled")
    elif amount > cap_usd + 1e-9:
        issues.append(f"Approved budget ${amount:.2f} exceeds the worker cap ${cap_usd:.2f}")
    if approved_fingerprint and approved_fingerprint != current:
        issues.append("The brief changed after approval; the approver must approve the new scope")
    if approved_fingerprint is None and approved_scope:
        issues.append("No approved scope hash is stored for this request")

    discovery_allowed = not issues
    competitor_issues = list(issues)
    if not approved_competitors:
        competitor_issues.append("Competitors approved is not set")
    competitor_hash = text(value(row, "Competitor list hash"))
    approved_competitor_hash = text(value(row, "Approved competitors hash"))
    if approved_competitors and not competitor_hash:
        competitor_issues.append("Competitor list hash is empty; run discovery and save the list first")
    elif approved_competitors and approved_competitor_hash != competitor_hash:
        competitor_issues.append(
            "Approved competitors hash does not match the current competitor list")
    review_issues = list(competitor_issues)
    if not review_passed:
        review_issues.append("Review passed is not set; do not publish the report links")

    return {
        "scope_fingerprint": current,
        "approved_fingerprint": approved_fingerprint,
        "approved_for_paid_run": approved_run,
        "approved_amount_usd": amount,
        "cap_usd": cap_usd,
        "spend_permitted": discovery_allowed,
        "gates": {
            "discovery": {"allowed": discovery_allowed, "issues": issues},
            "collection": {"allowed": not competitor_issues, "issues": competitor_issues},
            "publish": {"allowed": not review_issues, "issues": review_issues},
        },
    }


def require(stage: str, assessment: Mapping[str, Any]) -> None:
    gate = assessment.get("gates", {}).get(stage)
    if not gate or not gate.get("allowed"):
        raise ApprovalError(f"{stage} is blocked: " + "; ".join(gate.get("issues", []) if gate else ["unknown gate"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("row", type=Path)
    parser.add_argument("brief", type=Path)
    parser.add_argument("--cap", type=float, default=None)
    args = parser.parse_args(argv)
    row = json.loads(args.row.read_text(encoding="utf-8"))
    brief = json.loads(args.brief.read_text(encoding="utf-8"))
    cap = budget_cap() if args.cap is None else args.cap
    assessment = assess(row, brief, cap)
    print(json.dumps(assessment, indent=1))
    return 0 if assessment["spend_permitted"] else 2


if __name__ == "__main__":
    sys.exit(main())
