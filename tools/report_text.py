"""Fixed wording shared by the markdown and HTML report renderers.

Both reports lead with decisions and test cards; this caveat keeps the sample from being read
as a brand-building plan (60:40 / 95:5). Keeping it in one place stops the two renderers drifting.
"""
ACTIVATION_CAVEAT = (
    "The sample is chosen for longevity and public engagement, so it leans to activation; "
    "it is not a brand-building plan and says nothing about budget split."
)


def with_caveat(text):
    """Append the caveat once; safe to re-render."""
    text = (text or "").strip()
    if ACTIVATION_CAVEAT in text:
        return text
    return f"{text} {ACTIVATION_CAVEAT}".strip()
