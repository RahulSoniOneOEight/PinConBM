"""Shared, deterministic rules for the report-track migration.

The new seven-section reports are specified in docs/report/. The current renderer
still implements the old ten-section benchmark. Until a new renderer is shipped,
explicitly tracked runs must fail closed rather than silently produce the wrong
client deliverable. Runs without ``brief.mode`` remain legacy-compatible.
"""

import json
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent.parent
TRACKS = frozenset(("benchmark", "partial", "launch"))


def confidence(creative_count, competitor_count):
    """Confidence is based only on competitor creatives and distinct competitors."""
    if creative_count < 0 or competitor_count < 0:
        raise ValueError("sample sizes cannot be negative")
    if creative_count >= 15 and competitor_count >= 3:
        return "high"
    if creative_count >= 5 and competitor_count >= 2:
        return "medium"
    return "low"


def decisions_unlocked(mode, creative_count, competitor_count):
    """Launch needs more market evidence than benchmark/partial."""
    if mode not in TRACKS:
        raise ValueError(f"unknown report track: {mode!r}")
    if creative_count < 0 or competitor_count < 0:
        raise ValueError("sample sizes cannot be negative")
    threshold, brands = (9, 3) if mode == "launch" else (5, 2)
    return creative_count >= threshold and competitor_count >= brands


def applicable_parameters(formats):
    """Return the parameter IDs applicable to at least one collected ad format."""
    formats = set(formats)
    if formats - {"Image", "Carousel", "Video"}:
        raise ValueError(f"unknown formats: {sorted(formats - {'Image', 'Carousel', 'Video'})}")
    params = json.loads((ROOT / "knowledge" / "parameters.json").read_text(encoding="utf-8"))
    if not formats:
        return frozenset()
    has_video = "Video" in formats
    return frozenset(
        p["id"] for p in params
        if p["applies_to"] == "Both"
        or (p["applies_to"] == "Video" and has_video)
        or (p["applies_to"] == "Image" and bool(formats - {"Video"}))
    )


def suggested_track(paid_in_window, organic_in_window, other_material, pack_or_logo_only=False):
    """Suggest a track only when the evidence is sufficient to distinguish it.

    ``other_material`` means a draft, old creative (at most 12 months old), or
    product site page. A pack or logo alone fits both B and C in REPORT_TRACKS;
    ask the client rather than guess in that case.
    """
    if min(paid_in_window, organic_in_window) < 0:
        raise ValueError("creative counts cannot be negative")
    if paid_in_window >= 1 or organic_in_window >= 3:
        return "benchmark"
    if paid_in_window or organic_in_window or other_material:
        return "partial"
    return None if pack_or_logo_only else "launch"


def scope_decision(brief):
    """Choose a track from dated, product-specific brand evidence.

    Returns (mode or None, reason). None means pack/logo-only evidence needs a
    human choice. This is a classification of *recorded* sources, not a claim
    that a web search was exhaustive.
    """
    as_of = date.fromisoformat(brief["scope_date"])
    days = brief["time_window_days"]
    if days < 1:
        raise ValueError("time_window_days must be positive")
    if not brief.get("scope_sources"):
        raise ValueError("record at least one source checked before choosing a track")
    for source in brief["scope_sources"]:
        if urlparse(source).scheme not in ("http", "https"):
            raise ValueError("scope_sources must contain public page URLs")
    start = as_of - timedelta(days=days - 1)
    year_start = as_of - timedelta(days=365)
    paid, organic, partial = set(), set(), set()
    pack_only = False
    for item in brief.get("scope_evidence", []):
        kind = item["kind"]
        url = item["source_url"]
        if urlparse(url).scheme not in ("http", "https"):
            raise ValueError("each material item needs a public source URL")
        published = date.fromisoformat(item["published"]) if item.get("published") else None
        if published and published > as_of:
            raise ValueError(f"future publication date: {url}")
        match = item["product_match"] == "this_product"
        if kind in ("pack_shot", "logo"):
            pack_only = True
        elif kind in ("draft", "site_page"):
            partial.add(url)
        elif kind in ("paid_ad", "organic_post", "old_creative"):
            if not published and not (kind == "paid_ad" and item.get("active") is True):
                raise ValueError(f"publication date or verified active ad required: {url}")
            in_window = published is not None and start <= published <= as_of
            if kind == "paid_ad" and match and (in_window or item.get("active") is True):
                paid.add(url)
            elif kind == "organic_post" and match and in_window:
                organic.add(url)
            elif (published and year_start <= published <= as_of) or item.get("active") is True:
                partial.add(url)
        else:
            raise ValueError(f"unknown brand material: {kind!r}")
    mode = suggested_track(len(paid), len(organic), bool(partial), pack_only)
    reason = (f"{len(paid)} product paid ads and {len(organic)} product organic posts "
              f"in the {days}-day window; {len(partial)} other eligible material items. "
              f"Checked {len(brief['scope_sources'])} source pages on {as_of.isoformat()}.")
    return mode, reason


def track_issues(brief):
    """Validate a saved track against the recorded evidence, not just its schema."""
    if "mode" not in brief:
        return []
    try:
        inferred, _ = scope_decision(brief)
    except (KeyError, ValueError, TypeError) as exc:
        return [f"track evidence cannot be checked: {exc}"]
    mode = brief["mode"]
    if inferred is None:
        if mode not in ("partial", "launch") or brief.get("mode_selected_by_user") is not True:
            return ["pack/logo-only evidence requires the client's partial/launch choice"]
    elif mode != inferred:
        return [f"saved mode {mode!r} conflicts with sourced evidence ({inferred})"]
    return []


def require_implemented_track(run):
    """Reject new-format runs before old report tools write misleading HTML."""
    brief = json.loads((Path(run) / "brief.json").read_text(encoding="utf-8"))
    if "mode" in brief:
        mode = brief["mode"]
        if mode not in TRACKS:
            raise ValueError(f"unknown report track: {mode!r}")
        raise RuntimeError(
            f"{mode} report is not implemented by the legacy renderer; "
            "docs/report/REPORT_SPEC.md requires seven sections, track-specific "
            "content and the three-tab activity/90-day workbook. No report was written."
        )


def glossary_issues(path=None):
    """Validate glossary structure and the report spec's 25-word meaning cap."""
    path = Path(path) if path else ROOT / "knowledge" / "glossary.json"
    obj = json.loads(path.read_text(encoding="utf-8"))
    issues, seen = [], set()
    for i, entry in enumerate(obj["terms"], 1):
        term, meaning = entry.get("term", ""), entry.get("meaning", "")
        if not term or not meaning:
            issues.append(f"entry {i}: term and meaning are required")
        if term.casefold() in seen:
            issues.append(f"duplicate term: {term}")
        seen.add(term.casefold())
        if len(meaning.split()) > 25:
            issues.append(f"{term}: meaning exceeds 25 words")
    return issues
