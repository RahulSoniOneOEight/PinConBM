import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from creative_registry import add_run, check_registry, search  # noqa: E402
from validate import analysis_errors, schema_errors  # noqa: E402

PARAMS = {p["id"]: p for p in json.loads((ROOT / "knowledge/parameters.json").read_text(encoding="utf-8"))}


def finding(pid):
    p = PARAMS[pid]
    m = p["photo"][0]
    return {"evidence": ["image"], "finding": f"Observed {p['name']}",
            "option": p["options"][0] if p["options"] else None,
            "visible": True, "where": [{"layer": m["layer"], "assets": m["assets"]}]}


def make_run(folder, complete=True):
    folder.mkdir(parents=True)
    (folder / "brief.json").write_text(json.dumps({
        "brand": "CompanyX", "product": "Vitamin C serum", "product_type": "serum",
        "product_scope": "model", "market": "India", "platforms": ["Instagram"],
        "time_window_days": 90, "creatives_per_competitor": 1, "mode": "partial",
        "mode_reason": "site page", "scope_date": "2026-12-01",
        "scope_sources": ["https://example.com/site"],
        "scope_evidence": [{"kind": "site_page", "product_match": "this_product",
                            "source_url": "https://example.com/site"}]}), encoding="utf-8")
    (folder / "competitors.json").write_text(json.dumps({
        "approved_by_user": True, "brand": {"name": "CompanyX"},
        "competitors": [{"name": "Rival", "why": "same shelf",
                         "sources": ["https://example.com/rival"],
                         "product_name": None, "product_page": None, "product_image": None,
                         "website": None, "instagram": None, "facebook": None, "youtube": None,
                         "ad_library": None, "google_ads_transparency": None}]}), encoding="utf-8")
    creatives = [
        {"id": "C1-1", "competitor": "Rival", "link": "https://example.com/C1-1",
         "platform": "Meta", "placement": "Feed", "format": "Image",
         "product_shown": "serum", "product_match": "Exact product", "kind": "ad",
         "paid_or_organic": "Paid", "date_seen": "2026-12-01", "media": [],
         "selection_reason": "test"},
        {"id": "C0-1", "competitor": "CompanyX", "link": "https://example.com/C0-1",
         "platform": "Meta", "placement": "Own site", "format": "Image",
         "product_shown": "serum", "product_match": "Exact product", "kind": "pack_shot",
         "paid_or_organic": "Not an ad", "date_seen": "2026-12-01", "media": [],
         "selection_reason": "pack"},
    ]
    (folder / "creatives.json").write_text(json.dumps({"creatives": creatives}), encoding="utf-8")
    findings = {pid: finding(pid) for pid, p in PARAMS.items()
                if p["applies_to"] in ("Both", "Image")}
    if not complete:
        findings.pop("B02", None)
    analysis = {"creative_id": "C1-1", "version": 2, "format": "Image", "findings": findings}
    assert schema_errors(analysis, "analysis") == []
    if complete:
        assert analysis_errors(analysis) == []
    (folder / "analysis").mkdir()
    (folder / "analysis" / "C1-1.json").write_text(json.dumps(analysis), encoding="utf-8")


def test_add_run_indexes_only_scored_material_and_supports_search(tmp_path):
    run, registry = tmp_path / "run", tmp_path / "registry"
    make_run(run)
    added, skipped = add_run(run, registry, category="skincare", tags=["serum", "launch"])
    assert added and not skipped
    assert len(added) == 1
    index = json.loads((registry / "index.json").read_text())
    assert index["records"][0]["record_id"] == added[0]
    assert "B02:Question" in index["records"][0]["options"]
    assert search(registry, category="skincare", format_="Image")[0]["record_id"] == added[0]
    assert search(registry, parameter="B02", option="Question")[0]["record_id"] == added[0]
    assert search(registry, brand="CompanyX") == []
    assert search(registry, brand="Rival")[0]["record_id"] == added[0]
    assert (registry / "creatives" / f"{added[0]}.json").exists()


def test_incomplete_analysis_and_pack_are_not_archived(tmp_path):
    run, registry = tmp_path / "run", tmp_path / "registry"
    make_run(run, complete=False)
    added, skipped = add_run(run, registry)
    assert added == []
    assert any("not complete" in line for line in skipped)
    assert not (registry / "creatives").exists() or not list((registry / "creatives").glob("*.json"))


def test_registry_check_detects_fingerprint_and_staleness(tmp_path):
    run, registry = tmp_path / "run", tmp_path / "registry"
    make_run(run)
    added, _ = add_run(run, registry)
    path = registry / "creatives" / f"{added[0]}.json"
    record = json.loads(path.read_text())
    record["freshness"]["last_verified"] = (date.today() - timedelta(days=400)).isoformat()
    path.write_text(json.dumps(record), encoding="utf-8")
    issues, stale = check_registry(registry)
    assert stale == added
    record["analysis"]["findings"]["B02"]["finding"] = "tampered"
    path.write_text(json.dumps(record), encoding="utf-8")
    issues, _ = check_registry(registry)
    assert any("fingerprint does not match" in i for i in issues)
