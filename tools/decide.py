"""Turn stats.json into decision candidates (step 5).

  python tools/decide.py runs/<brand>-<date>

Writes decisions.json:
- cohort: product-match, paid/organic and competitor composition
- message_house: the promise (B03), support (B05) and proof (B16) each group repeats,
  marked derived because it is observed from this sample, not the brand's approved house
- parameter_decisions: every option with market/brand counts, competitor coverage,
  confidence and a rule-based evidence class
- claim_proof_pairs: each creative's value proposition and the visible proof it carries
- brand_cues: brand presence cues and their frequency in the brand's own creatives
- video_sequences: hook, brand/product timing and CTA timing per video

The evidence class is deterministic: table_stakes (>=60% of the comparable market),
differentiator (20-59%), white_space (<20%), insufficient (<5 creatives or <2 competitors).
The synthesis skill turns these candidates into decisions and test cards; the class is not
a strategic recommendation by itself.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from options import split_options
from gates import contextual_risk
from report_contract import require_implemented_track

ROOT = Path(__file__).resolve().parent.parent
PARAMS = {p["id"]: p for p in json.loads((ROOT / "knowledge/parameters.json").read_text(encoding="utf-8"))}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def classify(n, of, coverage):
    if of < 5 or coverage < 2:
        return "insufficient"
    share = n / of
    if share >= 0.6:
        return "table_stakes"
    if share >= 0.2:
        return "differentiator"
    return "white_space"


def option_counts(run, ids, pid):
    """[(option, [creative ids])] and how many creatives could be read, for one parameter."""
    counts = defaultdict(list)
    of = 0
    for cid in ids:
        path = run / "analysis" / f"{cid}.json"
        if not path.exists():
            continue
        f = load(path).get("findings", {}).get(pid, {})
        if not f.get("visible") or not f.get("option"):
            continue
        of += 1
        for o in split_options(f["option"], PARAMS[pid]["options"]):
            counts[o].append(cid)
    return counts, of


def message_house(run, ids):
    """The promise, support and proof a group of creatives actually repeats.

    This is what the sample shows, not what the brand has approved: B03 gives the promise,
    B05 the support and B16 the proof. The synthesis compares it with the market and the
    positioning the user gave.
    """
    def top(pid, limit):
        counts, of = option_counts(run, ids, pid)
        ordered = sorted(counts.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:limit]
        return [{"option": o, "n": len(cids), "of": of} for o, cids in ordered]

    return {"promise": (top("B03", 1) or [None])[0],
            "pillars": top("B05", 3),
            "proofs": top("B16", 3),
            "creatives": len(ids)}


def decide(run):
    require_implemented_track(run)
    stats = load(run / "stats.json")
    creatives = {c["id"]: c for c in load(run / "creatives.json")["creatives"]}
    cohort = stats.get("cohort", {})
    id_to_comp = {cid: c["competitor"] for cid, c in creatives.items()}
    brand_findings = {cid: load(run / "analysis" / f"{cid}.json").get("findings", {})
                      for cid in creatives if cid.startswith("C0-")
                      and (run / "analysis" / f"{cid}.json").exists()}

    decisions = []
    for pid in sorted(stats.get("parameters", {})):
        p = stats["parameters"][pid]
        market, brand = p["market"], p["brand"]
        options = sorted(set(market.get("options", {})) | set(brand.get("options", {})))
        for option in options:
            m_ids = market.get("options", {}).get(option, [])
            b_ids = brand.get("options", {}).get(option, [])
            n_m, of_m = len(m_ids), market.get("of", 0)
            n_b, of_b = len(b_ids), brand.get("of", 0)
            coverage = len({id_to_comp.get(i) for i in m_ids if i in id_to_comp})
            decisions.append({
                "parameter": pid,
                "option": option,
                "market": {
                    "n": n_m, "of": of_m,
                    "share": round(n_m / of_m, 2) if of_m else 0,
                    "coverage": coverage,
                },
                "brand": {
                    "n": n_b, "of": of_b,
                    "share": round(n_b / of_b, 2) if of_b else 0,
                },
                "brand_gap": round((n_m / of_m if of_m else 0) - (n_b / of_b if of_b else 0), 2),
                "evidence_class": classify(n_m, of_m, coverage),
                "confidence": market.get("confidence", "low"),
                "evidence": sorted(m_ids),
                "risk_evidence": sorted(cid for cid in b_ids if contextual_risk(
                    pid, option, brand_findings.get(cid, {}))),
            })

    claims = []
    for cid, creative in sorted(creatives.items()):
        path = run / "analysis" / f"{cid}.json"
        if not path.exists():
            continue
        findings = load(path).get("findings", {})
        claim = findings.get("B03", {})
        if not claim.get("visible") or not claim.get("option"):
            continue
        b05 = split_options(findings.get("B05", {}).get("option") or "", PARAMS["B05"]["options"])
        b16 = split_options(findings.get("B16", {}).get("option") or "", PARAMS["B16"]["options"])
        proof = [o for o in b05 if o == "Proof point"]
        proof += [o for o in b16 if o != "None"]
        proof = list(dict.fromkeys(proof))
        claims.append({
            "creative": cid,
            "claim": claim["option"],
            "proof": proof,
            "status": "supported" if proof else "unsupported",
        })

    brand_cues = defaultdict(lambda: defaultdict(list))
    for cid, creative in sorted(creatives.items()):
        if not cid.startswith("C0-"):
            continue
        path = run / "analysis" / f"{cid}.json"
        if not path.exists():
            continue
        findings = load(path).get("findings", {})
        for pid, key in (("B21", "B21"), ("B26", "B26")):
            for option in split_options(findings.get(pid, {}).get("option") or "", PARAMS[pid]["options"]):
                brand_cues[key][option].append(cid)

    video_sequences = []
    for cid, creative in sorted(creatives.items()):
        if creative.get("format") != "Video":
            continue
        path = run / "analysis" / f"{cid}.json"
        if not path.exists():
            continue
        findings = load(path).get("findings", {})
        video_sequences.append({
            "creative": cid,
            "hook_type": findings.get("B02", {}).get("option"),
            "brand_first": findings.get("B26", {}).get("option"),
            "product_first": findings.get("B27", {}).get("option"),
            "cta_timing": findings.get("B29", {}).get("option"),
        })

    house = {
        "derived": True,
        "note": "Observed from this run's creatives (B03 promise, B05 support, B16 proof); not the brand's approved message house.",
        "brand": message_house(run, [cid for cid in creatives if cid.startswith("C0-")]),
        "market": message_house(run, [cid for cid in creatives if not cid.startswith("C0-")]),
    }

    out = {
        "version": 1,
        "cohort": cohort,
        "message_house": house,
        "parameter_decisions": decisions,
        "claim_proof_pairs": claims,
        "brand_cues": {k: dict(v) for k, v in brand_cues.items()},
        "video_sequences": video_sequences,
        "note": "Evidence classes are rule-based candidates; the synthesis skill makes the decisions.",
    }
    out["pilot"] = bool(stats.get("market_n", cohort.get("market_n", 0))) and bool(decisions) and all(
        d["evidence_class"] == "insufficient" for d in decisions)
    if out["pilot"]:
        reason = ("Too little market evidence: a pattern needs at least 5 comparable market creatives "
                  "and 2 competitors using that option.")
        out["empty_reasons"] = {
            "double_down": reason,
            "fix": reason,
            "test": reason,
        }
    (run / "decisions.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counts = defaultdict(int)
    for d in decisions:
        counts[d["evidence_class"]] += 1
    print(f"decisions.json: {len(decisions)} option decisions ({dict(counts)}), "
          f"{len(claims)} claim-proof pairs, {len(video_sequences)} video sequences")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__); sys.exit(1)
    decide(Path(sys.argv[1]))
