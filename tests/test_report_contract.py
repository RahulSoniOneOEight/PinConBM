import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from report_contract import (  # noqa: E402
    applicable_parameters, confidence, decisions_unlocked, glossary_issues,
    require_implemented_track, scope_decision, suggested_track, track_issues,
)
from select_track import select  # noqa: E402


def brief(items):
    return {
        "brand": "Example", "product": "Coffee", "product_type": "coffee",
        "product_scope": "model", "market": "India", "platforms": ["Instagram"],
        "time_window_days": 90, "creatives_per_competitor": 3,
        "scope_date": "2026-11-30",
        "scope_sources": ["https://www.instagram.com/example/"],
        "scope_evidence": items,
    }


def material(kind, url, match="this_product", published=None, active=None):
    item = {"kind": kind, "source_url": f"https://example.com/{url}",
            "product_match": match}
    if published is not None:
        item["published"] = published
    if active is not None:
        item["active"] = active
    return item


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


def test_scope_uses_unique_product_posts_in_window():
    items = [material("organic_post", "one", published="2026-11-30"),
             material("organic_post", "one", published="2026-11-30"),
             material("organic_post", "two", published="2026-09-02"),
             material("organic_post", "old", published="2026-09-01")]
    assert scope_decision(brief(items))[0] == "partial"
    items.append(material("organic_post", "three", published="2026-11-01"))
    assert scope_decision(brief(items))[0] == "benchmark"


def test_active_ad_qualifies_and_other_product_does_not():
    old_active = material("paid_ad", "ad", published="2024-01-01", active=True)
    assert scope_decision(brief([old_active]))[0] == "benchmark"
    assert scope_decision(brief([dict(old_active, product_match="other_product")]))[0] == "partial"
    assert scope_decision(brief([material("old_creative", "ancient", published="2024-01-01")]))[0] == "launch"


def test_scope_requires_sources_and_dated_organic_posts():
    with pytest.raises(ValueError, match="source"):
        scope_decision({**brief([]), "scope_sources": []})
    with pytest.raises(ValueError, match="publication date"):
        scope_decision(brief([material("organic_post", "undated")]))
    with pytest.raises(ValueError, match="future publication"):
        scope_decision(brief([material("organic_post", "future", published="2027-01-01")]))


def test_validate_track_rejects_unsourced_mode_and_pack_guess():
    b = {**brief([]), "mode": "benchmark", "mode_reason": "guess"}
    assert any("conflicts" in e for e in track_issues(b))
    b = {**brief([material("pack_shot", "pack")]), "mode": "launch", "mode_reason": "pack only"}
    assert any("client" in e for e in track_issues(b))
    assert not track_issues({**b, "mode_selected_by_user": True})


def test_select_track_preview_and_apply(tmp_path):
    path = tmp_path / "brief.json"
    b = brief([material("organic_post", "one", published="2026-11-30")])
    path.write_text(json.dumps(b), encoding="utf-8")
    assert select(tmp_path)[0] == "partial"
    assert "mode" not in json.loads(path.read_text(encoding="utf-8"))
    assert select(tmp_path, apply=True)[0] == "partial"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["mode"] == "partial" and saved["mode_reason"]
    with pytest.raises(ValueError, match="not launch"):
        select(tmp_path, chosen="launch")


def test_pack_only_needs_user_choice(tmp_path):
    path = tmp_path / "brief.json"
    path.write_text(json.dumps(brief([material("pack_shot", "pack")])), encoding="utf-8")
    with pytest.raises(ValueError, match="ask the client"):
        select(tmp_path)
    assert select(tmp_path, apply=True, chosen="launch")[0] == "launch"
    assert json.loads(path.read_text(encoding="utf-8"))["mode_selected_by_user"] is True
