import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from PIL import Image
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from preflight import check_models, check_products
from resolver_packet import packet
from check_sampling import ALWAYS, compare as sample_compare, selected
from validate import PARAMS, applies, check_file, checks_errors, judged, review_errors, schema_errors, stale_errors
import pipeline


class PreflightTests(unittest.TestCase):
    def test_unknown_variant_is_blocked_and_missing_pricing_is_disclosed(self):
        models = [{"id": "deepseek-flash", "providerID": "deepseek", "enabled": True,
                   "status": "active", "variants": [{"id": "low"}, {"id": "high"}],
                   "cost": [{"input": .15, "output": .6}]},
                  {"id": "gpt-6.1-terra", "providerID": "openai", "enabled": True,
                   "status": "active", "variants": [{"id": "high"}], "cost": []}]
        errors, notices = check_models({"collector": "deepseek/deepseek-flash#medium",
                                        "checker": "openai/gpt-6.1-terra#high"}, models)
        self.assertTrue(any("#medium" in x and "low" in x for x in errors))
        self.assertTrue(any("no price metadata" in x for x in notices))

    def test_vision_and_independent_provider_are_required(self):
        catalog = [
            {"id": "flash", "providerID": "deepseek", "enabled": True, "status": "active",
             "capabilities": {"input": ["text", "image"]}, "variants": [{"id": "high"}], "cost": [1]},
            {"id": "text-only", "providerID": "deepseek", "enabled": True, "status": "active",
             "capabilities": {"input": ["text"]}, "variants": [{"id": "high"}], "cost": [1]},
        ]
        errors, _ = check_models({"analyst": "deepseek/flash#high",
                                  "checker": "deepseek/text-only#high"}, catalog)
        self.assertTrue(any("different model provider" in e for e in errors))
        self.assertTrue(any("cannot read images" in e for e in errors))

    def test_pack_references_and_explicit_exceptions(self):
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder)
            (run / "media" / "products").mkdir(parents=True)
            Image.new("RGB", (5, 5)).save(run / "media" / "products" / "C0.png")
            competitors = {"brand": {"product_image": "media/products/C0.png"},
                           "competitors": [{"product_image": None}]}
            errors, _ = check_products(run, competitors)
            self.assertTrue(any("C1" in x for x in errors))
            competitors["competitors"][0]["product_image_reason"] = "No physical pack exists"
            errors, warnings = check_products(run, competitors)
            self.assertFalse(errors)
            self.assertTrue(any("pack detection unavailable" in x for x in warnings))
            competitors["competitors"][0]["product_image"] = "../outside.png"
            errors, _ = check_products(run, competitors)
            self.assertTrue(any("outside run" in x for x in errors))

    def test_exception_field_is_accepted_by_schema(self):
        comp = {"approved_by_user": True,
                "brand": {"name": "Brand", "product_image": None,
                          "product_image_reason": "No package available"},
                "competitors": [{"name": "Other", "why": "Comparable",
                                 "sources": ["https://example.com"]}]}
        self.assertFalse(schema_errors(comp, "competitors"))


class ResolverTests(unittest.TestCase):
    def test_packet_contains_unresolved_only_and_exact_guide(self):
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder)
            (run / "analysis").mkdir()
            (run / "checks").mkdir()
            (run / "analysis" / "C1-1.json").write_text(json.dumps({
                "findings": {"B03": {"finding": "Quality promise", "evidence": ["frame 0 s"]},
                             "B04": {"finding": "Clear", "evidence": ["frame 1 s"]}}}), encoding="utf-8")
            (run / "checks" / "C1-1.json").write_text(json.dumps({
                "answers": {"B03": {"evidence": ["frame 2 s"]},
                            "B04": {"evidence": ["frame 1 s"]}},
                "disagreements": [{"parameter": "B03", "analyst_option": "Quality",
                                   "checker_option": "Price / savings", "resolution": None},
                                  {"parameter": "B04", "analyst_option": "Clear and early",
                                   "checker_option": "Clear but buried", "resolution": "kept: frame"}]}),
                encoding="utf-8")
            result = packet(run, "C1-1")
            self.assertEqual(len(result["unresolved"]), 1)
            self.assertEqual(result["unresolved"][0]["parameter"], "B03")
            self.assertIn("B03 Value proposition", result["unresolved"][0]["rule"])
            self.assertNotIn("B04", json.dumps(result))


class SamplingTests(unittest.TestCase):
    def test_stable_selection_is_only_a_retrospective_experiment(self):
        ids = selected("C1-1", "Image", 42, .2)
        self.assertEqual(ids, selected("C1-1", "Image", 42, .2))
        self.assertTrue(ALWAYS & set(judged("Image")) <= ids)
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder)
            (run / "checks").mkdir()
            (run / "creatives.json").write_text(json.dumps(
                {"creatives": [{"id": "C1-1", "format": "Image"}]}), encoding="utf-8")
            path = run / "checks" / "C1-1.json"
            path.write_text(json.dumps({"answers": {pid: {} for pid in judged("Image")},
                                        "disagreements": [{"parameter": "B03"}]}), encoding="utf-8")
            before = path.read_bytes()
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(sample_compare(run), 0)
            self.assertIn("EXPERIMENT ONLY", output.getvalue())
            self.assertEqual(before, path.read_bytes())


class PipelineTests(unittest.TestCase):
    PILOT = ROOT / "runs" / "blue-tokai-2026-11-29"

    def copy_pilot(self, folder):
        run = Path(folder) / "pilot"
        shutil.copytree(self.PILOT, run)
        return run

    def test_status_is_not_complete_for_missing_run(self):
        with tempfile.TemporaryDirectory() as folder:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pipeline.status(Path(folder)), 2)

    def test_valid_resolved_analysis_is_not_remerged(self):
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder)
            (run / "analysis").mkdir()
            (run / "checks").mkdir()
            (run / "creatives.json").write_text(json.dumps(
                {"creatives": [{"id": "C1-1", "format": "Image"}]}), encoding="utf-8")
            findings = {pid: {"finding": "Not visible in test", "visible": False,
                              "option": None, "where": [], "evidence": []}
                        for pid, p in PARAMS.items() if applies(p, "Image")}
            analysis = run / "analysis" / "C1-1.json"
            analysis.write_text(json.dumps({"creative_id": "C1-1", "version": 2,
                                            "format": "Image", "findings": findings}), encoding="utf-8")
            (run / "checks" / "C1-1.json").write_text(json.dumps({
                "creative_id": "C1-1", "answers": {pid: {"option": None, "visible": False,
                                                      "evidence": []} for pid in judged("Image")},
                "disagreements": []}), encoding="utf-8")
            before = analysis.read_bytes()
            with patch.object(pipeline, "tool", side_effect=AssertionError("must not merge")), \
                 patch.object(pipeline, "compare", side_effect=AssertionError("must not compare")):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertFalse(pipeline.analysis(run))
            self.assertEqual(before, analysis.read_bytes())

    @unittest.skipUnless((ROOT / "runs" / "blue-tokai-2026-11-29").is_dir(),
                         "Blue Tokai pilot is not present")
    def test_changed_checker_answer_cannot_silently_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            run = self.copy_pilot(folder)
            cid = "C1-1"
            path = run / "checks" / f"{cid}.json"
            check = json.loads(path.read_text(encoding="utf-8"))
            check["answers"]["B03"]["option"] = "Price / savings"
            check["answers"]["B03"]["visible"] = True
            check["disagreements"] = []
            path.write_text(json.dumps(check), encoding="utf-8")
            analysis = json.loads((run / "analysis" / f"{cid}.json").read_text(encoding="utf-8"))
            errors = checks_errors(run, cid, analysis["format"], analysis)
            self.assertTrue(any("unrecorded checker disagreement" in e for e in errors))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(pipeline.analysis(run))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(2, pipeline.status(run))

    @unittest.skipUnless((ROOT / "runs" / "blue-tokai-2026-11-29").is_dir(),
                         "Blue Tokai pilot is not present")
    def test_comparison_detects_answer_changes_after_compare(self):
        from check_compare import answers_digest
        with tempfile.TemporaryDirectory() as folder:
            run = self.copy_pilot(folder)
            cid = "C1-1"
            path = run / "checks" / f"{cid}.json"
            check = json.loads(path.read_text(encoding="utf-8"))
            check["compared_answers_sha256"] = answers_digest(check["answers"])
            path.write_text(json.dumps(check), encoding="utf-8")
            analysis = json.loads((run / "analysis" / f"{cid}.json").read_text(encoding="utf-8"))
            self.assertFalse(checks_errors(run, cid, analysis["format"], analysis))
            check["answers"]["B03"]["evidence"].append("new evidence")
            path.write_text(json.dumps(check), encoding="utf-8")
            self.assertTrue(any("changed since comparison" in e
                                for e in checks_errors(run, cid, analysis["format"], analysis)))

    @unittest.skipUnless((ROOT / "runs" / "blue-tokai-2026-11-29").is_dir(),
                         "Blue Tokai pilot is not present")
    def test_open_manual_review_cannot_be_marked_passed(self):
        with tempfile.TemporaryDirectory() as folder:
            run = self.copy_pilot(folder)
            path = run / "review.json"
            review = json.loads(path.read_text(encoding="utf-8"))
            review["manual_checks"][0]["result"] = "open"
            path.write_text(json.dumps(review), encoding="utf-8")
            self.assertTrue(review_errors(review))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(check_file(run, "review.json"), 1)

    @unittest.skipUnless((ROOT / "runs" / "blue-tokai-2026-11-29").is_dir(),
                         "Blue Tokai pilot is not present")
    def test_stale_upstream_is_rejected_without_changing_saved_run(self):
        with tempfile.TemporaryDirectory() as folder:
            run = self.copy_pilot(folder)
            target = run / "stats.json"
            source = run / "analysis" / "C0-1.json"
            os.utime(source, (time.time() + 120, time.time() + 120))
            self.assertTrue(stale_errors(run, "stats.json", ["analysis/C0-1.json"]))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pipeline.status(run), 2)
                with patch.object(pipeline, "tool", side_effect=AssertionError("must not render stale data")):
                    with self.assertRaises(RuntimeError):
                        pipeline.render(run)
            self.assertTrue(target.is_file())

    @unittest.skipUnless((ROOT / "runs" / "blue-tokai-2026-11-29").is_dir(),
                         "Blue Tokai pilot is not present")
    def test_render_restores_missing_notes_when_inputs_are_current(self):
        with tempfile.TemporaryDirectory() as folder:
            run = self.copy_pilot(folder)
            now = time.time()
            for i, name in enumerate(("stats.json", "decisions.json", "synthesis.json",
                                       "recommendations.json", "report_content.json",
                                       "report.md", "creative_notes.md", "report.html",
                                       "report_detailed.html", "review.json"), 1):
                os.utime(run / name, (now + i, now + i))
            notes = run / "creative_notes.md"
            notes.unlink()
            with contextlib.redirect_stdout(io.StringIO()):
                pipeline.render(run)
            self.assertTrue(notes.is_file())


if __name__ == "__main__":
    unittest.main()
