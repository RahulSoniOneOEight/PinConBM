"""Shared, deterministic rules for explicitly tracked (three-track) runs.

The legacy tools in this repo still implement the ten-section benchmark report.
These helpers let the new path collect and validate a run without changing
legacy behaviour: a brief without ``mode`` never enters this module.

A tracked run may finish scope (steps 1-2). Collection and analysis after that
must use the tracked contracts; the report pipeline refuses to write legacy
HTML for it.
"""

import json
from pathlib import Path

from report_contract import TRACKS, applicable_parameters, confidence, decisions_unlocked

# Only these kinds are live ads/posts and eligible for the 54 ad parameters.
SCORED_KINDS = frozenset(("ad", "organic", "draft"))


def load(run, name):
    return json.loads((Path(run) / name).read_text(encoding="utf-8"))


def mode_of(run):
    brief = load(run, "brief.json")
    return brief.get("mode")


def is_tracked(run):
    return mode_of(run) in TRACKS


def expected_brand_count(run, brief):
    """Required C0 creatives. Partial C0 is optional; launch has none."""
    mode = brief.get("mode")
    if mode == "launch" or mode == "partial":
        return 0
    return int(brief.get("brand_creatives") or 5)


def scoreable(creative):
    """A live ad, organic post or clearly labelled draft; not a pack/site page."""
    return creative.get("kind") in SCORED_KINDS


def tracked_issues(run):
    """Validate a tracked run shape before collection or analysis.

    These checks never claim evidence exists: they check that the files say
    what the track requires and that missing material is described as missing.
    """
    run = Path(run)
    brief = load(run, "brief.json")
    mode = brief.get("mode")
    if mode not in TRACKS:
        return []  # legacy run: the legacy validators apply
    issues = []
    if not brief.get("mode_reason"):
        issues.append("tracked brief has no mode_reason")
    if mode == "launch" and brief.get("brand_creatives", 0):
        issues.append("launch has no brand ad baseline; set brand_creatives to 0 or remove it")
    try:
        comp = load(run, "competitors.json")
    except FileNotFoundError:
        return issues
    if not comp.get("approved_by_user"):
        issues.append("competitors.json is waiting for user approval")
    if mode == "launch" and len(comp.get("competitors", [])) < 3:
        issues.append("launch requires at least 3 approved competitors")
    try:
        creatives = load(run, "creatives.json")["creatives"]
    except FileNotFoundError:
        return issues
    ids = {c["id"] for c in creatives}
    if len(ids) != len(creatives):
        issues.append("creatives.json has duplicate ids")
    brand = comp["brand"]["name"]
    approved = {brand, *(x["name"] for x in comp.get("competitors", []))}
    for c in creatives:
        if c.get("competitor") not in approved:
            issues.append(f"{c.get('id')}: competitor {c.get('competitor')!r} is not approved")
        if not c.get("kind"):
            issues.append(f"{c.get('id')}: missing kind")
        if mode == "launch" and c.get("id", "").startswith("C0-"):
            issues.append(f"{c['id']}: launch has no brand ad baseline")
        if c.get("competitor") == brand and c.get("kind") in ("ad", "organic") and not c["id"].startswith("C0-"):
            issues.append(f"{c['id']}: brand creative must use a C0 id")
    brand_items = [c for c in creatives if c.get("competitor") == brand]
    if mode == "benchmark" and not (
        any(c.get("kind") == "ad" for c in brand_items)
        or sum(c.get("kind") == "organic" for c in brand_items) >= 3
    ):
        issues.append("benchmark needs at least one brand paid ad or three brand organic posts")
    if mode == "partial" and not brand_items and not comp["brand"].get("pack_assets"):
        issues.append("partial needs some brand material; none is recorded")
    return issues


def applicability(run):
    """Return (formats, parameter ids) for the scoreable creatives in a run."""
    creatives = load(run, "creatives.json")["creatives"]
    formats = {c["format"] for c in creatives if scoreable(c)}
    return formats, applicable_parameters(formats)


def pilot_mode(run):
    """True when the market sample is below this track's decision threshold."""
    comp = load(run, "competitors.json")
    brand = comp["brand"]["name"]
    creatives = load(run, "creatives.json")["creatives"]
    market = [c for c in creatives if c.get("competitor") != brand and c.get("kind") in SCORED_KINDS]
    mode = load(run, "brief.json")["mode"]
    return not decisions_unlocked(mode, len(market), len({c["competitor"] for c in market}))


def tracked_confidence(run):
    """Confidence from competitor creatives only, never the brand baseline."""
    comp = load(run, "competitors.json")
    brand = comp["brand"]["name"]
    creatives = load(run, "creatives.json")["creatives"]
    market = [c for c in creatives if c.get("competitor") != brand and scoreable(c)]
    return confidence(len(market), len({c["competitor"] for c in market}))


def assembly_plan(run):
    """Ordered parts the merger must expect: competitors, then optional brand."""
    comp = load(run, "competitors.json")
    brief = load(run, "brief.json")
    numbers = [n for n in range(1, len(comp["competitors"]) + 1)]
    if expected_brand_count(run, brief) or (
        brief.get("mode") == "partial" and (Path(run) / "parts" / "C0.json").exists()
    ):
        numbers.append(0)
    return numbers
