import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from review import coverage_issues, decision_gate_issues, test_card_issues as _test_card_issues  # noqa: E402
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


class TestCardTests(unittest.TestCase):
    def test_public_signal_metric_is_rejected(self):
        brief = dict(BRIEF, success_metric="Add-to-cart rate")
        syn = dict(SYN, test_candidates=[dict(CARD, metric="Instagram views")])
        self.assertTrue(any("public signal" in i for i in _test_card_issues(syn, brief)))

    def test_three_proven_cards_are_rejected(self):
        brief = dict(BRIEF, success_metric="Add-to-cart rate")
        cards = [dict(CARD, **{"class": "proven"}) for _ in range(3)]
        syn = dict(SYN, test_candidates=cards)
        self.assertTrue(any("all proven" in i for i in _test_card_issues(syn, brief)))

    def test_job_must_be_named_when_brief_has_jobs(self):
        brief = dict(BRIEF, success_metric="Add-to-cart rate", jobs=["Clear acne"])
        self.assertTrue(any("no job" in i for i in _test_card_issues(SYN, brief)))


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
