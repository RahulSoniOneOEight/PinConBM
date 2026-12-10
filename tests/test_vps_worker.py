"""The queue worker is idempotent and never starts paid work on its own."""

import json
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import vps_worker  # noqa: E402
from approval import ApprovalError, artifact_fingerprint, fingerprint, form_fingerprint  # noqa: E402
from intake import brief_errors, build  # noqa: E402
from vps_worker import RequestWorker  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "foxtale_request.json"


@pytest.fixture()
def paid_enabled(monkeypatch):
    """Test-only switch; the shipped default remains disabled."""
    monkeypatch.setattr(vps_worker, "PAID_EXECUTION_ENABLED", True)


def row():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def scope_hash(value=None):
    return fingerprint(build(value or row(), today=date(2026, 12, 10))["brief"])


def approved(base=None, **updates):
    value = dict(base or row())
    value.update({
        "Scope approved": True,
        "Budget approved": True,
        "Approved for paid run": True,
        "Approved budget USD": 25,
        "Approval by": "Rahul",
        "Approval date": "2026-12-01T09:00:00Z",
        "Approved scope hash": scope_hash(value),
        "Competitors approved": False,
    })
    value.update(updates)
    return value


def competitors(name="Foxtale"):
    return {
        "approved_by_user": True,
        "brand": {"name": name, "product_name": "skincare with masks",
                  "website": "https://foxtale.in/"},
        "competitors": [{
            "name": "Minimalist",
            "why": "Direct skincare competitor",
            "sources": ["https://beminimalist.co/"],
        }],
    }


def test_auto_review_flag_is_environment_controlled(monkeypatch, tmp_path):
    monkeypatch.delenv("PINCON_AUTO_REVIEW", raising=False)
    worker = RequestWorker(None, runs_dir=tmp_path / "runs", state_dir=tmp_path / "state")
    assert worker.auto_review is False
    monkeypatch.setenv("PINCON_AUTO_REVIEW", "1")
    worker = RequestWorker(None, runs_dir=tmp_path / "runs", state_dir=tmp_path / "state")
    assert worker.auto_review is True


def auto_competitors():
    return {
        "approved_by_user": False,
        "brand": {"name": "Foxtale",
                  "source_plan": [{"platform": "Website", "url": "https://foxtale.in/",
                                   "status": "planned"}]},
        "competitors": [
            {"name": "Rival One",
             "why": "Indian D2C brand selling a clay face mask at Rs 499-599 to the same buyer.",
             "product_name": "Rival One clay face mask",
             "sources": ["https://example.com/one", "https://instagram.com/one"],
             "source_plan": [
                 {"platform": "Website", "url": "https://example.com/one", "status": "planned"},
                 {"platform": "Instagram", "url": "https://instagram.com/one", "status": "planned"}]},
            {"name": "Rival Two",
             "why": "Indian D2C brand selling a clay face mask at Rs 549 to the same buyer.",
             "product_name": "Rival Two clay face mask",
             "sources": ["https://example.com/two", "https://instagram.com/two"],
             "source_plan": [
                 {"platform": "Website", "url": "https://example.com/two", "status": "planned"},
                 {"platform": "Instagram", "url": "https://instagram.com/two", "status": "planned"}]},
            {"name": "Rival Three",
             "why": "Indian D2C brand selling a clay face mask at Rs 575 to the same buyer.",
             "product_name": "Rival Three clay face mask",
             "sources": ["https://example.com/three", "https://instagram.com/three"],
             "source_plan": [
                 {"platform": "Website", "url": "https://example.com/three", "status": "planned"},
                 {"platform": "Instagram", "url": "https://instagram.com/three", "status": "planned"}]},
        ],
    }


def add_mode(queue, run_id):
    path = queue.runs_dir / run_id / "brief.json"
    brief = json.loads(path.read_text(encoding="utf-8"))
    brief.update({
        "mode": "benchmark",
        "mode_reason": "Current brand and competitor ads are available",
        "scope_date": "2026-12-10",
        "scope_sources": ["https://foxtale.in/"],
        "scope_evidence": [{"kind": "paid_ad", "product_match": "this_product",
                            "source_url": "https://www.facebook.com/ads/library/"}],
    })
    path.write_text(json.dumps(brief), encoding="utf-8")


def add_competitors(queue, run_id, *, name="Foxtale", marked=True):
    folder = queue.runs_dir / run_id
    folder.mkdir(parents=True, exist_ok=True)
    data = competitors(name)
    data["approved_by_user"] = marked
    (folder / "competitors.json").write_text(json.dumps(data), encoding="utf-8")
    add_mode(queue, run_id)
    return artifact_fingerprint(data)


class FakeClient:
    def __init__(self, rows):
        self.rows = {str(item["id"]): item for item in rows}
        self.updates = []

    def list_rows(self, page=1, size=100):
        return {"count": len(self.rows), "next": None, "results": list(self.rows.values())}

    def get_row(self, row_id):
        return self.rows[str(row_id)]

    def update_row(self, row_id, fields):
        self.updates.append((str(row_id), dict(fields)))
        self.rows[str(row_id)] = {**self.rows[str(row_id)], **fields}
        return self.rows[str(row_id)]


def worker(tmp_path, client=None, cap=50, allow_paid=False, authority="provider-budget",
           provider_budget=100, auto_review=False, auto_paid=False):
    return RequestWorker(
        client,
        runs_dir=tmp_path / "runs",
        state_dir=tmp_path / "state",
        cap_usd=cap,
        dry_run=False,
        allow_paid=allow_paid,
        default_market="India",
        spend_authority=authority,
        provider_budget_usd=provider_budget,
        auto_review=auto_review,
        auto_paid=auto_paid,
    )


def test_a_second_worker_cannot_claim_the_same_queue(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=0)
    (tmp_path / "state").mkdir(parents=True, exist_ok=True)
    (tmp_path / "state" / "worker.lock").write_text("999", encoding="utf-8")
    with pytest.raises(vps_worker.WorkerError) as exc:
        queue.process_row(row())
    assert "another worker" in str(exc.value)


def test_a_running_row_without_an_active_stage_is_polled_again(tmp_path):
    value = row()
    value["Status"] = "Running"
    client = FakeClient([value])
    queue = worker(tmp_path, client, cap=0)
    results = queue.poll()
    assert len(results) == 1
    assert results[0]["run_id"]


def test_completed_rows_are_not_polled_again(tmp_path):
    value = row()
    value["Status"] = "Completed"
    client = FakeClient([value])
    queue = worker(tmp_path, client, cap=0)
    assert queue.poll() == []


def test_fixture_run_writes_a_resumable_folder_and_waits_for_scope(tmp_path):
    result = worker(tmp_path).process_fixture(FIXTURE, row_id="1", overrides={})
    folder = Path(result["folder"])
    brief = json.loads((folder / "brief.json").read_text(encoding="utf-8"))
    assert brief_errors(brief) == []
    assert brief["time_window_days"] == 45
    assert brief["market"] == "India"
    assert result["status"] == "Awaiting scope approval"
    assert result["stage"] == "awaiting-scope-and-budget"
    assert result["assessment"]["spend_permitted"] is False
    assert (folder / "request.json").is_file()
    assert (folder / "intake.json").is_file()
    note = (folder / "approval_request.md").read_text(encoding="utf-8")
    assert "A form submission is not approval" in note
    assert "No benchmark stage has been started by this worker" in note
    state = json.loads((tmp_path / "state" / "queue.json").read_text(encoding="utf-8"))
    assert state["rows"]["1"]["run_id"] == result["run_id"]
    assert state["rows"]["1"]["scope_fingerprint"]


def test_two_submissions_of_the_same_brand_do_not_share_a_folder(tmp_path):
    first = row()
    first["id"] = 1
    second = row()
    second["id"] = 2
    client = FakeClient([first, second])
    queue = worker(tmp_path, client, cap=0)
    one = queue.process_row(first)
    two = queue.process_row(second)
    assert one["run_id"] != two["run_id"]
    assert two["run_id"].endswith("-r2")
    assert Path(one["folder"]).is_dir() and Path(two["folder"]).is_dir()


def test_a_lost_state_ledger_reuses_the_run_id_saved_on_the_row(tmp_path):
    saved = row()
    saved["Run ID"] = "foxtale-saved-run"
    saved["Status"] = "Awaiting scope approval"
    (tmp_path / "runs" / "foxtale-saved-run").mkdir(parents=True)
    client = FakeClient([saved])
    queue = worker(tmp_path, client, cap=50)
    result = queue.process_row(saved)
    assert result["run_id"] == "foxtale-saved-run"
    assert Path(result["folder"]).name == "foxtale-saved-run"


def test_a_saved_run_id_without_its_folder_is_not_silently_rerun(tmp_path):
    saved = row()
    saved["Run ID"] = "foxtale-missing"
    client = FakeClient([saved])
    queue = worker(tmp_path, client, cap=50)
    result = queue.process_row(saved)
    assert result["status"] == "Needs clarification"
    assert any("no run folder" in item for item in result["blockers"])
    assert not (Path(result["folder"]) / "agent.log").exists()


def test_a_poll_does_not_overwrite_the_authored_track_brief(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=0)
    first = queue.process_row(row())
    brief_path = Path(first["folder"]) / "brief.json"
    authored = json.loads(brief_path.read_text(encoding="utf-8"))
    authored["mode"] = "benchmark"
    authored["mode_reason"] = "brand material shows current product ads"
    brief_path.write_text(json.dumps(authored), encoding="utf-8")
    queue.process_row(row())
    saved = json.loads(brief_path.read_text(encoding="utf-8"))
    assert saved["mode"] == "benchmark"
    assert saved["mode_reason"] == "brand material shows current product ads"


def test_processing_the_same_row_twice_does_not_duplicate_the_update(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=0)
    first = queue.process_row(row())
    second = queue.process_row(client.get_row("1"))
    assert first["run_id"] == second["run_id"]
    assert len(client.updates) == 1
    fields = client.updates[0][1]
    assert fields["Status"] == "Awaiting scope approval"
    assert fields["Run ID"] == first["run_id"]


def test_scope_and_budget_approval_unlocks_discovery_only(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50)
    first = queue.process_row(row())  # writes the scope hash a person must approve
    result = queue.process_row(approved())
    assert result["status"] == "Approved for paid run"
    assert result["stage"] == "ready-for-discovery"
    assert result["assessment"]["gates"]["discovery"]["allowed"] is True
    assert result["assessment"]["gates"]["collection"]["allowed"] is False
    assert first["assessment"]["gates"]["discovery"]["allowed"] is False


def test_competitor_approval_moves_to_ready_but_does_not_run_anything(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50)
    first = queue.process_row(row())
    competitor_hash = add_competitors(queue, first["run_id"])
    result = queue.process_row(approved(**{
        "Competitors approved": True,
        "Competitor list hash": competitor_hash,
        "Approved competitors hash": competitor_hash,
    }))
    assert result["status"] == "Ready for paid work"
    assert result["assessment"]["gates"]["collection"]["allowed"] is True
    assert not any(Path(result["folder"]).glob("agent.log"))


def test_paid_run_approval_fills_missing_structural_fields(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50)
    result = queue.process_row(approved())
    fields = client.updates[0][1]
    assert fields["Market"] == "India"
    assert fields["Product scope"] == "model"
    assert fields["Time window days"] == 45
    assert fields["Creatives per competitor"] == 3
    assert fields["Verified brand name"] == "Foxtale"
    assert result["status"] == "Approved for paid run"


def test_one_checkbox_fills_scope_budget_and_two_dollar_cap(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=2)
    value = row()
    value["Approved for paid run"] = True
    result = queue.process_row(value)
    fields = client.updates[0][1]
    assert fields["Scope approved"] is True
    assert fields["Budget approved"] is True
    assert fields["Approved budget USD"] == 2
    assert fields["Approved scope hash"] == result["assessment"]["scope_fingerprint"]
    assert fields["Approval by"] == "Approved for paid run checkbox"
    assert result["status"] == "Approved for paid run"


def test_a_stale_status_is_corrected_even_when_approval_fields_are_complete(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50)
    value = approved()
    value["Status"] = "Awaiting scope approval"
    result = queue.process_row(value)
    assert result["status"] == "Approved for paid run"
    assert client.updates[-1][1]["Status"] == "Approved for paid run"


def test_competitor_approval_without_the_saved_list_is_not_enough(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50)
    queue.process_row(row())
    result = queue.process_row(approved(**{"Competitors approved": True}))
    assert result["status"] == "Approved for paid run"
    assert any("competitors.json is missing" in issue
               for issue in result["assessment"]["gates"]["collection"]["issues"])


def test_a_budget_over_the_cap_stays_awaiting_scope(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=10)
    queue.process_row(row())
    result = queue.process_row(approved(**{"Approved budget USD": 100}))
    assert result["status"] == "Awaiting scope approval"
    assert any("exceeds the worker cap" in issue
               for issue in result["assessment"]["gates"]["discovery"]["issues"])


def test_a_zero_worker_cap_blocks_even_a_fully_approved_row(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=0)
    queue.process_row(row())
    result = queue.process_row(approved(**{"Competitors approved": True}))
    assert result["status"] == "Needs clarification"
    assert any("budget cap is zero" in item for item in result["blockers"])
    assert result["assessment"]["spend_permitted"] is False


def test_dry_run_writes_no_baserow_fields(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50)
    queue.dry_run = True
    queue.process_row(row())
    assert client.updates == []


def test_a_changed_scope_requires_a_new_approval(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50)
    queue.process_row(row())
    changed = approved()
    changed["Product"] = "skincare with masks and serums"
    result = queue.process_row(changed)
    assert result["status"] == "Needs clarification"
    assert any("form scope changed" in issue for issue in result["blockers"])


def test_authored_strategy_does_not_look_like_a_form_scope_change(tmp_path):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=2)
    first = queue.process_row(approved(**{"Approved budget USD": 2}))
    brief_path = queue.runs_dir / first["run_id"] / "brief.json"
    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    form_before = form_fingerprint(brief)
    brief.update({
        "positioning": {
            "alternative": "Other skincare brands",
            "category": "Indian D2C skincare",
            "unique_attribute": "Ingredient-led masks",
            "value": "Visible glow",
            "best_fit_customer": "Indian buyers aged 18-34",
        },
        "jobs": ["Clear tan before an event"],
        "entry_points": ["Before a wedding"],
        "insight": "Buyers want fast visible results without harsh treatment.",
    })
    brief_path.write_text(json.dumps(brief), encoding="utf-8")
    assert form_fingerprint(brief) == form_before
    scope_after = fingerprint(brief)
    client.rows["1"] = approved(**{
        "Approved budget USD": 2,
        "Approved scope hash": scope_after,
        "Scope hash": scope_after,
    })
    result = queue.process_row(client.rows["1"])
    assert not any("form scope changed" in issue for issue in result["blockers"])
    assert result["status"] == "Approved for paid run"


def test_paid_execution_is_enabled_by_default():
    assert vps_worker.PAID_EXECUTION_ENABLED is True


def test_paid_execution_can_be_disabled_with_the_kill_switch(tmp_path, monkeypatch):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=2, allow_paid=True)
    monkeypatch.setattr(vps_worker, "PAID_EXECUTION_ENABLED", False)
    with pytest.raises(ApprovalError) as exc:
        queue.execute_paid("discovery", "foxtale-2026-12-10", row=approved())
    assert "intake-only release" in str(exc.value)
    assert client.updates == []


def test_paid_execution_is_refused_without_the_hard_switch(tmp_path, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50)
    first = queue.process_row(row())
    competitor_hash = add_competitors(queue, first["run_id"])
    ready = queue.process_row(approved(**{
        "Competitors approved": True, "Competitor list hash": competitor_hash,
        "Approved competitors hash": competitor_hash}))
    with pytest.raises(ApprovalError) as exc:
        queue.execute_paid("collection", ready["run_id"],
                           row=approved(**{
                               "Competitors approved": True,
                               "Competitor list hash": competitor_hash,
                               "Approved competitors hash": competitor_hash}))
    assert "Paid execution is disabled" in str(exc.value)


def test_paid_execution_is_refused_when_the_gate_is_not_approved(tmp_path, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50, allow_paid=True)
    queue.process_row(row())
    result = queue.process_row(row())
    with pytest.raises(ApprovalError) as exc:
        queue.execute_paid("discovery", result["run_id"], row=row())
    assert "blocked" in str(exc.value)


def test_a_fully_approved_stage_is_locked_and_updates_the_row(tmp_path, monkeypatch, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50, allow_paid=True)
    first = queue.process_row(row())
    competitor_hash = add_competitors(queue, first["run_id"])
    ready = queue.process_row(approved(**{
        "Competitors approved": True, "Competitor list hash": competitor_hash,
        "Approved competitors hash": competitor_hash}))
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(vps_worker.subprocess, "run", fake_run)
    result = queue.execute_paid("collection", ready["run_id"],
                                row=approved(**{
                                    "Competitors approved": True,
                                    "Competitor list hash": competitor_hash,
                                    "Approved competitors hash": competitor_hash}))
    assert result["next_status"] == "Awaiting review"
    assert calls and calls[0][0][0] == "opencode"
    assert any(fields["Status"] == "Running" for _, fields in client.updates)
    assert client.updates[-1][1]["Status"] == "Awaiting review"
    entry = queue.state.get("1")
    assert entry["active_stage"] is None


def test_auto_paid_starts_discovery_after_scope_approval(tmp_path, monkeypatch, paid_enabled):
    client = FakeClient([approved(**{"Approved budget USD": 2})])
    queue = worker(tmp_path, client, cap=2, allow_paid=True, auto_paid=True)
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(vps_worker.subprocess, "run", fake_run)
    result = queue.poll(row_id="1")
    assert calls and calls[0][0][0] == "opencode"
    assert result[0]["auto_started"]["stage"] == "discovery"
    assert result[0]["auto_started"]["next_status"] == "Awaiting competitor approval"


def test_auto_paid_does_not_start_without_approval(tmp_path, monkeypatch, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=2, allow_paid=True, auto_paid=True)
    calls = []
    monkeypatch.setattr(vps_worker.subprocess, "run",
                        lambda *args, **kwargs: calls.append((args, kwargs)) or SimpleNamespace(returncode=0))
    result = queue.poll(row_id="1")
    assert calls == []
    assert "auto_started" not in result[0]


def test_auto_paid_starts_collection_after_competitor_gate(tmp_path, monkeypatch, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=2, allow_paid=True, auto_paid=True)
    first = queue.process_row(row())
    competitor_hash = add_competitors(queue, first["run_id"])
    add_mode(queue, first["run_id"])
    client.rows["1"] = approved(**{
        "Approved budget USD": 2,
        "Competitors approved": True,
        "Competitor list hash": competitor_hash,
        "Approved competitors hash": competitor_hash,
    })
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(vps_worker.subprocess, "run", fake_run)
    result = queue.poll(row_id="1")
    assert calls and calls[0][0][0] == "opencode"
    assert result[0]["auto_started"]["stage"] == "collection"
    assert result[0]["auto_started"]["next_status"] == "Awaiting review"


def test_auto_paid_stops_at_competitor_gate_without_auto_review(tmp_path, monkeypatch, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=2, allow_paid=True, auto_paid=True, auto_review=False)
    queue.process_row(row())
    client.rows["1"] = approved(**{"Approved budget USD": 2})
    monkeypatch.setattr(vps_worker.subprocess, "run",
                        lambda *args, **kwargs: SimpleNamespace(returncode=0))
    queue.poll(row_id="1")
    entry = queue.state.get("1")
    assert entry["stage"] == "awaiting-competitors"
    assert entry["completed_stages"] == ["discovery"]


def test_discovery_auto_review_approves_a_clean_competitor_list(tmp_path, monkeypatch, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=2, allow_paid=True, auto_review=True)
    first = queue.process_row(row())
    folder = queue.runs_dir / first["run_id"]
    (folder / "competitors.json").write_text(json.dumps(auto_competitors()), encoding="utf-8")
    add_mode(queue, first["run_id"])
    monkeypatch.setattr(vps_worker.subprocess, "run",
                        lambda *_args, **_kwargs: SimpleNamespace(returncode=0))
    result = queue.execute_paid("discovery", first["run_id"], row=approved(**{"Approved budget USD": 2}))
    assert result["next_status"] == "Ready for paid work"
    assert client.updates[-1][1]["Competitors approved"] is True
    saved = json.loads((folder / "competitors.json").read_text())
    assert saved["approved_by_user"] is True
    entry = queue.state.get("1")
    assert entry["competitor_hash"] == artifact_fingerprint(saved)
    assert (folder / "auto_review.json").is_file()


def test_discovery_auto_review_leaves_a_weak_list_for_a_human(tmp_path, monkeypatch, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=2, allow_paid=True, auto_review=True)
    first = queue.process_row(row())
    folder = queue.runs_dir / first["run_id"]
    data = auto_competitors()
    data["competitors"] = data["competitors"][:1]
    (folder / "competitors.json").write_text(json.dumps(data), encoding="utf-8")
    add_mode(queue, first["run_id"])
    monkeypatch.setattr(vps_worker.subprocess, "run",
                        lambda *_args, **_kwargs: SimpleNamespace(returncode=0))
    result = queue.execute_paid("discovery", first["run_id"], row=approved(**{"Approved budget USD": 2}))
    assert result["next_status"] == "Awaiting competitor approval"
    assert "Auto-review" in client.updates[-1][1]["Last error"]
    saved = json.loads((folder / "competitors.json").read_text())
    assert saved["approved_by_user"] is False
    review = json.loads((folder / "auto_review.json").read_text())
    assert review["approved"] is False
    assert review["issues"]


def test_a_failed_agent_stage_is_marked_failed_and_not_retried_automatically(tmp_path, monkeypatch, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50, allow_paid=True)
    first = queue.process_row(row())
    competitor_hash = add_competitors(queue, first["run_id"])
    ready = queue.process_row(approved(**{
        "Competitors approved": True, "Competitor list hash": competitor_hash,
        "Approved competitors hash": competitor_hash}))
    monkeypatch.setattr(vps_worker.subprocess, "run",
                        lambda *_args, **_kwargs: SimpleNamespace(returncode=9))
    result = queue.execute_paid("collection", ready["run_id"],
                                row=approved(**{
                                    "Competitors approved": True,
                                    "Competitor list hash": competitor_hash,
                                    "Approved competitors hash": competitor_hash}))
    assert result["next_status"] == "Failed"
    assert "9" in client.updates[-1][1]["Last error"]


def test_a_stage_that_cannot_start_is_unlocked_and_marked_failed(tmp_path, monkeypatch, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50, allow_paid=True)
    first = queue.process_row(row())
    competitor_hash = add_competitors(queue, first["run_id"])
    ready = queue.process_row(approved(**{
        "Competitors approved": True, "Competitor list hash": competitor_hash,
        "Approved competitors hash": competitor_hash}))

    def timeout(*_args, **_kwargs):
        raise vps_worker.subprocess.TimeoutExpired(cmd="opencode", timeout=1)

    monkeypatch.setattr(vps_worker.subprocess, "run", timeout)
    with pytest.raises(vps_worker.WorkerError):
        queue.execute_paid("collection", ready["run_id"],
                           row=approved(**{
                               "Competitors approved": True,
                               "Competitor list hash": competitor_hash,
                               "Approved competitors hash": competitor_hash}))
    assert queue.state.get("1")["active_stage"] == "collection"
    assert client.updates[-1][1]["Status"] == "Running"


def test_paid_execution_needs_a_configured_spend_authority(tmp_path, monkeypatch, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50, allow_paid=True, authority="")
    first = queue.process_row(row())
    competitor_hash = add_competitors(queue, first["run_id"])
    ready = queue.process_row(approved(**{
        "Competitors approved": True, "Competitor list hash": competitor_hash,
        "Approved competitors hash": competitor_hash}))
    monkeypatch.setattr(vps_worker.subprocess, "run",
                        lambda *_args, **_kwargs: SimpleNamespace(returncode=0))
    with pytest.raises(ApprovalError) as exc:
        queue.execute_paid("collection", ready["run_id"],
                           row=approved(**{
                               "Competitors approved": True,
                               "Competitor list hash": competitor_hash,
                               "Approved competitors hash": competitor_hash}))
    assert "SPEND_AUTHORITY" in str(exc.value)


def test_a_live_row_change_after_approval_blocks_paid_execution(tmp_path, monkeypatch, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50, allow_paid=True)
    queue.process_row(row())
    approved_row = approved()
    result = queue.process_row(approved_row)
    changed = dict(approved_row)
    changed["Product"] = "skincare with masks and serums"
    monkeypatch.setattr(vps_worker.subprocess, "run",
                        lambda *_args, **_kwargs: SimpleNamespace(returncode=0))
    with pytest.raises(ApprovalError) as exc:
        queue.execute_paid("discovery", result["run_id"], row=changed)
    assert "live row" in str(exc.value)


def test_a_completed_paid_stage_cannot_run_twice(tmp_path, monkeypatch, paid_enabled):
    client = FakeClient([row()])
    queue = worker(tmp_path, client, cap=50, allow_paid=True)
    first = queue.process_row(row())
    competitor_hash = add_competitors(queue, first["run_id"])
    ready = queue.process_row(approved(**{
        "Competitors approved": True, "Competitor list hash": competitor_hash,
        "Approved competitors hash": competitor_hash}))
    approved_row = approved(**{
        "Competitors approved": True, "Competitor list hash": competitor_hash,
        "Approved competitors hash": competitor_hash})
    monkeypatch.setattr(vps_worker.subprocess, "run",
                        lambda *_args, **_kwargs: SimpleNamespace(returncode=0))
    queue.execute_paid("collection", ready["run_id"], row=approved_row)
    with pytest.raises(vps_worker.WorkerError) as exc:
        queue.execute_paid("collection", ready["run_id"], row=approved_row)
    assert "already completed" in str(exc.value)


def test_poll_finds_an_eligible_row_on_a_later_page(tmp_path):
    class PagedClient(FakeClient):
        def list_rows(self, page=1, size=100):
            if page == 1:
                terminal = dict(row(), id=10, Status="Completed")
                return {"count": 2, "next": "page2", "results": [terminal]}
            return {"count": 2, "next": None, "results": [dict(row(), id=11)]}

        def update_row(self, row_id, fields):
            self.updates.append((str(row_id), dict(fields)))
            return dict(fields)

    client = PagedClient([])
    queue = worker(tmp_path, client, cap=0)
    results = queue.poll(limit=5)
    assert [item["row_id"] for item in results] == ["11"]


def test_poll_reaches_rows_beyond_a_full_first_page(tmp_path):
    class FullPageClient(FakeClient):
        def list_rows(self, page=1, size=100):
            if page == 1:
                rows = [dict(row(), id=i, Status="Submitted") for i in range(1, 101)]
                return {"count": 101, "next": "page2", "results": rows}
            return {"count": 101, "next": None, "results": [dict(row(), id=101, Status="Submitted")]}

        def update_row(self, row_id, fields):
            self.updates.append((str(row_id), dict(fields)))
            return dict(fields)

    client = FullPageClient([])
    queue = worker(tmp_path, client, cap=0)
    seen = set()
    for _ in range(2):
        seen.update(item["row_id"] for item in queue.poll(limit=100))
    assert "101" in seen


def test_poll_reaches_a_row_after_five_full_pages(tmp_path, monkeypatch):
    class SixPageClient(FakeClient):
        def list_rows(self, page=1, size=100):
            if page <= 5:
                rows = [dict(row(), id=(page - 1) * 100 + i, Status="Submitted")
                        for i in range(1, 101)]
                return {"count": 501, "next": f"page{page + 1}", "results": rows}
            return {"count": 501, "next": None,
                    "results": [dict(row(), id=601, Status="Submitted")]}

    client = SixPageClient([])
    queue = worker(tmp_path, client, cap=0)
    monkeypatch.setattr(queue, "process_row", lambda row, overrides=None: {
        "row_id": str(row["id"]), "run_id": "stub", "status": "Submitted",
        "stage": "stub", "folder": "", "blockers": [], "questions": [],
        "assumptions": [], "assessment": {}})
    processed = queue.poll(limit=700)
    assert "601" in {item["row_id"] for item in processed}


def test_poll_skips_a_running_row_owned_by_this_worker(tmp_path):
    running = row()
    running["Status"] = "Running"
    client = FakeClient([running])
    queue = worker(tmp_path, client, cap=50)
    queue.state.put("1", {"row_id": "1", "active_stage": "collection",
                          "stage": "running-collection"})
    assert queue.poll(limit=10) == []
    assert client.updates == []


def test_fixture_with_a_missing_email_is_marked_needs_clarification(tmp_path):
    broken = row()
    broken["Contact email"] = ""
    client = FakeClient([broken])
    queue = worker(tmp_path, client, cap=50)
    result = queue.process_row(broken)
    assert result["status"] == "Needs clarification"
    assert any("Contact email" in item for item in result["blockers"])
