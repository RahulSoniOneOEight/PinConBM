"""Shared option-level decision gates for review and report evidence."""
import json
import re
from pathlib import Path

PARAMS = {p["id"]: p for p in json.loads(
    (Path(__file__).resolve().parent.parent / "knowledge" / "parameters.json").read_text(encoding="utf-8"))}
PARAM_ID = re.compile(r"\b([BS][0-9]{2})\b")

# Only risks expressible by a single option belong here.
# "Claim with asterisk and T&C" does not say whether the terms are readable:
# readability belongs in synthesis.risk_observations, never in this option gate.
RISK_OPTIONS = {
    "B18": {"Superlative claim"},
    "B17": {"Implied", "Category-generic"},
    "S06": {"Absent", "Off-brand"},
}
for _pid, _options in RISK_OPTIONS.items():
    if not _options <= set(PARAMS[_pid]["options"]):
        raise ValueError(f"Risk options for {_pid} differ from knowledge/parameters.json")


def passes(kind, row):
    brand = row.get("brand", {})
    classification = row.get("evidence_class")
    if kind == "double_down":
        return brand.get("n", 0) > 0 and classification in ("table_stakes", "differentiator")
    if kind == "fix":
        return classification == "table_stakes" and row.get("brand_gap", 0) > 0
    if kind == "test":
        return classification in ("white_space", "differentiator")
    if kind == "stop":
        return brand.get("n", 0) > 0 and (
            row.get("option") in RISK_OPTIONS.get(row.get("parameter"), set())
            or bool(row.get("risk_evidence")))
    return False


def contextual_risk(pid, option, findings):
    """Risks that require a creative's proof reading as well as its option."""
    b16 = findings.get("B16", {})
    b05 = findings.get("B05", {})
    has_b16 = b16.get("visible") and b16.get("option") not in (None, "None")
    if pid == "S11" and option == "Record / award badge":
        return not has_b16
    # An asterisk does not establish that its terms are readable. Readability is
    # recorded separately in synthesis.risk_observations, never inferred here.
    if pid == "B18" and option != "No claims" and "Claim with asterisk" not in option:
        return not has_b16 and "Proof point" not in (b05.get("option") or "").split(" + ")
    return False


def rows_for_sentence(sentence, rows):
    """Restrict named parameters to explicitly named option labels, if any."""
    for pid in dict.fromkeys(PARAM_ID.findall(sentence)):
        options = [r for r in rows if r.get("parameter") == pid]
        named = [r for r in options if re.search(
            r"(?<!\w)" + re.escape(r.get("option", "")) + r"(?!\w)", sentence, re.I)]
        yield pid, named if named else options
