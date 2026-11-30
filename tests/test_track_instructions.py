"""Keep the documented migration gate aligned across skills and host agents."""

import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from registry import TRACK_MIGRATION, collect, main  # noqa: E402


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_registry_matches_skill_metadata_and_explicit_migration_gate():
    skills, errors = collect()
    assert errors == []
    registry = json.loads(read("skills/registry.json"))
    assert registry == {
        "agent": "content-benchmark",
        "track_migration": TRACK_MIGRATION,
        "order": [skill["name"] for skill in skills],
        "skills": skills,
    }
    for skill in skills:
        assert skill["track_status"] == ("scope" if skill["order"] < 3 else "blocked")
        assert skill["description"] in read(skill["path"])
        if skill["order"] >= 3:
            assert skill["description"].startswith("Legacy-only")
            assert "mode" in read(skill["path"])
            assert "legacy" in read(skill["path"]).lower()


def test_registry_list_and_show_disclose_track_gate(capsys):
    assert main(["list"]) == 0
    listing = capsys.readouterr().out
    assert listing.count("[tracked: scope only]") == 2
    assert listing.count("[legacy only; tracked: blocked]") == 6
    assert "[conditional approval]" in listing
    assert main(["show", "creative-collection"]) == 0
    assert '"track_status": "blocked"' in capsys.readouterr().out


@pytest.mark.parametrize("name", ("collector", "analyst", "checker"))
def test_worker_and_host_wrapper_refuse_explicit_modes(name):
    brief = read(f"agents/{name}.md")
    wrapper = read(f".opencode/agents/{name}.md")
    assert "Read `<run>/brief.json` first" in brief
    assert "report `BLOCKED" in brief
    assert "without* `mode`" in brief or "without `mode`" in brief
    assert "Read `<run>/brief.json` first" in wrapper
    assert "report `BLOCKED`" in wrapper
    assert "legacy" in wrapper.lower()


@pytest.mark.parametrize("number", range(1, 5))
def test_browser_locked_collectors_keep_gate(number):
    wrapper = read(f".opencode/agents/collector{number}.md")
    assert "Read `<run>/brief.json` first" in wrapper
    assert "report `BLOCKED`" in wrapper
    assert f"Use only `browser{number}`" in wrapper


def test_scope_and_delivery_boundary_is_consistent():
    intake = read("skills/brief-intake/SKILL.md")
    discovery = read("skills/competitor-discovery/SKILL.md")
    collection = read("skills/creative-collection/SKILL.md")
    report = read("skills/report-document/SKILL.md")
    review = read("skills/report-review/SKILL.md")
    assert "tools/select_track.py" in intake
    assert "--apply --mode partial" in intake and "--apply --mode launch" in intake
    assert "after the client" in intake
    assert "3–5" in discovery and "approved_by_user" in discovery
    assert "stop before step 3" in discovery
    assert "roster.json" in collection and "C0" in collection
    assert "report_summary.html" in report
    assert "report_detailed.html" in report
    assert "ten-section" in report and "seven-section" in report
    assert "Do not produce a" in review and "review.json" in review
    assert "stop before step 3" in read("AGENTS.md")
