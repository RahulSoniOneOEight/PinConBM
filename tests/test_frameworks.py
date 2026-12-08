import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from review import (coverage_issues, decision_gate_issues, editorial_warnings,
                    report_decision_issues, report_idea_issues, screen_issues,
                    test_card_issues as card_issues)  # noqa: E402
from validate import schema_errors  # noqa: E402
import decision_view as dv  # noqa: E402

BRIEF = {"brand": "Acme", "product": "Serum", "product_type": "serum", "product_scope": "model",
         "market": "India", "platforms": ["Instagram"], "time_window_days": 90,
         "creatives_per_competitor": 5}

CARD = {"class": "adjacent", "hypothesis": "A named occasion lifts recall", "tension": "Buyers forget the brand between festivals",
        "heart": "adoption", "control": "Current evergreen ad", "variant": "Same ad with a festival cue in the first second",
        "metric": "Add-to-cart rate", "guardrail": "Cost per add-to-cart does not rise", "priority": "high",
        "evidence": ["C1-1"]}

SYN = {"competitor_notes": [],
       "market_patterns": [],
       "headline_findings": ["Finding one", "Finding two", "Finding three"],
       "brand_baseline": {"note": "Brand note", "vs_market": [
           {"parameter": "B02", "brand": "Questions", "market": "Claims", "gap": "Behind",
            "evidence": ["C1-1"], "stats": [{"option": "Question", "n": 1, "of": 2, "group": "brand"}]}]},
       "decision_summary": {"double_down": [], "fix": [], "test": [], "stop": []},
       "test_candidates": [dict(CARD)]}

DEC = {"parameter_decisions": [
    {"parameter": "B12", "option": "Festival / holiday", "evidence_class": "white_space", "brand_gap": 0.4,
     "confidence": "low", "market": {"n": 1, "of": 5, "share": 0.2, "coverage": 3},
     "brand": {"n": 0, "of": 2, "share": 0.0}},
    {"parameter": "B21", "option": "Logo", "evidence_class": "table_stakes", "brand_gap": 0.3,
     "confidence": "medium", "market": {"n": 4, "of": 5, "share": 0.8, "coverage": 3},
     "brand": {"n": 2, "of": 2, "share": 1.0}},
]}


class BriefStrategyTests(unittest.TestCase):
    def test_strategy_fields_are_optional(self):
        self.assertEqual(schema_errors(BRIEF, "brief"), [])

    def test_structured_positioning_needs_all_five_parts(self):
        full = dict(BRIEF, positioning={"alternative": "Soap", "category": "Face care",
                                        "unique_attribute": "Cold-pressed oil", "value": "No tightness",
                                        "best_fit_customer": "Dry skin"},
                    jobs=["Clear acne"], entry_points=["Festival gifting"], negative_persona="Teens",
                    insight="Oily skin is read as unclean")
        self.assertEqual(schema_errors(full, "brief"), [])
        broken = dict(full, positioning={"alternative": "Soap"})
        self.assertTrue(any("positioning" in e for e in schema_errors(broken, "brief")))


class SynthesisContractTests(unittest.TestCase):
    def test_test_card_needs_class_tension_and_heart(self):
        self.assertEqual(schema_errors(SYN, "synthesis"), [])
        for key in ("class", "tension", "heart"):
            card = {k: v for k, v in CARD.items() if k != key}
            broken = dict(SYN, test_candidates=[card])
            self.assertTrue(any(key in e for e in schema_errors(broken, "synthesis")), key)


class GateTests(unittest.TestCase):
    def test_double_down_requires_the_brand_to_do_it(self):
        syn = dict(SYN, decision_summary={"double_down": ["B21 logo first"], "fix": [], "test": [], "stop": []})
        self.assertEqual(decision_gate_issues(syn, DEC), [])
        bad = dict(SYN, decision_summary={"double_down": ["B12 festival ads"], "fix": [], "test": [], "stop": []})
        self.assertTrue(any("double_down" in i for i in decision_gate_issues(bad, DEC)))

    def test_fix_requires_a_table_stake_the_brand_misses(self):
        good = dict(SYN, decision_summary={"double_down": [], "fix": ["B21 logo is behind"], "test": [], "stop": []})
        self.assertEqual(decision_gate_issues(good, DEC), [])
        bad = dict(SYN, decision_summary={"double_down": [], "fix": ["B12 festival is behind"], "test": [], "stop": []})
        self.assertTrue(any("fix" in i for i in decision_gate_issues(bad, DEC)))

    def test_decision_without_parameter_fails(self):
        syn = dict(SYN, decision_summary={"double_down": [], "fix": [], "test": ["Try something new"], "stop": []})
        self.assertTrue(any("no parameter" in i for i in decision_gate_issues(syn, DEC)))

    def test_stop_requires_a_risk_option_even_when_market_is_zero(self):
        neutral = {"parameter": "B18", "option": "No claims", "evidence_class": "insufficient",
                   "market": {"n": 0, "of": 2}, "brand": {"n": 1, "of": 1}, "confidence": "low"}
        risk = {**neutral, "option": "Superlative claim"}
        decisions = {"parameter_decisions": [neutral, risk]}
        syn = dict(SYN, decision_summary={"double_down": [], "fix": [], "test": [],
                                         "stop": ["Stop B18 Superlative claim"]})
        self.assertEqual(decision_gate_issues(syn, decisions), [])
        self.assertEqual(dv.evidence("Stop B18 Superlative claim", "stop", decisions)["market_n"], 0)
        syn["decision_summary"]["stop"] = ["Stop B18 No claims"]
        self.assertTrue(decision_gate_issues(syn, decisions))
        self.assertIsNone(dv.evidence("Stop B18 No claims", "stop", decisions))

    def test_other_gate_rules_are_shared_with_evidence(self):
        syn = dict(SYN, decision_summary={"double_down": [], "fix": [],
                                         "test": ["Test B12 Festival / holiday"], "stop": []})
        self.assertEqual(decision_gate_issues(syn, DEC), [])
        self.assertEqual(dv.evidence("Test B12 Festival / holiday", "test", DEC)["option"],
                         "Festival / holiday")


class TestCardTests(unittest.TestCase):
    def test_public_signal_metric_is_rejected(self):
        brief = dict(BRIEF, success_metric="Add-to-cart rate")
        syn = dict(SYN, test_candidates=[dict(CARD, metric="Instagram views")])
        self.assertTrue(any("public signal" in i for i in card_issues(syn, brief)))

    def test_three_proven_cards_are_rejected(self):
        brief = dict(BRIEF, success_metric="Add-to-cart rate")
        cards = [dict(CARD, **{"class": "proven"}) for _ in range(3)]
        syn = dict(SYN, test_candidates=cards)
        self.assertTrue(any("all proven" in i for i in card_issues(syn, brief)))

    def test_job_must_be_named_when_brief_has_jobs(self):
        brief = dict(BRIEF, success_metric="Add-to-cart rate", jobs=["Clear acne"])
        self.assertTrue(any("no job" in i for i in card_issues(SYN, brief)))

    def test_proven_card_needs_more_than_insufficient_market_evidence(self):
        card = dict(CARD, **{"class": "proven"})
        syn = dict(SYN, test_candidates=[card])
        thin = {"parameter_decisions": [{"parameter": "B05", "evidence_class": "insufficient",
                                         "evidence": ["C1-1"]}]}
        self.assertTrue(any("proven" in i for i in card_issues(syn, BRIEF, thin)))
        thin["parameter_decisions"][0]["evidence_class"] = "table_stakes"
        self.assertFalse(any("proven" in i for i in card_issues(syn, BRIEF, thin)))


class CoverageTests(unittest.TestCase):
    def rec(self, idea, stage, fmt, role="hub"):
        return {"idea": idea, "role": role, "stage": stage, "format": fmt}

    def test_single_stage_and_format_fails(self):
        recs = [self.rec(f"Idea {i}", "Awareness", "Film / skit") for i in range(5)]
        issues = coverage_issues(recs)
        self.assertTrue(any("funnel stage" in i for i in issues))
        self.assertTrue(any("format" in i for i in issues))

    def test_duplicate_and_two_heroes_fail(self):
        recs = [self.rec("Same idea", "Awareness", "Film / skit", "hero"),
                self.rec("Same idea", "Action", "Carousel", "hero")] + \
               [self.rec(f"Other {i}", "Action", "Carousel") for i in range(3)]
        issues = coverage_issues(recs)
        self.assertTrue(any("duplicate" in i for i in issues))
        self.assertTrue(any("hero" in i for i in issues))

    def test_diverse_portfolio_passes(self):
        recs = [self.rec("A", "Awareness", "Film / skit", "hero"),
                self.rec("B", "Consideration", "Carousel"),
                self.rec("C", "Action", "UGC"),
                self.rec("D", "Action", "Carousel", "hygiene")]
        self.assertEqual(coverage_issues(recs), [])

    def test_recommendation_schema_requires_role_stage_format(self):
        rec = {"idea": "A", "role": "hub", "stage": "Action", "format": "Carousel", "audience": "A",
               "format_platform": "Instagram carousel", "hook": "H", "message_proof": "M",
               "offer_cta": "C", "style_layers": "S", "parameters": ["B10"], "based_on": ["C1-1"]}
        self.assertEqual(schema_errors({"recommendations": [rec, dict(rec), dict(rec)]}, "recommendations"), [])
        broken = {k: v for k, v in rec.items() if k != "stage"}
        self.assertTrue(any("stage" in e for e in
                            schema_errors({"recommendations": [broken, dict(broken), dict(broken)]}, "recommendations")))


class EditorialReviewTests(unittest.TestCase):
    def test_report_decisions_must_match_synthesis_including_order(self):
        source = {"decision_summary": {"double_down": ["B01 first", "B02 next"], "fix": [],
                                       "test": [], "stop": []}}
        same = {"decisions": {**source["decision_summary"],
                              "double_down": list(source["decision_summary"]["double_down"]), "tests": []}}
        self.assertEqual(report_decision_issues(same, source), [])
        same["decisions"]["double_down"].reverse()
        self.assertIn("report decisions.double_down differs from synthesis.json",
                      report_decision_issues(same, source))

    def test_idea_count_and_blank_title_fail_without_guessing_semantics(self):
        content = {"ideas": {"items": [{"title": " "}]}}
        issues = report_idea_issues(content, [{"idea": "A"}, {"idea": "B"}])
        self.assertTrue(any("1 cards for 2" in i for i in issues))
        self.assertTrue(any("blank title" in i for i in issues))

    def test_prose_count_and_status_are_warnings_not_issues(self):
        content = {"business_table": {"rows": [{"parameter": "B03", "market": "Quality 9 of 10",
                    "brand": "Quality 1 of 2", "gap": "Compare", "status": "lead",
                    "stats": [{"group": "market", "option": "Quality", "n": 8, "of": 10},
                              {"group": "brand", "option": "Quality", "n": 1, "of": 2}]}]},
                   "ideas": {"items": [{"title": "Completely different"}]}}
        warnings = editorial_warnings(content, {"test_candidates": [{
            "guardrail": "Cost must not fall"}]}, [{"idea": "Sell the coffee"}])
        self.assertTrue(any("prose count 9 of 10" in w for w in warnings))
        self.assertTrue(any("lead status" in w for w in warnings))
        self.assertTrue(any("cost guardrail" in w for w in warnings))
        self.assertTrue(any("title shares no key words" in w for w in warnings))
        content["business_table"]["rows"][0]["market"] = "Quality 8 of 10"
        content["business_table"]["rows"][0]["status"] = "gap"
        content["ideas"]["items"][0]["title"] = "Sell the coffee"
        self.assertEqual(editorial_warnings(content, {"test_candidates": [{
            "guardrail": "Cost must not rise"}]}, [{"idea": "Sell the coffee"}]), [])
        self.assertEqual(editorial_warnings(content, {"test_candidates": [{
            "guardrail": "Cost must not rise, and repeat purchase must not fall"}]},
                                           [{"idea": "Sell the coffee"}]), [])
        content["business_table"]["rows"][0]["status"] = "lead"
        content["business_table"]["rows"][0]["stats"][0]["of"] = 2
        self.assertFalse(any("status" in w for w in editorial_warnings(
            content, {"test_candidates": []}, [{"idea": "Sell the coffee"}])))

    def test_optional_screens_detect_overflow_and_missing_main(self):
        import tempfile
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome", headless=True)
                browser.close()
        except Exception:
            self.skipTest("Chrome or Playwright unavailable")
        with tempfile.TemporaryDirectory() as d:
            run = Path(d)
            (run / "report.html").write_text(
                '<main>OK</main><div style="width:1500px">wide</div>', encoding="utf-8")
            (run / "report_detailed.html").write_text("<div>No main</div>", encoding="utf-8")
            warnings = []
            issues = screen_issues(run, warnings)
            self.assertTrue(any("report.html at 390px: horizontal overflow" in i for i in issues))
            self.assertTrue(any("report_detailed.html at 1280px: main content missing" in i for i in issues))
            self.assertEqual(warnings, [])

    def test_optional_screens_detect_broken_images(self):
        import tempfile
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser = p.chromium.launch(channel="chrome", headless=True)
                browser.close()
        except Exception:
            self.skipTest("Chrome or Playwright unavailable")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "report.html").write_text(
                '<main><img src="missing.png" alt="missing"></main>', encoding="utf-8")
            issues = screen_issues(Path(d), [])
            self.assertTrue(any("broken images" in i for i in issues))

    def test_screens_unavailable_warn_without_failing(self):
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d, patch.dict(sys.modules, {"playwright.sync_api": None}):
            warnings = []
            self.assertEqual(screen_issues(Path(d), warnings), [])
            self.assertTrue(any("unavailable" in w for w in warnings))


class PerFileValidationTests(unittest.TestCase):
    def test_named_schemas_are_not_parsed_as_creative_ids(self):
        import tempfile
        from validate import check_file
        with tempfile.TemporaryDirectory() as d:
            Path(d, "brief.json").write_text(json.dumps(BRIEF), encoding="utf-8")
            self.assertEqual(check_file(Path(d), "brief.json"), 0)


class ReportViewTests(unittest.TestCase):
    def test_evidence_follows_the_gate(self):
        e = dv.evidence("B21 logo first", "double_down", DEC)
        self.assertEqual(e["parameter"], "B21")
        self.assertEqual(e["class_label"], "Table stake")
        self.assertIsNone(dv.evidence("B12 festival", "double_down", DEC))

    def test_named_option_wins_over_higher_market_count(self):
        high = {"parameter": "B18", "option": "No claims", "evidence_class": "table_stakes",
                "brand_gap": 0, "market": {"n": 8, "of": 10}, "brand": {"n": 1, "of": 2},
                "confidence": "medium"}
        low = {**high, "option": "Superlative claim", "market": {"n": 1, "of": 10}}
        rows = {"parameter_decisions": [high, low]}
        self.assertEqual(dv.evidence("B18 Superlative claim", "double_down", rows)["option"],
                         "Superlative claim")
        self.assertEqual(dv.evidence("B18", "double_down", rows)["option"], "No claims")

    @unittest.skipUnless((ROOT / "runs" / "blue-tokai-2026-11-29").is_dir(),
                         "Blue Tokai pilot is not present")
    def test_empty_board_reason_and_test_card_pointer_render(self):
        from report_kit import kit
        from render_html import Report
        rep = Report(ROOT / "runs" / "blue-tokai-2026-11-29")
        rep.decisions_data = {**rep.decisions_data, "empty_reasons": {
            "double_down": "Need more market evidence.", "fix": "Need more market evidence.",
            "test": "Need more market evidence."}}
        html = kit.render("pincon_benchmark_summary.html.j2", rep.context(False))
        self.assertIn("Need more market evidence.", html)
        self.assertIn("See the test cards below (3).", html)

    def test_board_keeps_four_categories(self):
        syn = {"decision_summary": {"double_down": ["B21 logo"], "fix": [],
                                    "test": ["B12 festival"], "stop": []}}
        board = dv.board(syn, DEC)
        self.assertEqual(list(board), ["double_down", "fix", "test", "stop"])
        self.assertTrue(board["double_down"][0]["evidence"])
        self.assertEqual(board["fix"], [])

    def test_strategy_builds_one_sentence(self):
        brief = dict(BRIEF, brand="Acme", positioning={"alternative": "Soap", "category": "Face care",
                                                       "unique_attribute": "Cold-pressed oil", "value": "No tightness",
                                                       "best_fit_customer": "Dry skin"}, jobs=["Clear acne"],
                     success_metric="Add-to-cart rate")
        s = dv.strategy(brief)
        self.assertTrue(s["present"])
        self.assertIn("Dry skin", s["positioning"])
        self.assertIn("Acme", s["positioning"])

    def test_claims_split(self):
        c = dv.claims({"claim_proof_pairs": [
            {"creative": "C1-1", "claim": "Safety", "proof": ["Proof point"], "status": "supported"},
            {"creative": "C1-2", "claim": "Speed", "proof": [], "status": "unsupported"}]})
        self.assertEqual((c["supported"], c["unsupported"]), (1, 1))
        self.assertEqual(c["examples"][0]["creative"], "C1-2")

    def test_matrix_dots(self):
        m = dv.matrix(DEC, {"decision_summary": {"double_down": ["B21"]}})
        self.assertEqual(len(m["points"]), 2)
        self.assertTrue(all(0 <= p["x"] <= 1 and p["y"] in (0, 1) for p in m["points"]))

    def test_coverage_grid(self):
        recs = [{"idea": "A", "role": "hero", "stage": "Awareness", "format": "Film"},
                {"idea": "B", "role": "hub", "stage": "Action", "format": "Carousel"},
                {"idea": "C", "role": "hygiene", "stage": "Action", "format": "Film"}]
        cov = dv.coverage(recs)
        self.assertEqual(cov["stages"], ["Awareness", "Action"])
        self.assertEqual(cov["formats"], ["Film", "Carousel"])
        self.assertEqual([r["n"] for r in cov["roles"]], [1, 1, 1])
        action = next(r for r in cov["grid"] if r["stage"] == "Action")
        self.assertEqual(action["cells"][0]["ideas"], [3])


if __name__ == "__main__":
    unittest.main()
