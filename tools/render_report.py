"""Write report.md (the summary) and creative_notes.md (every creative's 54-parameter notes) for a run
from its JSON files (same layout as templates/report.md).

  python tools/render_report.py runs/<brand>-<date>
"""
import json, re, sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from report_text import ACTIVATION_CAVEAT
import decision_view as dv
from report_contract import require_implemented_track

ROOT = Path(__file__).resolve().parent.parent
MATCH = ["Exact product", "Same product type", "Brand range", "No product"]
PARAMS = {p["id"]: p["name"] for p in json.loads((ROOT / "knowledge/parameters.json").read_text(encoding="utf-8"))}


def load(run, name):
    return json.loads((run / name).read_text(encoding="utf-8"))


def cell(x):
    return str(x if x not in (None, "") else "–").replace("|", "/").replace("\n", " ")


def link(label, url):
    return f"[{label}]({url})" if url else "–"


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]


def house_value(house, side, kind):
    h = house[side]
    if kind == "promise":
        p = h["promise"]
        return f"{p['option']} ({p['n']} of {p['of']})" if p else "–"
    return "; ".join(f"{p['option']} ({p['n']} of {p['of']})" for p in h[kind]) or "–"


def render(run):
    require_implemented_track(run)
    b, comp, cr = load(run, "brief.json"), load(run, "competitors.json")["competitors"], load(run, "creatives.json")["creatives"]
    syn, rec = load(run, "synthesis.json"), load(run, "recommendations.json")["recommendations"]
    decisions = load(run, "decisions.json") if (run / "decisions.json").exists() else {}
    board, claims, house = dv.board(syn, decisions), dv.claims(decisions), dv.message_house(decisions)
    strategy, cov = dv.strategy(b), dv.coverage(rec)
    analyses = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((run / "analysis").glob("*.json"))}
    log = (run / "log.md").read_text(encoding="utf-8") if (run / "log.md").exists() else ""
    skipped = [l.split("SKIPPED", 1)[1].strip(" :-.") for l in log.splitlines() if "SKIPPED" in l]
    gaps = [l.split("GAP:", 1)[1].strip(" .") for l in log.splitlines() if "GAP:" in l]
    n = lambda f: sum(1 for c in cr if f(c))
    market = [c for c in cr if not c["id"].startswith("C0-")]
    match = ", ".join(f"{sum(1 for c in market if c.get('product_match') == m)} {m.lower()}" for m in MATCH)
    # run folders are named <brand>-<YYYY-MM-DD>; the report keeps the run's date when re-rendered later
    day = re.search(r"\d{4}-\d{2}-\d{2}$", run.resolve().name)

    out = [f"# PinCon Benchmark: {b['brand']} – {b['product']}", "",
           f"{b['market']} · {day.group() if day else date.today().isoformat()} · last {b['time_window_days']} days · Platforms: {', '.join(b['platforms'])}",
           f"Coverage: {len(comp)} competitors, {len(cr)} creatives ({n(lambda c: c['paid_or_organic'] == 'Paid')} paid, "
           f"{n(lambda c: c['paid_or_organic'] == 'Organic')} organic; {n(lambda c: c['format'] != 'Video')} photo, "
           f"{n(lambda c: c['format'] == 'Video')} video). Product match of the {len(market)} competitor creatives: {match}. "
           f"Popular = longest-running ads and most versions (paid) and most views or likes (organic); public signals only, "
           f"no reach, spend or sales data. Sources skipped: {'; '.join(skipped) or 'none'}. Gaps: {'; '.join(gaps) or 'none'}. "
           f"{ACTIVATION_CAVEAT}", ""]

    if strategy["present"]:
        out += ["## Scope and strategy", ""]
        for label, value in (("Positioning", strategy["positioning"]), ("Jobs", strategy["jobs"]),
                             ("Entry points", strategy["entry_points"]), ("Success metric", strategy["success_metric"]),
                             ("Insight", strategy["insight"])):
            if value:
                out.append(f"- **{label}:** {value if isinstance(value, str) else ' · '.join(value)}")
        out.append("")

    out += ["## Decisions", ""]
    for key, label in (("double_down", "Double down"), ("fix", "Fix"), ("test", "Test"), ("stop", "Stop")):
        out.append(f"**{label}**")
        if board[key]:
            for d in board[key]:
                out.append(f"- {d['text']}")
                e = d["evidence"]
                if e:
                    out.append(f"  - Evidence: {e['parameter']} · {e['option']} — {e['market_n']} of {e['market_of']} "
                               f"market, {e['brand_n']} of {e['brand_of']} {b['brand']} · {e['class_label']} · "
                               f"{e['confidence']} confidence")
        else:
            out.append("- None in this run.")
        out.append("")
    tests = syn.get("test_candidates", [])
    if tests:
        out += ["### Tests to run", ""] + table(
            ["Priority", "Class", "Hypothesis", "Tension", "Control", "Variant", "Metric (HEART)", "Guardrail", "Evidence"],
            [[t["priority"], t.get("class", "–"), t["hypothesis"], t.get("tension", "–"), t["control"], t["variant"],
              f'{t["metric"]} ({t.get("heart", "–")})', t["guardrail"], ", ".join(t["evidence"])] for t in tests])

    out += ["", "## Why: findings and claims", ""] + [f"{i}. {f}" for i, f in enumerate(syn["headline_findings"], 1)]
    if claims["total"]:
        out += ["", f"**Claim and proof:** {claims['supported']} of {claims['total']} claims carry visible proof."]
        out += [f"- {e['creative']}: “{e['claim']}” with no visible proof" for e in claims["examples"]]

    out += ["", "## Competitors", ""] + table(
        ["Competitor", "Why", "Matching product", "Website", "Instagram", "YouTube", "Ad Library", "Creatives"],
        [[c["name"], c["why"], link(c.get("product_name") or "page", c.get("product_page")), link("site", c.get("website")), link("Instagram", c.get("instagram")),
          link("YouTube", c.get("youtube")), link("ads", c.get("ad_library")),
          n(lambda x, c=c: x["competitor"] == c["name"])] for c in comp])

    out += ["", "## Competitor notes"]
    for c in syn["competitor_notes"]:
        out += ["", f"### {c['competitor']}", c["note"], "", "- Recurring: " + "; ".join(c["recurring"]),
                "- Standout: " + "; ".join(c["standout_creatives"])]

    bb = syn["brand_baseline"]
    out += ["", f"## {b['brand']} vs the market"]
    if house:
        out += ["", "### Message house, observed", "", house["note"], ""] + table(
            ["", b["brand"], "Market"],
            [[label, house_value(house, "brand", kind), house_value(house, "market", kind)]
             for kind, label in (("promise", "Promise"), ("pillars", "Pillars"), ("proofs", "Proof"))])
    out += ["", bb["note"], ""] + table(
        ["Parameter", b["brand"], "Market", "Gap", "Evidence"],
        [[f"{v['parameter']} {PARAMS.get(v['parameter'], '')}", v["brand"], v["market"], v["gap"], ", ".join(v["evidence"])]
         for v in bb["vs_market"]])

    out += ["", "Every creative's notes on all 54 parameters are in [creative_notes.md](creative_notes.md)."]

    notes = [f"# Creative notes: {b['brand']} – {b['product']}", "", "Appendix to [report.md](report.md)."]
    for c in cr:
        a = analyses.get(c["id"])
        notes += ["", f"## {c['id']} {c['competitor']} – {c['placement']}, {c['format']}", ""]
        if not a:
            notes.append("Not analysed."); continue
        rows = []
        for pid, f in a["findings"].items():
            w = f["where"] or [{}]
            rows.append([pid, PARAMS.get(pid, ""), f["finding"] + (f" ({f['option']})" if f.get("option") else ""),
                         " / ".join(x.get("shot") or "–" for x in w), " / ".join(x.get("layer", "–") for x in w),
                         " / ".join(", ".join(x.get("assets", [])) or "–" for x in w)])
        notes += table(["ID", "Parameter", "Finding", "Shot", "Layer", "Assets"], rows)

    out += ["", "## Market patterns", ""] + table(
        ["Parameter", "What most do", "Rare or missing (gaps)", "Evidence"],
        [[f"{m['parameter']} {PARAMS.get(m['parameter'], '')}", m["common"], m["rare_or_missing"], ", ".join(m["evidence"])]
         for m in syn["market_patterns"]])

    if cov["roles"]:
        out += ["", "Portfolio: " + " · ".join(f"{r['n']} {r['role']}" for r in cov["roles"])
                + f". Stages: {', '.join(cov['stages']) or '–'}. Formats: {', '.join(cov['formats']) or '–'}."]
    out += ["", "## Recommended content", ""] + table(
        ["#", "Role", "Idea", "Audience", "Format and platform", "Hook", "Message and proof", "Offer / CTA",
         "Style (layers)", "Verify before publishing", "Based on"],
        [[i, r.get("role", "–"), r["idea"], r["audience"], r["format_platform"], r["hook"], r["message_proof"], r["offer_cta"],
          r["style_layers"],
          "; ".join(c.get("text", "") for c in (r.get("claims") or []) if c.get("status") == "needs_verification") or "–",
          ", ".join(r["based_on"])] for i, r in enumerate(rec, 1)])

    out += ["", "## Sample creatives", "", f"`C0-…` are {b['brand']}'s own creatives (baseline).", ""] + table(
        ["ID", "Brand", "Product shown", "Match", "Platform · placement", "Format", "Paid / organic", "Why picked", "Date seen", "Link"],
        [[c["id"], c["competitor"], c.get("product_shown"), c.get("product_match"), f"{c['platform']} · {c['placement']}",
          c["format"] + (f", {c['duration_s']:.1f} s" if c.get("duration_s") is not None else ""),
          c["paid_or_organic"], c.get("selection_reason"), c["date_seen"], link("open", c["link"])] for c in cr])

    out.append("")
    notes.append("")
    (run / "report.md").write_text("\n".join(out), encoding="utf-8")
    (run / "creative_notes.md").write_text("\n".join(notes), encoding="utf-8")
    print(f"report.md + creative_notes.md written: {len(comp)} competitors, {len(cr)} creatives, {len(rec)} ideas")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__); sys.exit(1)
    render(Path(sys.argv[1]))
