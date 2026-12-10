"""No status label or form submission may authorize spending by itself."""

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from approval import ApprovalError, assess, fingerprint, require  # noqa: E402
from intake import build  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "foxtale_request.json"
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def request():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def brief():
    return build(request(), today=date(2026, 12, 10))["brief"]


def approved_row():
    row = request()
    row.update({
        "Scope approved": True,
        "Budget approved": True,
        "Approved budget USD": 25,
        "Approved for paid run": True,
        "Approval by": "Rahul",
        "Approval date": "2026-12-10T09:00:00Z",
        "Competitor list hash": "abc123",
        "Approved competitors hash": "abc123",
        "Competitors approved": False,
    })
    return row


def test_unapproved_form_submission_is_blocked():
    row = request()
    result = assess(row, brief(), 50, approved_fingerprint=fingerprint(brief()), now=NOW)
    assert result["spend_permitted"] is False
    assert all(not gate["allowed"] for gate in result["gates"].values())
    assert any("Scope approved" in issue for issue in result["gates"]["discovery"]["issues"])


def test_full_scope_and_budget_allow_discovery_but_not_collection():
    scope = brief()
    result = assess(approved_row(), scope, 50, approved_fingerprint=fingerprint(scope), now=NOW)
    assert result["spend_permitted"] is True
    assert result["gates"]["discovery"]["allowed"] is True
    assert result["gates"]["collection"]["allowed"] is False
    assert any("Competitors approved" in issue for issue in result["gates"]["collection"]["issues"])


def test_competitor_approval_unlocks_collection_but_not_publishing():
    row = approved_row()
    row["Competitors approved"] = True
    scope = brief()
    result = assess(row, scope, 50, approved_fingerprint=fingerprint(scope), now=NOW)
    assert result["gates"]["collection"]["allowed"] is True
    assert result["gates"]["publish"]["allowed"] is False
    assert any("Review passed" in issue for issue in result["gates"]["publish"]["issues"])


def test_paid_run_requires_the_human_run_checkbox():
    row = approved_row()
    row["Approved for paid run"] = False
    scope = brief()
    result = assess(row, scope, 50, approved_fingerprint=fingerprint(scope), now=NOW)
    assert result["spend_permitted"] is False
    assert any("Approved for paid run" in issue for issue in result["gates"]["discovery"]["issues"])


def test_a_changed_competitor_list_invalidates_approval():
    row = approved_row()
    row["Competitors approved"] = True
    row["Approved competitors hash"] = "old-list"
    scope = brief()
    result = assess(row, scope, 50, approved_fingerprint=fingerprint(scope), now=NOW)
    assert result["gates"]["collection"]["allowed"] is False
    assert any("competitor list" in issue for issue in result["gates"]["collection"]["issues"])


def test_every_publish_gate_must_pass():
    row = approved_row()
    row["Competitors approved"] = True
    row["Review passed"] = True
    scope = brief()
    result = assess(row, scope, 50, approved_fingerprint=fingerprint(scope), now=NOW)
    assert result["gates"]["publish"]["allowed"] is True


def test_a_budget_above_the_worker_cap_is_refused():
    scope = brief()
    result = assess(approved_row(), scope, 10, approved_fingerprint=fingerprint(scope), now=NOW)
    assert result["spend_permitted"] is False
    assert any("exceeds the worker cap" in issue for issue in result["gates"]["discovery"]["issues"])


def test_a_zero_cap_disables_all_paid_work():
    scope = brief()
    result = assess(approved_row(), scope, 0, approved_fingerprint=fingerprint(scope), now=NOW)
    assert result["spend_permitted"] is False
    assert any("paid work is disabled" in issue for issue in result["gates"]["discovery"]["issues"])


def test_missing_approver_date_or_amount_is_refused():
    scope = brief()
    for field in ("Approval by", "Approval date", "Approved budget USD"):
        row = approved_row()
        row[field] = None
        result = assess(row, scope, 50, approved_fingerprint=fingerprint(scope), now=NOW)
        assert result["spend_permitted"] is False, field


def test_a_string_false_is_not_an_approval():
    row = approved_row()
    row["Scope approved"] = "false"
    scope = brief()
    result = assess(row, scope, 50, approved_fingerprint=fingerprint(scope), now=NOW)
    assert result["spend_permitted"] is False
    assert any("Scope approved is not set" in issue for issue in result["gates"]["discovery"]["issues"])


def test_a_future_approval_date_is_refused():
    row = approved_row()
    row["Approval date"] = "2027-01-01T00:00:00Z"
    scope = brief()
    result = assess(row, scope, 50, approved_fingerprint=fingerprint(scope), now=NOW)
    assert any("future" in issue for issue in result["gates"]["discovery"]["issues"])


def test_strategy_fields_are_part_of_the_approved_scope():
    scope = brief()
    before = fingerprint(scope)
    scope["brand_positioning"] = "Science-backed skincare for Indian skin"
    assert fingerprint(scope) != before


def test_a_changed_brief_invalidates_the_approval():
    scope = brief()
    old = fingerprint(scope)
    scope["market"] = "United Kingdom"
    result = assess(approved_row(), scope, 50, approved_fingerprint=old, now=NOW)
    assert result["spend_permitted"] is False
    assert any("brief changed" in issue for issue in result["gates"]["discovery"]["issues"])


def test_an_approval_without_a_stored_hash_is_not_enough():
    scope = brief()
    result = assess(approved_row(), scope, 50, approved_fingerprint=None, now=NOW)
    assert result["spend_permitted"] is False
    assert any("No approved scope hash" in issue for issue in result["gates"]["discovery"]["issues"])


def test_require_raises_for_a_blocked_stage():
    scope = brief()
    result = assess(request(), scope, 50, approved_fingerprint=fingerprint(scope), now=NOW)
    try:
        require("discovery", result)
    except ApprovalError as exc:
        assert "discovery is blocked" in str(exc)
    else:
        raise AssertionError("require should have raised")
