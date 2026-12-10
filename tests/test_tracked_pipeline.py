import json
import sys
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from render_tracked import build as render_tracked  # noqa: E402
from workbook_build import build as build_workbook, safe_text  # noqa: E402
from review_tracked import check as review_tracked  # noqa: E402
from tracked_decide import decide  # noqa: E402
from tracked_run import tracked_issues  # noqa: E402
from tracked_stats import stats  # noqa: E402
from validate import analysis_errors, schema_errors  # noqa: E402

PARAMS = {p["id"]: p for p in json.loads((ROOT / "knowledge/parameters.json").read_text(encoding="utf-8"))}


def png(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (320, 400), "#cc8866").save(path)


def finding(pid, fmt):
    p = PARAMS[pid]
    maps = p["video"] if fmt == "Video" else p["photo"]
    m = maps[0]
    where = {"layer": m["layer"], "assets": m["assets"]}
    if fmt == "Video":
        where["shot"] = m.get("shot") or "SH1 Hook"
    return {"evidence": ["image"], "finding": f"Observed {p['name']}",
            "option": p["options"][0] if p["options"] else None,
            "visible": True, "where": [where]}


def make_run(folder, mode="benchmark", count=2):
    folder.mkdir(parents=True)
    brief = {"brand": "Our Brand", "product": "Serum", "product_type": "serum",
             "product_scope": "model", "market": "India", "platforms": ["Instagram"],
             "time_window_days": 90, "creatives_per_competitor": 3,
             "brand_creatives": 2 if mode != "launch" else 0,
             "mode": mode, "mode_reason": "test evidence", "scope_date": "2026-11-30",
             "scope_sources": ["https://example.com/check"],
             "scope_evidence": ([{"kind": "paid_ad", "product_match": "this_product",
                                  "source_url": "https://example.com/ad", "active": True}]
                                if mode == "benchmark" else
                                [{"kind": "site_page", "product_match": "this_product",
                                  "source_url": "https://example.com/site"}]),
             "price": "INR 500", "where_sold": "D2C", "audience": "Young buyers",
             "plan": {"promise": "Clear skin", "proof": ["Dermat tested"],
                      "assets": ["logo"], "channels": ["Instagram"],
                      "budget_level": "small paid", "launch_window": "January"}}
    if mode == "launch":
        brief["scope_evidence"] = []
    (folder / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
    comps = {"approved_by_user": True,
             "brand": {"name": "Our Brand", "product_name": "Serum", "product_page": None,
                       "product_image": None, "website": None, "instagram": None,
                       "facebook": None, "youtube": None, "ad_library": None,
                       "google_ads_transparency": None},
             "competitors": [
                 {"name": "Rival One", "why": "Same shelf", "product_name": "Rival serum",
                  "product_page": None, "product_image": None, "website": None,
                  "instagram": None, "facebook": None, "youtube": None, "ad_library": None,
                  "google_ads_transparency": None, "sources": ["https://example.com/r1"]},
                 {"name": "Rival Two", "why": "Same price", "product_name": "Other serum",
                  "product_page": None, "product_image": None, "website": None,
                  "instagram": None, "facebook": None, "youtube": None, "ad_library": None,
                  "google_ads_transparency": None, "sources": ["https://example.com/r2"]},
                 {"name": "Rival Three", "why": "Same buyer", "product_name": "Third serum",
                  "product_page": None, "product_image": None, "website": None,
                  "instagram": None, "facebook": None, "youtube": None, "ad_library": None,
                  "google_ads_transparency": None, "sources": ["https://example.com/r3"]},
             ]}
    (folder / "competitors.json").write_text(json.dumps(comps), encoding="utf-8")
    creatives = []
    for i, name in enumerate(["Rival One", "Rival Two", "Rival Three"][:count], 1):
        for k in range(1, 4):
            cid = f"C{i}-{k}"
            media = folder / "media" / cid / "image.png"
            png(media)
            creatives.append({
                "id": cid, "competitor": name, "link": f"https://example.com/{cid}",
                "platform": "Meta", "placement": "Feed", "format": "Image",
                "product_shown": "serum", "product_match": "Exact product",
                "paid_or_organic": "Paid" if k == 1 else "Organic",
                "kind": "ad" if k == 1 else "organic", "date_seen": "2026-11-30",
                "duration_s": None, "copy": "copy", "media": [str(media.relative_to(folder))],
                "frames": [], "notes": "", "selection_reason": "test", "started_running": None,
                "days_running": None, "versions": None, "published": "2026-11-01",
                "views": None, "likes": None, "comments": None, "cuts_s": [],
                "transcript": None,
            })
    if mode != "launch":
        for k in range(1, 3):
            cid = f"C0-{k}"
            media = folder / "media" / cid / "image.png"
            png(media)
            creatives.append({
                "id": cid, "competitor": "Our Brand", "link": f"https://example.com/{cid}",
                "platform": "Meta", "placement": "Feed", "format": "Image",
                "product_shown": "serum", "product_match": "Exact product",
                "paid_or_organic": "Paid" if k == 1 else "Organic",
                "kind": "ad" if k == 1 else ("draft" if mode == "partial" else "organic"),
                "date_seen": "2026-11-30",
                "duration_s": None, "copy": "copy", "media": [str(media.relative_to(folder))],
                "frames": [], "notes": "", "selection_reason": "brand", "started_running": None,
                "days_running": None, "versions": None, "published": "2026-11-01",
                "views": None, "likes": None, "comments": None, "cuts_s": [],
                "transcript": None,
            })
    (folder / "creatives.json").write_text(json.dumps({"creatives": creatives}), encoding="utf-8")
    for c in creatives:
        findings = {pid: finding(pid, c["format"]) for pid, p in PARAMS.items()
                    if p["applies_to"] == "Both" or p["applies_to"] == "Image"}
        data = {"creative_id": c["id"], "version": 2, "format": c["format"], "findings": findings}
        assert schema_errors(data, "analysis") == []
        assert analysis_errors(data) == []
        path = folder / "analysis" / f"{c['id']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    (folder / "log.md").write_text("", encoding="utf-8")


def content(mode, stats_data):
    score = {"lede": "Status by parameter.",
             "rows": [{"parameter": "B02", "status": "ahead" if mode != "launch" else "not_covered",
                       "market": "1 of 2", "brand": "1 of 2", "meaning": "A choice.",
                       "stats": [{"option": PARAMS["B02"]["options"][0], "n": 1, "of": 2, "group": "market"}],
                       "creatives": ["C1-1"]}]}
    standards = {"lede": "What the market repeats.",
                 "rows": [{"parameter": "B02", "option": PARAMS["B02"]["options"][0],
                           "class": "market_standard", "plan_fit": "planned", "meaning": "Expected.",
                           "stats": [{"option": PARAMS["B02"]["options"][0], "n": 2, "of": 2, "group": "market"}],
                           "creatives": ["C1-1"]}]}
    boxes = [{"key": "double_down", "title": "Double down", "meaning": "Keep it.", "items": [{"text": "Keep the hook type (B02).", "evidence": ["C0-1"], "parameter": "B02"}]},
             {"key": "fix", "title": "Fix", "meaning": "Close it.", "items": []},
             {"key": "test", "title": "Test", "meaning": "Try it.", "items": []},
             {"key": "stop", "title": "Stop", "meaning": "Drop it.", "items": []}]
    if mode == "partial":
        boxes.append({"key": "before_you_advertise", "title": "Before you advertise", "meaning": "Missing material.", "items": [{"text": "Make a video", "make": "9:16 video"}]})
    if mode == "launch":
        boxes = [{"key": "must_have", "title": "Must-haves", "meaning": "Buyers expect it.", "items": [{"text": "Show the hook type (B02).", "proof": "Dermat tested", "parameter": "B02"}]},
                 {"key": "ownable", "title": "Ownable spaces", "meaning": "Few do it.", "items": []},
                 {"key": "launch_test", "title": "Launch tests", "meaning": "Try one change.", "items": []},
                 {"key": "avoid", "title": "Avoid", "meaning": "Seen in the market.", "items": [{"text": "Unbacked claim (B18).", "evidence": ["C1-1"], "parameter": "B18"}]}]
    return {
        "version": 3, "mode": mode,
        "hero": {"title": "Rival shelf vs Our Brand", "badge": f"{mode} · 2 competitors · low confidence"},
        "actions": {"lede": "What to do.", "boxes": boxes,
                    "tests": [{"class": "adjacent", "hypothesis": "Proof lifts trust",
                               "tension": "Buyers doubt", "variant_a": "No proof",
                               "variant_b": "Proof in the first second", "metric": "Add-to-cart rate",
                               "guardrail": "Cost per order does not rise", "evidence": ["C1-1"]}]},
        "glance": {"lede": "What we learned.", "confidence": "Low confidence: 6 competitor creatives.",
                   "items": [{"label": "Pattern", "text": "2 of 2 show the pack."},
                             {"label": "Gap", "text": "1 of 2 shows proof."},
                             {"label": "Move", "text": "Test proof first."}]},
        "brief": {"paragraphs": ["We compared the shelf in India."], "method_note": "Public signals only; 54 parameters."},
        "annotations": [
            {"creative": "C1-1", "n": 1, "x": 0.5, "y": 0.2, "kind": "note",
             "title": "Pack first", "text": "The pack fills the top half."},
            {"creative": "C1-1", "n": 2, "x": 0.3, "y": 0.8, "kind": "problem",
             "title": "Faint offer", "text": "Small print at 2.1:1."},
        ] + ([{"creative": "C2-1", "n": 1, "x": 0.5, "y": 0.5, "kind": "problem",
               "title": "Unbacked claim", "text": "No proof shown."}] if mode == "launch" else []),
        "swatches": [{"label": "Offer small print", "fg": "#8A8A8A", "bg": "#F2E8DC",
                      "ratio": 2.1, "threshold": 4.5}],
        "findings": {"lede": "Three findings.", "items": [
            {"headline": "Pack first", "stat": {"value": "2", "of": 2, "label": "show the pack"},
             "key_line": "Both competitor creatives show the pack first.", "highlight": "Both",
             "detail": "A clear shelf cue.", "creatives": ["C1-1"], "icon": "images-square"},
            {"headline": "Proof rare", "stat": {"value": "1", "of": 2, "label": "show proof"},
             "key_line": "One of two shows proof.", "highlight": "One of two",
             "detail": "Proof is not standard.", "creatives": ["C2-1"], "icon": "seal-check"},
            {"headline": "Price absent", "stat": {"value": "0", "of": 2, "label": "show price"},
             "key_line": "Neither competitor shows a price.", "highlight": "Neither",
             "detail": "Price stays off the creative.", "creatives": ["C1-2"], "icon": "target"}]},
        "competitors": {"lede": "Two rivals.", "selection_rule": "Same product and price.",
                        "creative_rule": "Paid by days running, organic by views.", "gaps": []},
        "competitor_notes": {"summary": "Two different approaches.",
                             "brands": [{"name": "Rival One", "strategy": "Pack-led.", "repeats": ["Pack first"],
                                         "standout": {"creative": "C1-1", "why": "Clear"},
                                         "does_not": ["Price"], "take": "Show the pack", "avoid": "No proof"}]},
        "ideas": {"lede": "Four ideas.", "items": [
            {"type": "Launch move", "title": "Show the pack", "why": "Common.", "stage": "Awareness",
             "format": "Reel", "hook": "Open on the pack", "proof": "Dermat tested",
             "serves": "Must-have", "test": "Proof first", "creatives": ["C1-1"]},
            {"type": "Launch move", "title": "Show the lab", "why": "Rare.", "stage": "Consideration",
             "format": "Carousel", "hook": "Start at the bench", "proof": "Dermat tested",
             "serves": "Ownable", "test": "Lab story", "creatives": ["C1-1"]},
            {"type": "Launch move", "title": "Answer doubts", "why": "Proof gap.", "stage": "Action",
             "format": "Static", "hook": "Ask the question", "proof": "Dermat tested",
             "serves": "Must-have", "test": "FAQ", "creatives": ["C1-1"]},
            {"type": "Launch move", "title": "Founder note", "why": "Human cue.", "stage": "Awareness",
             "format": "Reel", "hook": "Founder speaks", "proof": "Dermat tested",
             "serves": "Ownable", "test": "Founder", "creatives": ["C1-1"]}],
            "weeks": [{"label": "Weeks 1-2", "text": "Awareness"}, {"label": "Weeks 3-5", "text": "Consideration"},
                      {"label": "Weeks 6-8", "text": "Action"}] if mode == "launch" else [],
            },
        "gallery_lede": "Every scored creative.",
        "why_selected": {c["id"]: "Test pick" for c in stats_data["_creatives"]},
        "thumbnails": {c["id"]: c["media"][0] for c in stats_data["_creatives"]},
        "creatives_lede": "All findings.",
        "hooks": {}, "story": {},
        "appendix": {"method": ["Method note."], "coverage": ["No Facebook pages."]},
    }


def freeze_content(content_data, mode):
    content_data.pop("_score", None)
    content_data.pop("_standards", None)
    content_data.pop("_creatives", None)
    if mode != "launch":
        content_data["scorecard"] = content_data.pop("scorecard")
        content_data.pop("market_standards", None)
    else:
        content_data.pop("scorecard", None)
    return content_data


def prepare(folder, mode):
    make_run(folder, mode, 3)
    stats_out = stats(folder)
    decide(folder)
    creatives = json.loads((folder / "creatives.json").read_text())["creatives"]
    data = content(mode, {"_creatives": creatives})
    data["_score"] = {"lede": "Status by parameter.",
                      "rows": [{"parameter": "B02", "status": "ahead", "market": "1 of 2",
                                "brand": "1 of 2", "meaning": "A choice.",
                                "stats": [{"option": PARAMS["B02"]["options"][0], "n": 1, "of": 2, "group": "market"}],
                                "creatives": ["C1-1"]}]}
    data["_standards"] = {"lede": "Market standards.",
                          "rows": [{"parameter": "B02", "option": PARAMS["B02"]["options"][0],
                                    "class": "market_standard", "plan_fit": "planned", "meaning": "Expected.",
                                    "stats": [{"option": PARAMS["B02"]["options"][0], "n": 2, "of": 2, "group": "market"}],
                                    "creatives": ["C1-1"]}]}
    data.pop("_creatives", None)
    data["scorecard"] = data.pop("_score")
    data["market_standards"] = data.pop("_standards")
    data["positioning_map"] = {
        "reason": "Price against proof.",
        "x": {"label": "Price", "low": "Value", "high": "Premium"},
        "y": {"label": "Proof", "low": "Claim-led", "high": "Evidence-led"},
        "points": [{"brand": "Rival One", "x": 0.7, "y": 0.6},
                   {"brand": "Our Brand", "x": 0.4, "y": 0.8, "planned": mode == "launch"}]}
    data["plan_card"] = {"title": "Your plan", "rows": [
        {"label": "Promise", "value": "Clear skin"}, {"label": "Proof", "value": "Dermat tested"}]}
    if mode == "partial":
        data["brand_material"] = {"lede": "What exists.", "rows": [
            {"id": "C0-2", "kind": "draft", "date": "2026-11-01",
             "scored_on": "Ad parameters up to this kind"}]}
    if mode != "launch":
        data.pop("market_standards")
    else:
        data.pop("scorecard")
    market_n = stats_out["market_n"]
    for row in data.get("market_standards", {}).get("rows", []):
        row["stats"] = [{"option": PARAMS["B02"]["options"][0], "n": market_n, "of": market_n, "group": "market"}]
    for row in data.get("scorecard", {}).get("rows", []):
        row["stats"] = [{"option": PARAMS["B02"]["options"][0], "n": market_n, "of": market_n, "group": "market"}]
    (folder / "report_content.json").write_text(json.dumps(data), encoding="utf-8")
    roster = {"period_start": "2026-09-02", "period_end": "2026-11-30",
              "activities": [{"brand": "Rival One", "activity": "Launch reel",
                              "type": "Launch", "channel": "Instagram", "paid_or_organic": "Organic",
                              "date_precision": "day", "start_date": "2026-11-10", "end_date": None,
                              "ongoing": False, "date_basis": "From post", "creative_ids": ["C1-1"],
                              "source_url": "https://example.com/C1-1"}]}
    (folder / "roster.json").write_text(json.dumps(roster), encoding="utf-8")
    write_synthesis_and_checks(folder, mode)
    # Authored report content is written after synthesis/recommendations.
    (folder / "report_content.json").touch()
    build_workbook(folder)
    return folder


def write_synthesis_and_checks(folder, mode):
    stats_data = json.loads((folder / "stats.json").read_text())
    option = PARAMS["B02"]["options"][0]
    count = stats_data["parameters"]["B02"]["market"]["of"]
    stat = [{"option": option, "n": count, "of": count, "group": "market"}]
    pattern = {"parameter": "B02", "class": "market_standard" if mode == "launch" else "table_stakes",
               "common": "Most use it.", "rare_or_missing": "Few skip it.",
               "evidence": ["C1-1"], "stats": stat}
    boxes = ({"double_down": ["Keep B02 (B02)."], "fix": [], "test": [], "stop": []}
             if mode != "launch" else
             {"must_haves": ["Show the pack (B02)."], "ownable": ["Show proof (B02)."],
              "launch_tests": [], "avoid": ["No unbacked claim (B18)."]})
    if mode == "partial":
        boxes["before_you_advertise"] = ["Make a video."]
    synthesis = {"version": 1, "mode": mode, "confidence": stats_data["confidence"],
                 "cohort": "3 competitors, 6 competitor creatives.", "coverage": "One source was skipped.",
                 "market_patterns": [pattern],
                 "brand_baseline": None if mode == "launch" else {
                     "note": "Brand compared where material exists.",
                     "vs_market": [{"parameter": "B02", "brand": "1 of 2", "market": f"{count} of {count}",
                                    "gap": "Even.", "evidence": ["C1-1"], "stats": stat}]},
                 "decision_summary": boxes,
                 "test_candidates": [{"class": "adjacent", "priority": "high",
                                      "hypothesis": "Proof lifts trust", "tension": "Buyers doubt",
                                      "variant_a": "No proof", "variant_b": "Proof first",
                                      "metric": "Add-to-cart rate", "heart": "adoption",
                                      "guardrail": "Cost per order does not rise", "evidence": ["C1-1"]}],
                 "headline_findings": ["One", "Two", "Three"],
                 "competitor_notes": [{"competitor": "Rival One", "note": "Pack-led.",
                                       "recurring": ["Pack"], "standout_creatives": ["C1-1"]}]}
    (folder / "synthesis.json").write_text(json.dumps(synthesis), encoding="utf-8")
    ideas = json.loads((folder / "report_content.json").read_text())["ideas"]["items"]
    recs = []
    for i in ideas:
        recs.append({"type": "Launch move" if mode == "launch" else "Proven pattern",
                     "title": i["title"], "idea": i["title"], "stage": i["stage"],
                     "format": i["format"], "hook": i["hook"],
                     "proof": i.get("proof", ""), "serves": i.get("serves", ""),
                     "test": i.get("test", ""), "why": i["why"], "based_on": ["C1-1"]})
    (folder / "recommendations.json").write_text(json.dumps({"mode": mode, "recommendations": recs}), encoding="utf-8")
    from validate import judged
    creatives = json.loads((folder / "creatives.json").read_text())["creatives"]
    for c in creatives:
        if c.get("kind") not in ("ad", "organic", "draft"):
            continue
        a = json.loads((folder / "analysis" / f"{c['id']}.json").read_text())
        answers = {}
        for pid in judged(c["format"]):
            f = a["findings"][pid]
            answers[pid] = {"option": f["option"], "visible": f["visible"], "evidence": ["image"]}
        checks = {"creative_id": c["id"], "answers": answers, "disagreements": []}
        (folder / "checks").mkdir(exist_ok=True)
        (folder / "checks" / f"{c['id']}.json").write_text(json.dumps(checks), encoding="utf-8")


@pytest.mark.parametrize("mode", ["benchmark", "partial", "launch"])
def test_tracked_run_validates_whole(tmp_path, mode):
    run = prepare(tmp_path / mode, mode)
    write_synthesis_and_checks(run, mode)
    (run / "review.json").write_text(json.dumps({
        "passed": True, "checked_at": "2026-12-01T10:00", "auto_issues": [], "manual_checks": []}),
        encoding="utf-8")
    from validate import main as validate_run
    assert validate_run(run) == 0


def test_pack_material_is_not_mistaken_for_a_scored_ad(tmp_path):
    run = prepare(tmp_path / "partial", "partial")
    pack_path = run / "media" / "C0-3" / "pack.png"
    pack_path.parent.mkdir(parents=True)
    Image.new("RGB", (320, 400), "#ffffff").save(pack_path)
    creatives = json.loads((run / "creatives.json").read_text())
    creatives["creatives"].append({
        "id": "C0-3", "competitor": "Our Brand", "link": "https://example.com/pack",
        "platform": "Meta", "placement": "Own site", "format": "Image",
        "product_shown": "serum", "product_match": "Exact product", "kind": "pack_shot",
        "paid_or_organic": "Not an ad", "date_seen": "2026-11-30",
        "media": ["media/C0-3/pack.png"], "selection_reason": "Pack supplied"})
    (run / "creatives.json").write_text(json.dumps(creatives), encoding="utf-8")
    data = json.loads((run / "report_content.json").read_text())
    data["thumbnails"]["C0-3"] = "media/C0-3/pack.png"
    data["brand_material"]["rows"].append(
        {"id": "C0-3", "kind": "pack_shot", "date": "2026-11-30", "scored_on": "Pack check only"})
    (run / "report_content.json").write_text(json.dumps(data), encoding="utf-8")
    assert render_tracked(run) == []
    assert review_tracked(run) == []


def test_tracked_review_catches_track_regressions(tmp_path):
    run = prepare(tmp_path / "launch", "launch")
    assert render_tracked(run) == []
    data = json.loads((run / "report_content.json").read_text())
    data["hero"]["badge"] = "Brand is behind"
    data["ideas"]["items"][0]["proof"] = "An invented award"
    (run / "report_content.json").write_text(json.dumps(data), encoding="utf-8")
    recs = json.loads((run / "recommendations.json").read_text())
    recs["recommendations"][0]["title"] = "A different title"
    (run / "recommendations.json").write_text(json.dumps(recs), encoding="utf-8")
    issues = review_tracked(run)
    assert any("brand-score words" in i for i in issues)
    assert any("proof not in plan.proof" in i for i in issues)
    assert any("idea 1" in i for i in issues)

    partial = prepare(tmp_path / "partial", "partial")
    assert render_tracked(partial) == []
    data = json.loads((partial / "report_content.json").read_text())
    data["scorecard"]["rows"][0].update(parameter="B29", status="behind", stats=[])
    (partial / "report_content.json").write_text(json.dumps(data), encoding="utf-8")
    assert any("no brand material" in i for i in review_tracked(partial))


@pytest.mark.parametrize("mode", ["benchmark", "partial", "launch"])
def test_tracked_pipeline_renders_and_reviews(tmp_path, mode):
    run = prepare(tmp_path / mode, mode)
    assert tracked_issues(run) == []
    assert render_tracked(run) == []
    assert (run / "report_summary.html").exists()
    assert (run / "report_detailed.html").exists()
    html = (run / "report_detailed.html").read_text(encoding="utf-8")
    for num in ("01", "02", "03", "04", "05", "06", "07"):
        assert f">{num}<" in html
    assert "Glossary" in html
    assert review_tracked(run) == []
    if mode == "launch":
        assert "Must-haves" in html and "Weeks 1-2" in html
        assert "scorecard" not in html.lower()
    if mode == "partial":
        assert "Before you advertise" in html


@pytest.mark.parametrize("mode", ["benchmark", "partial", "launch"])
def test_tracked_workbook_has_the_three_report_tabs(tmp_path, mode):
    run = prepare(tmp_path / mode, mode)
    book = load_workbook(run / "activity_calendar.xlsx", data_only=True)
    assert book.sheetnames == ["Summary", "Past Activity Calendar", "90-Day Plan"]
    summary = " ".join(str(c.value or "") for row in book["Summary"].iter_rows() for c in row)
    calendar = " ".join(str(c.value or "") for row in book["Past Activity Calendar"].iter_rows() for c in row)
    plan = " ".join(str(c.value or "") for row in book["90-Day Plan"].iter_rows() for c in row)
    assert "Brand snapshot" in summary and "Category benchmark" in summary
    assert "Focus — weekly activity" in calendar and "Monthly view" in calendar and "Creative focus" in calendar
    assert "13-week sprint" in plan and "Creative component library" in plan and "Measurement scorecard" in plan
    assert "Trigger watch" in plan
    assert all(c.data_type != "f" for sh in book for row in sh for c in row)
    assert any(str(row[0].value or "").strip() == "W13" for row in book["90-Day Plan"].iter_rows())


def test_workbook_never_writes_untrusted_copy_as_a_formula(tmp_path):
    assert safe_text("=HYPERLINK(\"https://bad.test\", \"click\")").startswith("'")
    run = prepare(tmp_path / "formula", "benchmark")
    roster = json.loads((run / "roster.json").read_text())
    roster["activities"][0]["activity"] = "=HYPERLINK(\"https://bad.test\", \"click\")"
    (run / "roster.json").write_text(json.dumps(roster), encoding="utf-8")
    build_workbook(run, overwrite=True)
    book = load_workbook(run / "activity_calendar.xlsx")
    assert all(c.data_type != "f" for sh in book for row in sh for c in row)


def test_tracked_review_catches_the_legacy_workbook_shape(tmp_path):
    run = prepare(tmp_path / "wrong-workbook", "benchmark")
    assert render_tracked(run) == []
    book = load_workbook(run / "activity_calendar.xlsx")
    book["Summary"].title = "Guide"
    book.save(run / "activity_calendar.xlsx")
    assert any("sheets are" in issue for issue in review_tracked(run))


def test_pipeline_track_applies_saved_evidence(tmp_path):
    from pipeline import track

    run = tmp_path / "track"
    make_run(run, "benchmark", 1)
    brief = json.loads((run / "brief.json").read_text())
    brief.pop("mode", None)
    brief.pop("mode_reason", None)
    (run / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
    track(run)
    saved = json.loads((run / "brief.json").read_text())
    assert saved["mode"] == "benchmark"
    assert saved["mode_reason"]


def test_pipeline_track_refuses_to_guess_without_evidence(tmp_path):
    from pipeline import track

    run = tmp_path / "track-missing"
    run.mkdir()
    (run / "brief.json").write_text(json.dumps({"brand": "X", "product": "Y"}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="sourced brand evidence"):
        track(run)


def test_pipeline_render_tracked_builds_html_and_workbook(tmp_path):
    from pipeline import render, verify

    run = prepare(tmp_path / "pipeline", "benchmark")
    render(run)
    assert (run / "report_summary.html").is_file()
    assert (run / "report_detailed.html").is_file()
    assert load_workbook(run / "activity_calendar.xlsx").sheetnames == [
        "Summary", "Past Activity Calendar", "90-Day Plan"]
    assert verify(run) == 0
