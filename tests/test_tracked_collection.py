import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from merge_parts import problems_and_creatives  # noqa: E402
from merge_roster import merge  # noqa: E402
from tracked_run import tracked_issues  # noqa: E402
from validate import check_file  # noqa: E402


def base(folder, mode="launch", competitors=3):
    folder.mkdir(parents=True)
    (folder / "parts").mkdir()
    brief = {"brand": "Our Brand", "product": "Serum", "product_type": "serum",
             "product_scope": "model", "market": "India", "platforms": ["Instagram"],
             "time_window_days": 90, "creatives_per_competitor": 3,
             "brand_creatives": 0, "mode": mode, "mode_reason": "test",
             "scope_date": "2026-11-30",
             "scope_sources": ["https://example.com/check"],
             "scope_evidence": []}
    (folder / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
    comps = {"approved_by_user": True,
             "brand": {"name": "Our Brand", "pack_assets": []},
             "competitors": [
                 {"name": f"Rival {i}", "why": "test", "sources": [f"https://example.com/{i}"]}
                 for i in range(1, competitors + 1)]}
    for c in comps["competitors"]:
        c.update(product_name=None, product_page=None, product_image=None,
                 website=None, instagram=None, facebook=None, youtube=None,
                 ad_library=None, google_ads_transparency=None)
    (folder / "competitors.json").write_text(json.dumps(comps), encoding="utf-8")


def roster_row(brand, url="https://example.com/post"):
    return {"brand": brand, "activity": "Reel", "type": "Organic post",
            "channel": "Instagram", "paid_or_organic": "Organic",
            "date_precision": "day", "start_date": "2026-11-10", "end_date": None,
            "ongoing": False, "date_basis": "From post", "source_url": url,
            "creative_ids": []}


def test_roster_parts_merge_with_brief_window(tmp_path):
    run = tmp_path / "run"
    base(run)
    for i in range(1, 4):
        (run / "parts" / f"roster-C{i}.json").write_text(json.dumps(
            {"activities": [roster_row(f"Rival {i}")]}), encoding="utf-8")
        assert check_file(run, f"parts/roster-C{i}.json") == 0
    assert merge(run) == 0
    roster = json.loads((run / "roster.json").read_text())
    assert roster["period_start"] == "2026-09-02"
    assert roster["period_end"] == "2026-11-30"
    assert len(roster["activities"]) == 3


def test_roster_part_rejects_wrong_brand_and_bad_source(tmp_path, capsys):
    run = tmp_path / "run"
    base(run)
    row = roster_row("Rival 2")
    (run / "parts" / "roster-C1.json").write_text(json.dumps({"activities": [row]}), encoding="utf-8")
    assert check_file(run, "parts/roster-C1.json") == 1
    assert "expected 'Rival 1'" in capsys.readouterr().out
    row = roster_row("Rival 1", "file:///local/not-public")
    (run / "parts" / "roster-C1.json").write_text(json.dumps({"activities": [row]}), encoding="utf-8")
    assert check_file(run, "parts/roster-C1.json") == 1


def test_launch_merger_has_no_c0_scope(tmp_path):
    run = tmp_path / "run"
    base(run)
    for i in range(1, 4):
        (run / "parts" / f"C{i}.json").write_text(json.dumps({"creatives": []}), encoding="utf-8")
    (run / "parts" / "C0.json").write_text(json.dumps({"creatives": []}), encoding="utf-8")
    problems, _ = problems_and_creatives(run)
    assert any("outside this track's scope" in p for p in problems)
    (run / "parts" / "C0.json").unlink()
    problems, _ = problems_and_creatives(run)
    assert problems == []


def test_launch_pilot_threshold_uses_market_creatives_only(tmp_path):
    from tracked_run import pilot_mode
    run = tmp_path / "run"
    base(run)
    rows = []
    for i in range(1, 4):
        rows.append({"id": f"C{i}-1", "competitor": f"Rival {i}",
                     "link": "https://example.com/ad", "platform": "Meta",
                     "placement": "Feed", "format": "Image", "product_shown": "serum",
                     "product_match": "Exact product", "kind": "ad",
                     "paid_or_organic": "Paid", "date_seen": "2026-11-30", "media": [],
                     "selection_reason": "test"})
    (run / "creatives.json").write_text(json.dumps({"creatives": rows}), encoding="utf-8")
    assert pilot_mode(run) is True
    for i in range(1, 4):
        for k in range(2, 5):
            rows.append({**rows[i - 1], "id": f"C{i}-{k}"})
    (run / "creatives.json").write_text(json.dumps({"creatives": rows}), encoding="utf-8")
    assert pilot_mode(run) is False


def test_benchmark_requires_brand_part_and_launch_refuses_c0_material(tmp_path):
    run = tmp_path / "run"
    base(run, "benchmark")
    for i in range(1, 4):
        (run / "parts" / f"C{i}.json").write_text(json.dumps({"creatives": []}), encoding="utf-8")
    problems, _ = problems_and_creatives(run)
    assert any("C0.json missing" in p for p in problems)
    brief = json.loads((run / "brief.json").read_text())
    brief["mode"] = "launch"
    (run / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
    (run / "creatives.json").write_text(json.dumps({"creatives": [{
        "id": "C0-1", "competitor": "Our Brand", "link": "https://example.com/ad",
        "platform": "Meta", "placement": "Feed", "format": "Image",
        "product_shown": "serum", "product_match": "Exact product", "kind": "ad",
        "paid_or_organic": "Paid", "date_seen": "2026-11-30", "media": [],
        "selection_reason": "test"}]}), encoding="utf-8")
    assert any("launch has no brand ad baseline" in x for x in tracked_issues(run))
