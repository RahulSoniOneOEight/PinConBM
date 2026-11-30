"""Count the analysis files, so the synthesis never counts by hand (step 5).

  python tools/stats.py runs/<brand>-<date>

Writes stats.json: for every parameter with options, which creatives chose each option, for the
market (competitor creatives) and the brand (C0-...) separately, how many creatives the parameter
applies to ("of"), which were not visible, competitor coverage and confidence; plus a cohort block
with product-match, paid/organic and competitor composition. Options joined with " + " count for
each option. Synthesis copies its numbers from here ("7 of 15" = n and of).
"""
import json, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from options import split_options
from report_contract import require_implemented_track

ROOT = Path(__file__).resolve().parent.parent
PARAMS = {p["id"]: p for p in json.loads((ROOT / "knowledge/parameters.json").read_text(encoding="utf-8"))}


def stats(run):
    require_implemented_track(run)
    creatives = json.loads((run / "creatives.json").read_text(encoding="utf-8"))["creatives"]
    out = {"market_n": 0, "brand_n": 0,
           "product_match": {"market": defaultdict(list), "brand": defaultdict(list)},
           "cohort": {
               "market_n": 0, "brand_n": 0,
               "product_match": {"market": defaultdict(int), "brand": defaultdict(int)},
               "paid_organic": {"market": defaultdict(int), "brand": defaultdict(int)},
               "competitors": {},
           },
           "parameters": {}}
    for c in creatives:
        group = "brand" if c["id"].startswith("C0-") else "market"
        out[f"{group}_n"] += 1
        match = c.get("product_match") or "not recorded"
        paid = c.get("paid_or_organic") or "Unknown"
        out["product_match"][group][match].append(c["id"])
        out["cohort"][f"{group}_n"] += 1
        out["cohort"]["product_match"][group][match] += 1
        out["cohort"]["paid_organic"][group][paid] += 1
        comp = out["cohort"]["competitors"].setdefault(
            c["competitor"], {"creatives": 0, "paid": 0, "organic": 0, "unknown": 0,
                              "product_match": defaultdict(int)})
        comp["creatives"] += 1
        comp["paid" if paid == "Paid" else "organic" if paid == "Organic" else "unknown"] += 1
        comp["product_match"][match] += 1

        path = run / "analysis" / f"{c['id']}.json"
        if not path.exists():
            continue
        for pid, f in json.loads(path.read_text(encoding="utf-8"))["findings"].items():
            if not PARAMS.get(pid, {}).get("options"):
                continue
            p = out["parameters"].setdefault(pid, {g: {
                "of": 0, "options": defaultdict(list), "not_visible": [], "competitors": defaultdict(int)
            } for g in ("market", "brand")})
            p[group]["of"] += 1
            p[group]["competitors"][c["competitor"]] += 1
            if not f.get("visible") or not f.get("option"):
                p[group]["not_visible"].append(c["id"]); continue
            for o in split_options(f["option"], PARAMS[pid]["options"]):
                p[group]["options"][o].append(c["id"])

    for p in out["parameters"].values():
        for group in ("market", "brand"):
            g = p[group]
            g["coverage"] = len(g["competitors"])
            g["confidence"] = ("high" if g["of"] >= 10 and g["coverage"] >= 3 else
                               "medium" if g["of"] >= 5 and g["coverage"] >= 2 else "low")
            g["options"] = dict(g["options"])
            g["competitors"] = dict(g["competitors"])
    out["cohort"]["product_match"] = {g: dict(v) for g, v in out["cohort"]["product_match"].items()}
    out["cohort"]["paid_organic"] = {g: dict(v) for g, v in out["cohort"]["paid_organic"].items()}
    for c in out["cohort"]["competitors"].values():
        c["product_match"] = dict(c["product_match"])
    out["cohort"]["direct_product_n"] = out["cohort"]["product_match"]["market"].get("Exact product", 0)
    out["cohort"]["same_type_n"] = out["cohort"]["product_match"]["market"].get("Same product type", 0)
    out["cohort"]["range_n"] = out["cohort"]["product_match"]["market"].get("Brand range", 0)
    out["cohort"]["no_product_n"] = out["cohort"]["product_match"]["market"].get("No product", 0)

    (run / "stats.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"stats.json: {out['market_n']} market + {out['brand_n']} brand creatives, {len(out['parameters'])} parameters")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__); sys.exit(1)
    stats(Path(sys.argv[1]))
