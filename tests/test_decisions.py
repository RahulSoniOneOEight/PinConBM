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


if __name__ == "__main__":
    unittest.main()
