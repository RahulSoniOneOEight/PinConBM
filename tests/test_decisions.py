import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import decide
import stats as stats_tool
from validate import decisions_errors, schema_errors
from gates import passes


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name)
        (self.run / "analysis").mkdir()
        write(self.run / "brief.json", {})
        self.creatives = [
            {"id": "C1-1", "competitor": "Acme", "paid_or_organic": "Paid",
             "product_match": "Exact product", "format": "Video"},
            {"id": "C1-2", "competitor": "Acme", "paid_or_organic": "Organic",
             "product_match": "Exact product", "format": "Video"},
            {"id": "C0-1", "competitor": "Brand", "paid_or_organic": "Paid",
             "product_match": "Exact product", "format": "Video"},
            {"id": "C2-1", "competitor": "Beta", "paid_or_organic": "Paid",
             "product_match": "Exact product", "format": "Image"},
        ]
        write(self.run / "creatives.json", {"creatives": self.creatives})
        write(self.run / "stats.json", {
            "cohort": {"market_n": 2, "brand_n": 1, "competitors": {"Acme": {}, "Brand": {}}},
            "parameters": {
                "B02": {
                    "market": {"of": 5, "confidence": "medium",
                               "competitors": {"Acme": 1, "Beta": 1},
                               "options": {"Problem call-out": ["C1-1", "C2-1"]}},
                    "brand": {"of": 2, "confidence": "low",
                              "competitors": {"Brand": 1},
                              "options": {"Problem call-out": ["C0-1"]}},
                }
            },
        })
        write(self.run / "analysis" / "C1-1.json", {
            "findings": {
                "B02": {"visible": True, "option": "Problem call-out"},
                "B03": {"visible": True, "option": "Safety / trust"},
                "B05": {"visible": True, "option": "Proof point"},
                "B16": {"visible": True, "option": "Certification"},
                "B26": {"visible": True, "option": "Under 1 s"},
                "B27": {"visible": True, "option": "2–5 s"},
                "B29": {"visible": True, "option": "End card"},
            }
        })
        write(self.run / "analysis" / "C1-2.json", {
            "findings": {
                "B02": {"visible": True, "option": "Problem call-out"},
                "B03": {"visible": True, "option": "Safety / trust"},
                "B05": {"visible": True, "option": "Feature"},
                "B16": {"visible": True, "option": "None"},
            }
        })

    def tearDown(self):
        self.tmp.cleanup()

    def test_thresholds(self):
        self.assertEqual(decide.classify(6, 10, 2), "table_stakes")
        self.assertEqual(decide.classify(3, 10, 2), "differentiator")
        self.assertEqual(decide.classify(1, 10, 2), "white_space")
        self.assertEqual(decide.classify(4, 4, 1), "insufficient")

    def test_decision_output_and_claim_proof(self):
        out = decide.decide(self.run)
        decision = next(d for d in out["parameter_decisions"]
                        if d["parameter"] == "B02" and d["option"] == "Problem call-out")
        self.assertEqual(decision["market"]["n"], 2)
        self.assertEqual(decision["market"]["coverage"], 2)
        self.assertEqual(decision["evidence_class"], "differentiator")
        self.assertEqual(decision["brand"]["n"], 1)
        claims = {c["creative"]: c for c in out["claim_proof_pairs"]}
        self.assertEqual(claims["C1-1"]["status"], "supported")
        self.assertEqual(claims["C1-2"]["status"], "unsupported")
        self.assertEqual(out["video_sequences"][0]["creative"], "C1-1")
        self.assertEqual(schema_errors(out, "decisions"), [])
        self.assertEqual(decisions_errors(out, self.run), [])

    def test_stats_cohort(self):
        out = stats_tool.stats(self.run)
        self.assertEqual(out["cohort"]["market_n"], 3)
        self.assertEqual(out["cohort"]["brand_n"], 1)
        self.assertEqual(out["cohort"]["paid_organic"]["market"]["Paid"], 2)
        self.assertEqual(out["cohort"]["paid_organic"]["market"]["Organic"], 1)
        self.assertEqual(out["cohort"]["competitors"]["Acme"]["creatives"], 2)

    def test_spec_and_comparison_do_not_count_as_proof(self):
        a = self.run / "analysis" / "C1-2.json"
        for support in ("Spec / ingredient", "Comparison"):
            data = json.loads(a.read_text(encoding="utf-8"))
            data["findings"]["B05"]["option"] = support
            write(a, data)
            pair = next(p for p in decide.decide(self.run)["claim_proof_pairs"]
                        if p["creative"] == "C1-2")
            self.assertEqual(pair["status"], "unsupported")
            self.assertEqual(pair["proof"], [])

    def test_pilot_reasons_need_a_nonempty_thin_market(self):
        write(self.run / "stats.json", {
            "market_n": 2, "cohort": {"market_n": 2},
            "parameters": {"B02": {"market": {"of": 2, "confidence": "low",
                                                "options": {"Problem call-out": ["C1-1"]}},
                                   "brand": {"of": 1, "options": {}}}},
        })
        result = decide.decide(self.run)
        self.assertTrue(result["pilot"])
        self.assertIn("5 comparable market creatives", result["empty_reasons"]["fix"])
        self.assertEqual(schema_errors(result, "decisions"), [])
        write(self.run / "stats.json", {"market_n": 0, "cohort": {"market_n": 0}, "parameters": {}})
        empty = decide.decide(self.run)
        self.assertFalse(empty["pilot"])
        self.assertNotIn("empty_reasons", empty)

    def test_unbacked_claim_and_badge_need_creative_level_proof(self):
        stats = json.loads((self.run / "stats.json").read_text(encoding="utf-8"))
        for pid, option in (("B18", "Numeric claim"), ("S11", "Record / award badge")):
            stats["parameters"][pid] = {
                "market": {"of": 2, "confidence": "low", "options": {}},
                "brand": {"of": 1, "options": {option: ["C0-1"]}},
            }
        write(self.run / "stats.json", stats)
        brand = self.run / "analysis" / "C0-1.json"
        data = {"findings": {"B05": {"option": "Spec / ingredient"},
                             "B16": {"visible": True, "option": "None"}}}
        write(brand, data)
        rows = decide.decide(self.run)["parameter_decisions"]
        risks = [r for r in rows if r["parameter"] in ("B18", "S11")]
        self.assertTrue(all(passes("stop", r) and r["risk_evidence"] == ["C0-1"] for r in risks))
        data["findings"]["B16"]["option"] = "Certification"
        write(brand, data)
        rows = decide.decide(self.run)["parameter_decisions"]
        self.assertTrue(all(not passes("stop", r) for r in rows if r["parameter"] in ("B18", "S11")))


if __name__ == "__main__":
    unittest.main()
