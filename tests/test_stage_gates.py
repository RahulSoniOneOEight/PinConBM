import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import pipeline  # noqa: E402
import run_state  # noqa: E402
import stage_gates  # noqa: E402
from gates import contextual_risk  # noqa: E402
from validate import PARAMS, applies, judged  # noqa: E402

PILOT = ROOT / "runs" / "blue-tokai-2026-11-29"


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def make_run(folder):
    run = Path(folder) / "case"
    run.mkdir()
    write_json(run / "brief.json", {
        "brand": "Brand", "product": "Coffee", "product_type": "coffee",
        "product_scope": "range", "market": "India", "platforms": ["Instagram"],
        "time_window_days": 30, "creatives_per_competitor": 1, "brand_creatives": 1,
        "pipeline_version": 2, "destination_type": "collection_page",
        "landing_url": "https://brand.example/collection", "success_metric": "Add-to-cart rate",
        "strategy_status": "not_provided",
    })
    write_json(run / "competitors.json", {
        "approved_by_user": True,
        "brand": {"name": "Brand", "source_plan": [
            {"platform": "Instagram", "url": "https://instagram.com/brand",
             "access": "public", "status": "collected"}]},
        "competitors": [{"name": "Rival", "why": "Same type", "sources": ["https://rival.example"],
                         "source_plan": [{"platform": "Instagram", "url": "https://instagram.com/rival",
                                          "access": "public", "status": "collected"}]}],
    })
    creatives = []
    for cid, name in (("C1-1", "Rival"), ("C0-1", "Brand")):
        creatives.append({
            "id": cid, "competitor": name, "link": f"https://instagram.com/p/{cid}",
            "platform": "Meta", "placement": "Feed", "format": "Image",
            "product_shown": "Coffee", "product_match": "Exact product",
            "paid_or_organic": "Paid", "date_seen": "2026-12-01",
            "media": [f"media/{cid}/ad.png"], "selection_reason": "test", "copy": "",
        })
        (run / "media" / cid).mkdir(parents=True)
        Image.new("RGB", (20, 20), (200, 100, 50)).save(run / "media" / cid / "ad.png")
        write_json(run / "media" / cid / "measures.json", {
            "summary": {"frames": 1, "frames_with_text": 0, "frames_with_faces": 0,
                        "max_text_area_pct": 0, "safe_zone_hits": 0, "cuts_s": [],
                        "face_detector": "yunet", "readers": ["latin"]},
            "frames": [{"file": "ad.png", "time_s": None, "size": [20, 20], "text": [],
                        "text_area_pct": 0, "safe_zone": None, "faces": [], "colours": [],
                        "pack": {"found": True, "partial": False, "size_pct": 50}}],
        })
    write_json(run / "creatives.json", {"creatives": creatives})
    (run / "log.md").write_text("test run\n", encoding="utf-8")
    return run


def add_analyses(run):
    for cid in ("C1-1", "C0-1"):
        findings = {pid: {"finding": "Not visible", "visible": False, "option": None,
                          "where": [], "evidence": []}
                    for pid, p in PARAMS.items() if applies(p, "Image")}
        (run / "analysis").mkdir(exist_ok=True)
        write_json(run / "analysis" / f"{cid}.json",
                   {"creative_id": cid, "version": 2, "format": "Image", "findings": findings})
        (run / "checks").mkdir(exist_ok=True)
        answers = {pid: {"option": None, "visible": False, "evidence": []}
                   for pid in judged("Image")}
        write_json(run / "checks" / f"{cid}.json",
                   {"creative_id": cid, "answers": answers, "disagreements": []})
    write_json(run / "canary.json", {"version": 1, "creatives": ["C1-1", "C0-1"],
                                     "checked_at": "2026-12-08"})


class StageGateTests(unittest.TestCase):
    def test_run_state_detects_changed_media(self):
        with tempfile.TemporaryDirectory() as folder:
            run = make_run(folder)
            run_state.record(run, "collection")
            self.assertEqual(run_state.verify(run)[0], [])
            Image.new("RGB", (20, 20), (10, 20, 30)).save(run / "media" / "C1-1" / "ad.png")
            self.assertTrue(any("changed" in x for x in run_state.verify(run)[0]))

    def test_collection_gate_requires_measures_and_source_plan(self):
        with tempfile.TemporaryDirectory() as folder:
            run = make_run(folder)
            self.assertEqual(stage_gates.collection_gate(run)[0], [])
            (run / "media" / "C1-1" / "measures.json").unlink()
            self.assertTrue(any("measures.json" in x for x in stage_gates.collection_gate(run)[0]))
            comp = json.loads((run / "competitors.json").read_text(encoding="utf-8"))
            comp["competitors"][0].pop("source_plan")
            write_json(run / "competitors.json", comp)
            self.assertTrue(any("source_plan" in x for x in stage_gates.source_plan_issues(run)[0]))

    def test_pipeline_collection_records_valid_parts(self):
        with tempfile.TemporaryDirectory() as folder:
            run = make_run(folder)
            creatives = json.loads((run / "creatives.json").read_text(encoding="utf-8"))["creatives"]
            (run / "parts").mkdir()
            write_json(run / "parts" / "C1.json", {"creatives": [creatives[0]]})
            write_json(run / "parts" / "C0.json", {"creatives": [creatives[1]]})
            (run / "creatives.json").unlink()
            with contextlib.redirect_stdout(io.StringIO()):
                pipeline.collection(run)
            self.assertTrue((run / "creatives.json").is_file())
            manifest = json.loads((run / "run_state.json").read_text(encoding="utf-8"))
            self.assertIn("collection", manifest["stages"])

    def test_analysis_gate_requires_canary_and_cited_resolution(self):
        with tempfile.TemporaryDirectory() as folder:
            run = make_run(folder)
            add_analyses(run)
            (run / "canary.json").unlink()
            self.assertTrue(any("canary.json" in x for x in stage_gates.analysis_gate(run)[0]))
            write_json(run / "canary.json", {"version": 1, "creatives": ["C1-1", "C0-1"],
                                             "checked_at": "2026-12-08"})
            analysis = json.loads((run / "analysis" / "C1-1.json").read_text(encoding="utf-8"))
            analysis["findings"]["B03"] = {"finding": "Quality", "visible": True, "option": "Quality",
                                           "where": [], "evidence": ["image"]}
            write_json(run / "analysis" / "C1-1.json", analysis)
            check = json.loads((run / "checks" / "C1-1.json").read_text(encoding="utf-8"))
            check["answers"]["B03"] = {"option": "Price / savings", "visible": True, "evidence": ["image"]}
            check["disagreements"] = [{"parameter": "B03", "analyst_option": "Quality",
                                       "checker_option": "Price / savings",
                                       "resolution": "kept: a vague reason without evidence"}]
            write_json(run / "checks" / "C1-1.json", check)
            issues = stage_gates.analysis_gate(run)[0]
            self.assertTrue(any("kept resolution" in x for x in issues))
            self.assertTrue(any("second_review" in x for x in issues))

    def test_b18_asterisk_is_not_inferred_from_option(self):
        findings = {"B16": {"visible": True, "option": "None"},
                    "B05": {"visible": True, "option": "Benefit + Feature"}}
        self.assertFalse(contextual_risk("B18", "Claim with asterisk and T&C", findings))
        self.assertTrue(contextual_risk("B18", "Superlative claim", findings))

    def test_changed_variable_must_name_exactly_one_variable(self):
        self.assertIsNone(stage_gates.changed_variable_issue(["quality copy"]))
        self.assertIsNotNone(stage_gates.changed_variable_issue("quality copy and format"))
        self.assertIsNotNone(stage_gates.changed_variable_issue(["quality copy", "format"]))
        self.assertIsNotNone(stage_gates.changed_variable_issue([]))

    def test_v2_finding_stats_are_required_and_checked(self):
        stats = {"B03": {"market": {"of": 2, "options": {"Quality": ["C1-1", "C2-1"]}}}}
        missing = {"findings": {"items": [{"headline": "H", "key_line": "", "detail": "",
                                           "stat": {"value": "2", "of": "2", "label": "x"}}]}}
        self.assertTrue(any("stat needs" in x for x in
                            stage_gates.finding_count_issues(missing, stats, 3, strict_run=True)))
        wrong = {"findings": {"items": [{"headline": "H", "key_line": "", "detail": "",
                                         "stat": {"value": "1", "of": "2", "label": "x",
                                                  "parameter": "B03", "group": "market", "option": "Quality"}}]}}
        self.assertTrue(any("stats.json says 2 of 2" in x for x in
                            stage_gates.finding_count_issues(wrong, stats, 3, strict_run=True)))
        right = json.loads(json.dumps(wrong))
        right["findings"]["items"][0]["stat"]["value"] = "2"
        self.assertEqual(stage_gates.finding_count_issues(right, stats, 3, strict_run=True), [])

    def test_report_card_equality_and_finding_counts(self):
        syn = {"test_candidates": [{"class": "proven", "hypothesis": "H", "tension": "T",
                                    "control": "C", "variant": "V", "metric": "Add-to-cart",
                                    "guardrail": "Cost must not rise", "heart": "adoption",
                                    "priority": "high", "evidence": ["C1-1"]}]}
        content = {"decisions": {"tests": [dict(syn["test_candidates"][0], metric="Instagram views")]},
                   "findings": {"items": [{"headline": "H", "key_line": "7 of 15",
                                           "detail": "", "stat": {"value": "1", "of": "2",
                                                                  "label": "x"}}]}}
        self.assertTrue(any("metric" in x for x in stage_gates.report_test_issues(content, syn)))
        stats = {"B03": {"market": {"of": 2, "options": {"Quality": ["C1-1", "C2-1"]}}}}
        issues = stage_gates.finding_count_issues(content, stats, 3)
        self.assertTrue(any("7 of 15" in x for x in issues))

    def test_review_gate_requires_sections_and_hashes(self):
        with tempfile.TemporaryDirectory() as folder:
            run = make_run(folder)
            write_json(run / "review.json", {
                "passed": True, "checked_at": "2026-12-08", "auto_issues": [],
                "manual_checks": [{"check": "only one", "result": "pass"}],
            })
            issues = stage_gates.review_gate(run)[0]
            self.assertTrue(any("reviewed_sections" in x for x in issues))
            self.assertTrue(any("artifact_hashes" in x for x in issues))

    def test_brief_contract_for_v2(self):
        with tempfile.TemporaryDirectory() as folder:
            run = make_run(folder)
            self.assertEqual(stage_gates.brief_contract_issues(run)[0], [])
            brief = json.loads((run / "brief.json").read_text(encoding="utf-8"))
            brief.pop("destination_type")
            write_json(run / "brief.json", brief)
            self.assertTrue(any("destination_type" in x for x in stage_gates.brief_contract_issues(run)[0]))

    def test_pipeline_canary_and_verify_are_machine_readable(self):
        with tempfile.TemporaryDirectory() as folder:
            run = make_run(folder)
            add_analyses(run)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pipeline.canary(run), 0)
            self.assertTrue((run / "canary.json").is_file())
            with contextlib.redirect_stdout(io.StringIO()):
                code = pipeline.verify(run)
            self.assertEqual(code, 1)  # the synthetic run has no authored report/review yet
            self.assertTrue((run / "review_auto.json").is_file())
            report = json.loads((run / "review_auto.json").read_text(encoding="utf-8"))
            self.assertTrue(report["issues"])
            self.assertIn("artifact_hashes", report)

    @unittest.skipUnless(PILOT.is_dir(), "Blue Tokai pilot is not present")
    def test_report_gate_rejects_a_placeholder_report(self):
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder) / "pilot"
            shutil.copytree(PILOT, run)
            (run / "report.html").write_text(
                "<!doctype html><html><body><main>WRONG REPORT</main></body></html>", encoding="utf-8")
            issues = stage_gates.report_gate(run)[0]
            self.assertTrue(any("not the current render" in x for x in issues))


if __name__ == "__main__":
    unittest.main()
