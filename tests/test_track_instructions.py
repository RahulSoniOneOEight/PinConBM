"""Keep the documented three-track contract aligned across skills and host agents."""

import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from registry import TRACK_MIGRATION, collect, main  # noqa: E402


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_registry_matches_skill_metadata_and_three_track_path():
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
        assert skill["track_status"] == ("scope" if skill["order"] < 3 else "ready")
        assert skill["description"] in read(skill["path"])
        if skill["order"] >= 3:
            body = read(skill["path"])
            assert "Legacy-only" not in skill["description"]
            assert "mode" in body


def test_registry_list_and_show_disclose_track_status(capsys):
    assert main(["list"]) == 0
    listing = capsys.readouterr().out
    assert listing.count("[tracked: scope]") == 2
    assert listing.count("[tracked: ready]") == 6
    assert "[conditional approval]" in listing
    assert main(["show", "creative-collection"]) == 0
    assert '"track_status": "ready"' in capsys.readouterr().out


@pytest.mark.parametrize("name", ("collector", "analyst", "checker"))
def test_worker_and_host_wrapper_describe_the_track_flow(name):
    brief = read(f"agents/{name}.md")
    wrapper = read(f".opencode/agents/{name}.md")
    assert "mode" in brief
    assert "kind" in brief
    assert "Read `<run>/brief.json` first" in wrapper
    assert "follow" in wrapper and "exactly" in wrapper
    assert "Legacy-only" not in wrapper


@pytest.mark.parametrize("number", range(1, 5))
def test_browser_locked_collectors_keep_gate(number):
    wrapper = read(f".opencode/agents/collector{number}.md")
    assert "Read `<run>/brief.json` first" in wrapper
    assert f"Use only `browser{number}`" in wrapper


def test_pipeline_wiring_is_consistent():
    intake = read("skills/brief-intake/SKILL.md")
    discovery = read("skills/competitor-discovery/SKILL.md")
    collection = read("skills/creative-collection/SKILL.md")
    synthesis = read("skills/benchmark-synthesis/SKILL.md")
    recommendation = read("skills/content-recommendation/SKILL.md")
    report = read("skills/report-document/SKILL.md")
    review = read("skills/report-review/SKILL.md")
    assert "tools/select_track.py" in intake
    assert "pipeline.py <run> track" in intake
    assert "--apply --mode partial" in intake and "--apply --mode launch" in intake
    assert "After approval, continue" in discovery
    assert "stop before step 3" not in discovery
    assert "auto_review.py" in discovery and "PINCON_AUTO_REVIEW" in discovery
    assert "parts/roster-C<n>.json" in collection
    assert "merge_roster.py" in collection
    assert "Not an ad" in collection and "no c0" in collection.lower()
    assert "tracked_stats.py" in synthesis and "tracked_decide.py" in synthesis
    assert "tracked_synthesis.schema.json" in synthesis
    assert "tracked_recommendations.schema.json" in recommendation
    assert "render_tracked.py" in report
    assert "report_summary.html" in report and "report_detailed.html" in report
    assert "workbook_build.py" in report
    assert "calendar_build.py" in report
    assert "review_tracked.py" in review
    assert "workbook_build.py" in review
    assert "spreadsheet" in review.lower()
