import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from review import coverage_issues, decision_gate_issues, test_card_issues  # noqa: E402
from validate import schema_errors  # noqa: E402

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
    {"parameter": "B12", "option": "Festival / holiday", "evidence_class": "white_space",
     "brand_gap": 0.4, "brand": {"n": 0}},
    {"parameter": "B21", "option": "Logo", "evidence_class": "table_stakes",
     "brand_gap": 0.3, "brand": {"n": 2}},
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
        self.assertTrue(any("public signal" in i for i in test_card_issues(syn, brief)))

    def test_three_proven_cards_are_rejected(self):
        brief = dict(BRIEF, success_metric="Add-to-cart rate")
        cards = [dict(CARD, **{"class": "proven"}) for _ in range(3)]
        syn = dict(SYN, test_candidates=cards)
        self.assertTrue(any("all proven" in i for i in test_card_issues(syn, brief)))

    def test_job_must_be_named_when_brief_has_jobs(self):
        brief = dict(BRIEF, success_metric="Add-to-cart rate", jobs=["Clear acne"])
        self.assertTrue(any("no job" in i for i in test_card_issues(SYN, brief)))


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


if __name__ == "__main__":
    unittest.main()
