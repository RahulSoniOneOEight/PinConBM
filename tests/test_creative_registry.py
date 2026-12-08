import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import creative_registry  # noqa: E402
from validate import PARAMS, applies  # noqa: E402


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def make_reviewed_run(folder, legacy=False):
    run = Path(folder) / "companyx-2026-12-08"
    run.mkdir()
    brief = {
        "brand": "CompanyX", "product": "Face serum", "product_type": "serum",
        "product_scope": "model", "market": "India", "platforms": ["Instagram"],
        "time_window_days": 90, "creatives_per_competitor": 1, "brand_creatives": 1,
        "pipeline_version": 1 if legacy else 2,
        "destination_type": "product_page", "landing_url": "https://companyx.example/serum",
        "success_metric": "Add-to-cart rate", "strategy_status": "not_provided",
    }
    write_json(run / "brief.json", brief)
    write_json(run / "competitors.json", {
        "approved_by_user": True,
        "brand": {"name": "CompanyX", "product_name": "Face serum"},
        "competitors": [{"name": "Rival", "why": "Same type", "product_name": "Rival serum",
                         "sources": ["https://rival.example"]}],
    })
    write_json(run / "creatives.json", {"creatives": [{
        "id": "C1-1", "competitor": "Rival", "product_shown": "Rival serum bottle",
        "link": "https://instagram.com/p/abc?utm_source=test", "platform": "Meta",
        "placement": "Feed", "format": "Image", "product_match": "Exact product",
        "paid_or_organic": "Paid", "date_seen": "2026-12-08", "media": [],
        "selection_reason": "test", "copy": "",
    }]})
    findings = {pid: {"finding": "Not visible", "visible": False, "option": None,
                      "where": [], "evidence": []}
                for pid, p in PARAMS.items() if applies(p, "Image")}
    findings["B02"] = {"finding": "A question opener", "visible": True, "option": "Question",
                       "where": [], "evidence": ["image"]}
    findings["B03"] = {"finding": "Quality promise", "visible": True, "option": "Quality",
                       "where": [], "evidence": ["image"]}
    (run / "analysis").mkdir()
    write_json(run / "analysis" / "C1-1.json", {
        "creative_id": "C1-1", "version": 2, "format": "Image", "findings": findings,
    })
    (run / "checks").mkdir()
    write_json(run / "checks" / "C1-1.json", {
        "creative_id": "C1-1",
        "answers": {"B02": {"option": "Question", "visible": True, "evidence": ["image"]},
                    "B03": {"option": "Quality", "visible": True, "evidence": ["image"]}},
        "disagreements": [],
    })
    write_json(run / "decisions.json", {
        "parameter_decisions": [
            {"parameter": "B02", "option": "Question", "evidence_class": "insufficient",
             "confidence": "low", "market": {"n": 0, "of": 1}},
            {"parameter": "B03", "option": "Quality", "evidence_class": "insufficient",
             "confidence": "low", "market": {"n": 0, "of": 1}},
        ],
    })
    write_json(run / "review.json", {
        "passed": True, "checked_at": "2026-12-08", "auto_issues": [],
        "manual_checks": [{"check": "test review", "result": "pass"}],
    })
    return run


class CreativeRegistryTests(unittest.TestCase):
    def run_cli(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = creative_registry.main([str(a) for a in args])
        return code, output.getvalue()

    def test_import_search_show_check_and_idempotence(self):
        with tempfile.TemporaryDirectory() as folder:
            run = make_reviewed_run(folder)
            db = Path(folder) / "registry.sqlite"
            code, output = self.run_cli("--registry", db, "add-run", run,
                                        "--category", " Skincare ", "--tag", " Serum ",
                                        "--source-status", "live")
            self.assertEqual(code, 0, output)
            self.assertIn("1 new creatives", output)
            code, output = self.run_cli("--registry", db, "add-run", run,
                                        "--category", "skincare")
            self.assertEqual(code, 0, output)
            self.assertIn("already imported", output)
            code, output = self.run_cli("--registry", db, "search",
                                        "--category", "Skincare", "--tag", "serum",
                                        "--format", "Image", "--parameter", "B02",
                                        "--option", "Question", "--json")
            self.assertEqual(code, 0, output)
            rows = json.loads(output)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["brand"], "Rival")
            self.assertEqual(rows[0]["product"], "Rival serum")
            code, output = self.run_cli("--registry", db, "show", rows[0]["record_id"])
            self.assertEqual(code, 0, output)
            record = json.loads(output)
            self.assertEqual(record["analysis"]["analysis_version"], 2)
            self.assertEqual(record["creative"]["product_shown"], "Rival serum bottle")
            code, output = self.run_cli("--registry", db, "check")
            self.assertEqual(code, 0, output)
            self.assertIn("0 issues", output)
            export = Path(folder) / "export.jsonl"
            code, output = self.run_cli("--registry", db, "export", export)
            self.assertEqual(code, 0, output)
            text = export.read_text(encoding="utf-8")
            self.assertIn('"table": "creatives"', text)
            self.assertNotIn("base64", text)
            self.assertNotIn("data:image", text)

    def test_import_requires_a_passed_review_with_no_open_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            run = make_reviewed_run(folder)
            review = json.loads((run / "review.json").read_text(encoding="utf-8"))
            review["passed"] = False
            write_json(run / "review.json", review)
            with self.assertRaises(creative_registry.RegistryError):
                creative_registry.add_run(run, Path(folder) / "registry.sqlite", "skincare", [])
            review["passed"] = True
            review["manual_checks"][0]["result"] = "open"
            write_json(run / "review.json", review)
            with self.assertRaises(creative_registry.RegistryError):
                creative_registry.add_run(run, Path(folder) / "registry.sqlite", "skincare", [])

    def test_option_validation_and_legacy_filter(self):
        with tempfile.TemporaryDirectory() as folder:
            run = make_reviewed_run(folder, legacy=True)
            db = Path(folder) / "registry.sqlite"
            self.assertEqual(self.run_cli("--registry", db, "add-run", run,
                                          "--category", "skincare", "--legacy")[0], 0)
            code, output = self.run_cli("--registry", db, "search", "--category", "skincare", "--json")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(output), [])
            code, output = self.run_cli("--registry", db, "search", "--category", "skincare",
                                        "--include-legacy", "--json")
            self.assertEqual(json.loads(output)[0]["pipeline_version"], 1)
            with self.assertRaises(creative_registry.RegistryError):
                creative_registry.canonical_option("B02", "Not an option")

    def test_mark_verified_and_retire_are_audited(self):
        with tempfile.TemporaryDirectory() as folder:
            run = make_reviewed_run(folder)
            db = Path(folder) / "registry.sqlite"
            self.run_cli("--registry", db, "add-run", run, "--category", "skincare")
            code, output = self.run_cli("--registry", db, "search", "--category", "skincare", "--json")
            record = json.loads(output)[0]["record_id"]
            code, output = self.run_cli("--registry", db, "search", "--category", "skincare",
                                        "--fresh-days", "30", "--json")
            self.assertEqual(json.loads(output), [])
            self.assertEqual(self.run_cli("--registry", db, "mark-verified", record,
                                          "--status", "live", "--method", "manual")[0], 0)
            code, output = self.run_cli("--registry", db, "search", "--category", "skincare",
                                        "--fresh-days", "30", "--json")
            self.assertEqual(len(json.loads(output)), 1)
            self.assertEqual(self.run_cli("--registry", db, "retire", record,
                                          "--reason", "test retirement")[0], 0)
            conn = sqlite3.connect(db)
            try:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM events").fetchone()[0], 2)
            finally:
                conn.close()
            code, output = self.run_cli("--registry", db, "search", "--category", "skincare", "--json")
            self.assertEqual(json.loads(output), [])


if __name__ == "__main__":
    unittest.main()
