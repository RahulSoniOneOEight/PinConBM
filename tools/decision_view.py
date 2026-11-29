"""Derive the report's decision blocks from decisions.json and synthesis.json.

The report must not re-derive numbers or re-interpret prose in two renderers, so every block
that is not authored text is built here: the strategy strip, the decision board with its
evidence line, the message house, the claim-proof summary, the 2x2 matrix and idea coverage.

Nothing here decides anything: the gates live in review.py and the synthesis skill. This module
only finds the row that supports a decision that was already written.
"""
import re
from collections import Counter, OrderedDict

PARAM_ID = re.compile(r"\b([BS][0-9]{2})\b")
CLASS_LABEL = {"table_stakes": "Table stake", "differentiator": "Differentiator",
               "white_space": "White space", "insufficient": "Thin sample"}
CLASS_COLOR = {"table_stakes": "#5A6B73", "differentiator": "#1F4D3A",
               "white_space": "#B7791F", "insufficient": "#B9B3A6"}
CLASS_ORDER = ["table_stakes", "differentiator", "white_space", "insufficient"]
STAGES = ["Awareness", "Consideration", "Action", "Full funnel"]


def _rows(decisions):
    return decisions.get("parameter_decisions", [])


def evidence(text, kind, decisions):
    """The row that supports one decision sentence, or None.

    Mirrors the gate: double_down = brand does it, fix = table stake the brand misses,
    test = white space/differentiator, stop = brand does it.
    """
    rows = _rows(decisions)
    pred = {
        "double_down": lambda r: r["brand"]["n"] > 0 and r["evidence_class"] in ("table_stakes", "differentiator"),
        "fix": lambda r: r["evidence_class"] == "table_stakes" and r["brand_gap"] > 0,
        "test": lambda r: r["evidence_class"] in ("white_space", "differentiator"),
        "stop": lambda r: r["brand"]["n"] > 0,
    }.get(kind)
    if not pred:
        return None
    for pid in PARAM_ID.findall(text):
        cands = [r for r in rows if r["parameter"] == pid and pred(r)]
        if cands:
            r = max(cands, key=lambda x: (x["market"]["n"], x["brand"]["n"]))
            return {"parameter": pid, "option": r["option"], "class": r["evidence_class"],
                    "class_label": CLASS_LABEL[r["evidence_class"]], "confidence": r["confidence"],
                    "market_n": r["market"]["n"], "market_of": r["market"]["of"],
                    "brand_n": r["brand"]["n"], "brand_of": r["brand"]["of"]}
    return None


def board(syn, decisions):
    """Four decision categories, always present, each line with its supporting row."""
    ds = syn.get("decision_summary", {})
    out = OrderedDict()
    for key in ("double_down", "fix", "test", "stop"):
        out[key] = [{"text": t, "evidence": evidence(t, key, decisions)} for t in ds.get(key, [])]
    return out


def strategy(brief):
    """The brief's strategy, one line each; empty when the user gave nothing."""
    p = brief.get("positioning") or {}
    if all(p.get(k) for k in ("alternative", "category", "unique_attribute", "value", "best_fit_customer")):
        sentence = (f"For {p['best_fit_customer']} who need {p['value']}, {brief['brand']} is the "
                    f"{p['category']} with {p['unique_attribute']}, instead of {p['alternative']}.")
    else:
        sentence = brief.get("brand_positioning", "")
    return {"positioning": sentence, "jobs": brief.get("jobs", []),
            "entry_points": brief.get("entry_points", []), "success_metric": brief.get("success_metric", ""),
            "insight": brief.get("insight", ""),
            "present": bool(sentence or brief.get("jobs") or brief.get("entry_points") or brief.get("success_metric"))}


def message_house(decisions):
    h = decisions.get("message_house")
    if not h:
        return None

    def side(key):
        s = h.get(key, {})
        return {"promise": s.get("promise"), "pillars": s.get("pillars", []),
                "proofs": s.get("proofs", []), "creatives": s.get("creatives", 0)}

    return {"brand": side("brand"), "market": side("market"), "note": h.get("note", "")}


def claims(decisions):
    pairs = decisions.get("claim_proof_pairs", [])
    supported = [c for c in pairs if c.get("status") == "supported"]
    unsupported = [c for c in pairs if c.get("status") != "supported"]
    total = len(pairs) or 1
    return {"supported": len(supported), "unsupported": len(unsupported), "total": len(pairs),
            "supported_pct": round(100 * len(supported) / total),
            "examples": [{"creative": c["creative"], "claim": c["claim"]} for c in unsupported[:3]]}


def matrix(decisions, syn, limit=14):
    """2x2: market prevalence (x) against whether the brand uses it (y), one dot per parameter."""
    rows = _rows(decisions)
    named = set()
    for values in syn.get("decision_summary", {}).values():
        for text in values:
            named.update(PARAM_ID.findall(text))
    by_param = OrderedDict()
    for r in rows:
        m = r["market"]
        if m["of"] == 0:
            continue
        best = by_param.get(r["parameter"])
        if not best or m["n"] > best["market"]["n"]:
            by_param[r["parameter"]] = r
    ordered = sorted(by_param.values(),
                     key=lambda r: (r["parameter"] not in named, -r["market"]["n"] / r["market"]["of"], r["parameter"]))
    points = []
    for r in ordered[:limit]:
        m = r["market"]
        points.append({"label": r["parameter"], "x": round(m["n"] / m["of"], 3),
                       "y": 1 if r["brand"]["n"] > 0 else 0,
                       "color": CLASS_COLOR[r["evidence_class"]],
                       "n": m["n"], "of": m["of"], "class": r["evidence_class"],
                       "class_label": CLASS_LABEL[r["evidence_class"]]})
    return {"points": points, "named": sorted(named), "total": len(by_param)}


def coverage(recs):
    """Idea coverage: stage x format grid, role mix."""
    stages = [s for s in STAGES if any(r.get("stage") == s for r in recs)]
    formats = []
    for r in recs:
        f = (r.get("format") or "").strip()
        if f and f not in formats:
            formats.append(f)
    cells = {(r.get("stage"), (r.get("format") or "").strip()): [] for r in recs}
    for i, r in enumerate(recs, 1):
        cells.setdefault((r.get("stage"), (r.get("format") or "").strip()), []).append(i)
    grid = [{"stage": s, "cells": [{"format": f, "ideas": cells.get((s, f), [])} for f in formats]} for s in stages]
    roles = Counter(r.get("role") for r in recs)
    return {"stages": stages, "formats": formats, "grid": grid,
            "roles": [{"role": k, "n": roles[k]} for k in ("hero", "hub", "hygiene") if roles.get(k)],
            "n": len(recs)}
