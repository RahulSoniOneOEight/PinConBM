"""Parse and validate option values against a parameter's option list.

The codebook allows one option per dimension or list, joined by " + ". Older
worked examples also use ";" and " / ", and option names themselves can contain
" / " (for example "Pastel / muted"), so a blind split is wrong. Parse against
the parameter's option list with longest-match segmentation instead.

Used by validate.py, stats.py, check_compare.py and evaluation/compare.py.
"""
import re

# Parameters allowed to hold more than one option (joined by " + ").
MULTI = {
    "B05", "B07", "B14", "B16", "B18", "B20", "B21", "B22",
    "B23", "B24", "S04", "S07", "S10", "S11", "S17", "S18", "S19", "S24",
}

# At most one option from each group: these cover independent dimensions.
EXCLUSIVE_GROUPS = {
    "B23": [
        {"Specific verb (Shop now, Book demo)", "Generic (Learn more)", "Soft / implied", "None"},
        {"In-image button", "Text only", "End card", "Spoken", "Platform button only"},
    ],
    "B24": [
        {"Casual", "Formal", "Humorous", "Urgent", "Calm", "Energetic"},
        {"Within limit", "Truncated"},
    ],
    "S07": [
        {"Bright / saturated", "Pastel / muted", "Dark / moody", "Monochrome", "High contrast"},
        {"1–2 colours", "3–4 colours", "5+ colours"},
    ],
    "S10": [
        {"1 font", "2 fonts", "3+ fonts"},
        {"Clear hierarchy", "Weak", "Flat"},
        {"Legible on mobile", "Borderline", "Too small"},
    ],
    "S17": [
        {"No people", "Hands only", "Face visible", "Multiple people"},
        {"Gaze at camera", "Gaze at product"},
        {"Positive", "Neutral", "Negative"},
    ],
    "S18": [
        {"Top-left", "Top-centre", "Top-right", "Centre", "Bottom", "On product", "Persistent watermark"},
        {"Dominant", "Moderate", "Subtle"},
    ],
    "S19": [
        {"1:1", "4:5", "9:16", "16:9", "1.91:1"},
        {"Native", "Cropped / letterboxed"},
    ],
}

# Options that cannot coexist with any other option.
ALONE = {
    "B07": {"Not shown"},
    "B14": {"No offer"},
    "B16": {"None"},
    "B18": {"No claims"},
    "B22": {"Not shown"},
    "S04": {"Not shown"},
    "S11": {"None"},
    "S17": {"No people"},
    "S18": {"Absent"},
    "S24": {"No audio"},
}

SEP = re.compile(r"\s*(?:\+|;|/)\s*")
DIGIT_DASH = re.compile(r"(?<=\d)-(?=\d)")


def _norm(text):
    return DIGIT_DASH.sub("–", str(text).strip())


def parse_options(text, options):
    """Return the exact options in text, or None if it is not fully segmented."""
    if text is None:
        return None
    raw = _norm(text)
    if not raw:
        return None
    if raw in options:
        return [raw]
    ordered = sorted(options, key=len, reverse=True)
    out, rest = [], raw
    while rest:
        rest = rest.lstrip()
        if not rest:
            break
        m = SEP.match(rest)
        if m:
            rest = rest[m.end():]
            continue
        hit = next((o for o in ordered if rest.startswith(o)), None)
        if not hit:
            return None
        out.append(hit)
        rest = rest[len(hit):]
    return out or None


def split_options(text, options):
    """Return parsed options, or [text] when it cannot be parsed so callers can flag it."""
    parsed = parse_options(text, options)
    if parsed:
        return parsed
    text = "" if text is None else str(text).strip()
    return [text] if text else []


def combination_errors(pid, opts):
    """Return errors for combinations the codebook forbids."""
    errs = []
    opts = list(dict.fromkeys(opts))
    alone = ALONE.get(pid, set()) & set(opts)
    if alone and len(opts) > 1:
        errs.append(f"{pid}: {sorted(alone)} cannot be combined with other options")
    for group in EXCLUSIVE_GROUPS.get(pid, []):
        hits = [o for o in opts if o in group]
        if len(hits) > 1:
            errs.append(f"{pid}: choose one of {sorted(group)}, got {hits}")
    if pid == "B07" and len(opts) > 1 and set(opts) != {"Hero", "In use / demo"}:
        errs.append("B07: only 'Hero + In use / demo' may be combined")
    return errs
