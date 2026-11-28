import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from options import MULTI, combination_errors, parse_options
from validate import PARAMS, analysis_errors, schema_errors


def opts(pid):
    return PARAMS[pid]["options"]


def finding(option=None, visible=True, evidence=True):
    return {
        "finding": "test finding",
        "visible": visible,
        "option": option,
        "where": [{"layer": "L5 On-creative text", "assets": ["Headline"], "shot": "SH1 Hook"}],
        "evidence": ["frame 0 s"] if evidence else [],
    }


def analysis(pid, **kw):
    return {"creative_id": "C1-1", "version": 2, "format": "Video",
            "findings": {pid: finding(**kw)}}


def non_missing(errors):
    return [e for e in errors if not e.startswith("missing parameters")]


class OptionParsingTests(unittest.TestCase):
    def test_examples_parse_to_exact_options(self):
        cases = [
            ("B05", "Feature; Benefit", {"Feature", "Benefit"}),
            ("B05", "Feature + Benefit", {"Feature", "Benefit"}),
            ("B21", "Logo; Brand colours; Pack / product",
             {"Logo", "Brand colours", "Pack / product"}),
            ("S07", "Pastel / muted / 3-4 colours", {"Pastel / muted", "3–4 colours"}),
            ("S07", "Bright / saturated + 3–4 colours", {"Bright / saturated", "3–4 colours"}),
            ("B24", "Casual / Within limit", {"Casual", "Within limit"}),
            ("S10", "2 fonts / Clear hierarchy / Legible on mobile",
             {"2 fonts", "Clear hierarchy", "Legible on mobile"}),
            ("B23", "Specific verb (Shop now, Book demo) + Platform button only",
             {"Specific verb (Shop now, Book demo)", "Platform button only"}),
            ("B07", "Hero + In use / demo", {"Hero", "In use / demo"}),
        ]
        for pid, text, expected in cases:
            self.assertEqual(set(parse_options(text, opts(pid))), expected, (pid, text))

    def test_b14_is_multi(self):
        self.assertIn("B14", MULTI)
        self.assertTrue(combination_errors("B14", ["No offer", "Free shipping"]))

    def test_contradictions_are_rejected(self):
        self.assertTrue(combination_errors("S17", ["No people", "Positive"]))
        self.assertTrue(combination_errors("S18", ["Absent", "Top-left"]))
        self.assertTrue(combination_errors("S10", ["1 font", "3+ fonts"]))
        self.assertTrue(combination_errors("B24", ["Casual", "Formal"]))


class ValidationTests(unittest.TestCase):
    def test_semicolon_option_is_valid(self):
        self.assertEqual(non_missing(analysis_errors(analysis("B05", option="Feature; Benefit"))), [])

    def test_visible_option_parameter_needs_option(self):
        self.assertTrue(any("needs an option" in e
                            for e in analysis_errors(analysis("B02", option=None))))

    def test_visible_finding_without_evidence_fails(self):
        self.assertTrue(any("without evidence" in e
                            for e in analysis_errors(analysis("B05", option="Feature", evidence=False))))

    def test_not_visible_cannot_have_option(self):
        self.assertTrue(any("must be null" in e
                            for e in analysis_errors(analysis("B02", option="Problem call-out", visible=False))))

    def test_contradictory_analysis_options_fail(self):
        self.assertTrue(any("cannot be combined" in e or "choose one" in e
                            for e in analysis_errors(analysis("S17", option="No people + Positive"))))


class BriefSchemaTests(unittest.TestCase):
    def test_product_type_and_scope_are_required(self):
        brief = {"brand": "X", "product": "Y", "market": "India",
                 "platforms": ["Instagram"], "time_window_days": 90,
                 "creatives_per_competitor": 5}
        errors = schema_errors(brief, "brief")
        self.assertTrue(any("product_type" in e for e in errors), errors)
        self.assertTrue(any("product_scope" in e for e in errors), errors)


def load_compare():
    spec = importlib.util.spec_from_file_location("compare_under_test", ROOT / "evaluation/compare.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AccuracyHarnessTests(unittest.TestCase):
    def test_abstention_is_scored_as_a_miss(self):
        compare = load_compare()
        ref = {"B02": {"finding": "Problem call-out"}}
        rows = compare.rows_for({"B02": {"visible": False}}, ref, "Video")
        row = next(r for r in rows if r["pid"] == "B02")
        self.assertTrue(row["abstained"])
        self.assertFalse(row["exact"])

    def test_correct_visible_answer_is_an_exact_match(self):
        compare = load_compare()
        ref = {"B02": {"finding": "Problem call-out"}}
        agent = {"B02": {"visible": True, "option": "Problem call-out", "where": []}}
        rows = compare.rows_for(agent, ref, "Video")
        row = next(r for r in rows if r["pid"] == "B02")
        self.assertFalse(row["abstained"])
        self.assertTrue(row["exact"])

    def test_kappa_ignores_multi_select(self):
        compare = load_compare()
        self.assertIsNone(compare.kappa([{"pid": "B05", "exact": True, "multi": True}]))
        self.assertIsNotNone(compare.kappa([{"pid": "B02", "exact": True, "multi": False}]))


class ReportStatsTests(unittest.TestCase):
    def test_count_mismatch_and_missing_group_are_reported(self):
        import review
        content = {
            "brand_vs_market": {"gaps": [
                {"parameter": "B10", "stats": [
                    {"group": "market", "option": "Awareness", "n": 1, "of": 5}]}
            ], "strengths": []},
            "business_table": {"rows": [
                {"parameter": "B10", "stats": [
                    {"group": "market", "option": "Awareness", "n": 1, "of": 5}]}
            ]},
            "style_table": {"rows": []},
            "findings": {"items": [{"headline": "x", "stat": {"value": "2", "of": "5"}}]},
        }
        stats = {"B10": {"market": {"of": 5, "options": {"Awareness": ["C1-1", "C1-2"]}}}}
        issues = review.report_stats_issues(content, stats, 5)
        self.assertTrue(any("n=1" in i for i in issues), issues)
        self.assertTrue(any("no brand stats" in i for i in issues), issues)


if __name__ == "__main__":
    unittest.main()
