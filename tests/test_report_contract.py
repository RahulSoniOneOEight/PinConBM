import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from report_contract import (  # noqa: E402
    applicable_parameters, confidence, decisions_unlocked, glossary_issues,
    require_implemented_track, suggested_track,
)


@pytest.mark.parametrize(
    ("creatives", "brands", "expected"),
    [(0, 0, "low"), (4, 3, "low"), (15, 1, "low"),
     (5, 2, "medium"), (15, 2, "medium"), (14, 5, "medium"),
     (15, 3, "high")],
)
def test_confidence_every_boundary(creatives, brands, expected):
    assert confidence(creatives, brands) == expected


def test_track_unlocks_are_distinct():
    assert decisions_unlocked("benchmark", 5, 2)
    assert decisions_unlocked("partial", 5, 2)
    assert not decisions_unlocked("launch", 8, 3)
    assert not decisions_unlocked("launch", 9, 2)
    assert decisions_unlocked("launch", 9, 3)


def test_formats_use_applicable_denominator():
    assert len(applicable_parameters(["Image"])) == 44
    assert len(applicable_parameters(["Carousel"])) == 44
    assert len(applicable_parameters(["Image", "Video"])) == 54
    assert len(applicable_parameters(["Video"])) == 54
    assert not applicable_parameters([])


def test_pack_only_track_requires_human_choice():
    assert suggested_track(1, 0, False) == "benchmark"
    assert suggested_track(0, 3, False) == "benchmark"
    assert suggested_track(0, 2, False) == "partial"
    assert suggested_track(0, 0, True) == "partial"
    assert suggested_track(0, 0, False, pack_or_logo_only=True) is None
    assert suggested_track(0, 0, False) == "launch"


def test_new_runs_cannot_silently_render_the_old_report(tmp_path):
    (tmp_path / "brief.json").write_text(json.dumps({"mode": "launch"}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="No report was written"):
        require_implemented_track(tmp_path)
    (tmp_path / "brief.json").write_text("{}", encoding="utf-8")
    require_implemented_track(tmp_path)  # legacy run remains usable


def test_glossary_meets_the_spec():
    assert not glossary_issues()
