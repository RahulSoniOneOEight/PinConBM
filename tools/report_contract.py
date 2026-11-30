"""Shared, deterministic rules for the report-track migration.

The new seven-section reports are specified in docs/report/. The current renderer
still implements the old ten-section benchmark. Until a new renderer is shipped,
explicitly tracked runs must fail closed rather than silently produce the wrong
client deliverable. Runs without ``brief.mode`` remain legacy-compatible.
"""

import json
from pathlib import Path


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
            "content and an activity calendar. No report was written."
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
