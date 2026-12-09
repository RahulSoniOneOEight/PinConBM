"""Mode-aware decision candidates for explicitly tracked runs.

    python tools/tracked_decide.py runs/<brand>-<date>

Writes ``decisions.json`` in the same broad shape as the legacy tool, plus a
``mode`` and market-standard classes:
- benchmark/partial: table_stakes >= 60%, differentiator 20-59%, white_space
  < 20%, insufficient under 5 creative-answers or 2 competitors
- launch: market_standard, common, rare, insufficient (brand-free)
Candidates are rule-based; the synthesis skill applies the gates and writes
the actual decisions. No positivity or spend is invented here.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from options import split_options
from tracked_run import SCORED_KINDS, is_tracked, load

ROOT = Path(__file__).resolve().parent.parent
PARAMS = {p["id"]: p for p in json.loads((ROOT / "knowledge/parameters.json").read_text(encoding="utf-8"))}


def classify(mode, n, of, coverage):
    if of < 5 or coverage < 2:
        return "insufficient"
    share = n / of
    if mode == "launch":
        return "market_standard" if share >= 0.6 else "common" if share >= 0.2 else "rare"
    return "table_stakes" if share >= 0.6 else "differentiator" if share >= 0.2 else "white_space"


def message_house(run, ids):
    def top(pid, limit):
        counts, of = defaultdict(list), 0
        for cid in ids:
            path = run / "analysis" / f"{cid}.json"
            if not path.exists():
                continue
            f = json.loads(path.read_text(encoding="utf-8")).get("findings", {}).get(pid, {})
            if not f.get("visible") or not f.get("option"):
                continue
            of += 1
            for option in split_options(f["option"], PARAMS[pid]["options"]):
                counts[option].append(cid)
        ordered = sorted(counts.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:limit]
        return [{"option": o, "n": len(cids), "of": of} for o, cids in ordered]
    return {"promise": (top("B03", 1) or [None])[0], "pillars": top("B05", 3),
            "proofs": top("B16", 3), "creatives": len(ids)}


def decide(run):
    run = Path(run)
    if not is_tracked(run):
        raise ValueError("tracked decisions need an explicit brief.mode")
    brief, comp = load(run, "brief.json"), load(run, "competitors.json")
    mode, brand_name = brief["mode"], comp["brand"]["name"]
    stats = load(run, "stats.json")
    creatives = {c["id"]: c for c in load(run, "creatives.json")["creatives"]}
    scored = {cid: c for cid, c in creatives.items() if c.get("kind") in SCORED_KINDS}
    market_ids = [cid for cid, c in scored.items() if c["competitor"] != brand_name]
    brand_ids = [cid for cid, c in scored.items() if c["competitor"] == brand_name]

    rows = []
    for pid in sorted(stats["parameters"]):
        p = stats["parameters"][pid]
        m, b = p["market"], p["brand"]
        options = sorted(set(m.get("options", {})) | set(b.get("options", {})))
        for option in options:
            m_ids = m.get("options", {}).get(option, [])
            b_ids = b.get("options", {}).get(option, [])
            coverage = len({creatives[i]["competitor"] for i in m_ids})
            rows.append({
                "parameter": pid, "option": option,
                "market": {"n": len(m_ids), "of": m["of"], "coverage": coverage,
                           "share": round(len(m_ids) / m["of"], 2) if m["of"] else 0},
                "brand": {"n": len(b_ids), "of": b["of"],
                          "share": round(len(b_ids) / b["of"], 2) if b["of"] else 0},
                "brand_gap": round((len(m_ids) / m["of"] if m["of"] else 0)
                                   - (len(b_ids) / b["of"] if b["of"] else 0), 2),
                "evidence_class": classify(mode, len(m_ids), m["of"], coverage),
                "confidence": m.get("confidence", "low"),
                "evidence": sorted(m_ids),
            })

    claims, risks = [], []
    for cid in sorted(scored):
        path = run / "analysis" / f"{cid}.json"
        if not path.exists():
            continue
        findings = json.loads(path.read_text(encoding="utf-8")).get("findings", {})
        claim = findings.get("B03", {})
        if claim.get("visible") and claim.get("option"):
            proof = []
            proof += [o for o in split_options(findings.get("B05", {}).get("option") or "", PARAMS["B05"]["options"])
                      if o in {"Proof point", "Comparison", "Spec / ingredient"}]
            proof += [o for o in split_options(findings.get("B16", {}).get("option") or "", PARAMS["B16"]["options"])
                      if o != "None"]
            claims.append({"creative": cid, "claim": claim["option"], "proof": list(dict.fromkeys(proof)),
                           "status": "supported" if proof else "unsupported"})
        claim_type = split_options(findings.get("B18", {}).get("option") or "", PARAMS["B18"]["options"])
        proof_type = split_options(findings.get("B16", {}).get("option") or "", PARAMS["B16"]["options"])
        if any(o in {"Superlative claim", "Before / after", "Claim with asterisk and T&C"} for o in claim_type) \
                and (not proof_type or proof_type == ["None"]):
            risks.append({"creative": cid, "kind": "unbacked_claim",
                          "detail": f'B18 {findings["B18"].get("option")}; B16 has no proof'})

    video = []
    for cid in sorted(scored):
        if scored[cid]["format"] != "Video":
            continue
        path = run / "analysis" / f"{cid}.json"
        if not path.exists():
            continue
        findings = json.loads(path.read_text(encoding="utf-8")).get("findings", {})
        video.append({"creative": cid, "hook_type": findings.get("B02", {}).get("option"),
                      "brand_first": findings.get("B26", {}).get("option"),
                      "product_first": findings.get("B27", {}).get("option"),
                      "cta_timing": findings.get("B29", {}).get("option")})

    out = {
        "version": 1, "mode": mode, "confidence": stats["confidence"],
        "cohort": stats["cohort"],
        "message_house": {
            "derived": True,
            "note": "Observed from this run's creatives (B03 promise, B05 support, B16 proof); not the brand's approved message house.",
            "brand": message_house(run, brand_ids) if brand_ids else {"promise": None, "pillars": [], "proofs": [], "creatives": 0},
            "market": message_house(run, market_ids),
        },
        "parameter_decisions": rows,
        "claim_proof_pairs": claims,
        "risk_candidates": risks,
        "video_sequences": video,
        "note": "Rule-based candidates only. The synthesis skill chooses Must-haves/Ownable spaces or double_down/fix/test/stop and must not treat class as a recommendation.",
    }
    (run / "decisions.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counts = defaultdict(int)
    for row in rows:
        counts[row["evidence_class"]] += 1
    print(f"decisions.json ({mode}): {len(rows)} option rows {dict(counts)}, "
          f"{len(claims)} claims, {len(risks)} risk candidates")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        decide(sys.argv[1])
    except (FileNotFoundError, ValueError) as exc:
        sys.exit(f"Decisions not written: {exc}")
