"""Mode-aware statistics for explicitly tracked runs.

    python tools/tracked_stats.py runs/<brand>-<date>

Writes ``stats.json`` with the same shape the tracked synthesis reads, but:
- only scoreable kinds (ad, organic, draft) contribute ad-parameter counts;
- pack/site material is listed separately and never scored as an ad;
- confidence counts competitor creatives only;
- launch has no brand group;
- each parameter records the applicable count for its own format.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from options import split_options
from report_contract import applicable_parameters, confidence
from tracked_run import SCORED_KINDS, is_tracked, load

ROOT = Path(__file__).resolve().parent.parent
PARAMS = {p["id"]: p for p in json.loads((ROOT / "knowledge/parameters.json").read_text(encoding="utf-8"))}


def stats(run):
    run = Path(run)
    if not is_tracked(run):
        raise ValueError("stats are for explicitly tracked runs only")
    brief = load(run, "brief.json")
    comp = load(run, "competitors.json")
    brand_name = comp["brand"]["name"]
    creatives = load(run, "creatives.json")["creatives"]
    market = [c for c in creatives if c["competitor"] != brand_name and c["kind"] in SCORED_KINDS]
    brand = [c for c in creatives if c["competitor"] == brand_name and c["kind"] in SCORED_KINDS]
    other = [c for c in creatives if c["kind"] not in SCORED_KINDS]

    out = {
        "mode": brief["mode"],
        "confidence": confidence(len(market), len({c["competitor"] for c in market})),
        "market_n": len(market),
        "brand_n": len(brand),
        "scoreable_formats": sorted({c["format"] for c in market + brand}),
        "unscored_material": [{"id": c["id"], "kind": c["kind"]} for c in other],
        "parameters": {},
        "cohort": {
            "market_n": len(market),
            "brand_n": len(brand),
            "competitors": {},
            "product_match": {"market": defaultdict(int), "brand": defaultdict(int)},
            "paid_organic": {"market": defaultdict(int), "brand": defaultdict(int)},
        },
    }
    for c in market + brand:
        group = "brand" if c["competitor"] == brand_name else "market"
        match = c.get("product_match") or "not recorded"
        paid = c.get("paid_or_organic") or "Unknown"
        out["cohort"]["product_match"][group][match] += 1
        out["cohort"]["paid_organic"][group][paid] += 1
        if group == "market":
            row = out["cohort"]["competitors"].setdefault(c["competitor"], {
                "creatives": 0, "paid": 0, "organic": 0, "unknown": 0, "product_match": defaultdict(int)})
            row["creatives"] += 1
            row["paid" if paid == "Paid" else "organic" if paid == "Organic" else "unknown"] += 1
            row["product_match"][match] += 1

    formats = {c["format"] for c in market + brand}
    applicable = applicable_parameters(formats)
    for c in market + brand:
        group = "brand" if c["competitor"] == brand_name else "market"
        path = run / "analysis" / f"{c['id']}.json"
        if not path.exists():
            continue
        findings = json.loads(path.read_text(encoding="utf-8")).get("findings", {})
        for pid, f in findings.items():
            p = PARAMS.get(pid, {})
            if not p.get("options"):
                continue
            if p["applies_to"] == "Video" and c["format"] != "Video":
                continue
            if p["applies_to"] == "Image" and c["format"] == "Video":
                continue
            row = out["parameters"].setdefault(pid, {
                "name": p["name"], "applies_to": p["applies_to"],
                "market": {"of": 0, "options": defaultdict(list), "not_visible": [], "competitors": defaultdict(int)},
                "brand": {"of": 0, "options": defaultdict(list), "not_visible": [], "competitors": defaultdict(int)},
            })
            row[group]["of"] += 1
            row[group]["competitors"][c["competitor"]] += 1
            if not f.get("visible") or not f.get("option"):
                row[group]["not_visible"].append(c["id"])
                continue
            for option in split_options(f["option"], p["options"]):
                row[group]["options"][option].append(c["id"])

    for row in out["parameters"].values():
        for group in ("market", "brand"):
            g = row[group]
            g["coverage"] = len(g["competitors"])
            g["confidence"] = confidence(g["of"], g["coverage"])
            g["options"] = dict(g["options"])
            g["competitors"] = dict(g["competitors"])
    out["cohort"]["product_match"] = {g: dict(v) for g, v in out["cohort"]["product_match"].items()}
    out["cohort"]["paid_organic"] = {g: dict(v) for g, v in out["cohort"]["paid_organic"].items()}
    for row in out["cohort"]["competitors"].values():
        row["product_match"] = dict(row["product_match"])
    out["applicable_n"] = len(applicable & set(out["parameters"]))
    out["applicable_expected"] = len(applicable)
    out["cohort"]["direct_product_n"] = out["cohort"]["product_match"]["market"].get("Exact product", 0)
    out["cohort"]["same_type_n"] = out["cohort"]["product_match"]["market"].get("Same product type", 0)
    out["cohort"]["range_n"] = out["cohort"]["product_match"]["market"].get("Brand range", 0)
    out["cohort"]["no_product_n"] = out["cohort"]["product_match"]["market"].get("No product", 0)
    (run / "stats.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"stats.json: {len(market)} market + {len(brand)} brand scored creatives, "
          f"{len(out['parameters'])} parameters, confidence {out['confidence']}")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        stats(sys.argv[1])
    except (FileNotFoundError, ValueError) as exc:
        sys.exit(f"Stats not written: {exc}")
