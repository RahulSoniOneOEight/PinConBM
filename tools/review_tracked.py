"""Review validation for explicitly tracked runs.

    python tools/review_tracked.py runs/<brand>-<date> [--write]

Prints every problem and, with --write, saves review.json. This checks the
three-track contract; it never turns a legacy ten-section report into a pass.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tracked_run import SCORED_KINDS, is_tracked, load
from validate import schema_errors

ROOT = Path(__file__).resolve().parent.parent
PARAMS = {p["id"]: p for p in json.loads((ROOT / "knowledge/parameters.json").read_text(encoding="utf-8"))}
VANITY = re.compile(r"\b(views?|likes?|followers?|reach|impressions?|engagement|days running|versions)\b", re.I)
BRAND_SCORE = re.compile(r"\b(ahead|behind|parity|your ad|brand score)\b", re.I)


def numbers(content, stats, issues):
    """Every stated stat must match stats.json exactly."""
    def walk(obj, where):
        if isinstance(obj, dict):
            if "stats" in obj and isinstance(obj["stats"], list):
                pid = obj.get("parameter")
                for s in obj["stats"]:
                    actual = stats.get("parameters", {}).get(pid, {}).get(s.get("group"), {})
                    n = len(actual.get("options", {}).get(s.get("option"), []))
                    if (s.get("n"), s.get("of")) != (n, actual.get("of")):
                        issues.append(f"{where} {pid}: {s.get('option')} {s.get('n')} of {s.get('of')}, "
                                      f"stats.json says {n} of {actual.get('of')}")
            for k, v in obj.items():
                walk(v, f"{where}.{k}" if where else k)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, f"{where}[{i}]")
    walk(content, "")


def box_gate_issues(content, decisions, mode):
    issues = []
    rows = decisions.get("parameter_decisions", [])
    expected = ({"must_have", "ownable", "launch_test", "avoid"} if mode == "launch" else
                {"double_down", "fix", "test", "stop"} | ({"before_you_advertise"} if mode == "partial" else set()))
    used = {b["key"] for b in content["actions"]["boxes"]}
    missing = expected - used
    if missing:
        issues.append(f"decision boxes missing: {', '.join(sorted(missing))}")
    for box in content["actions"]["boxes"]:
        key = box["key"]
        if key == "before_you_advertise":
            continue
        for item in box["items"]:
            pid = item.get("parameter")
            if not pid:
                issues.append(f"{key} item {item['text']!r} names no parameter")
                continue
            for row in [r for r in rows if r["parameter"] == pid]:
                if key == "double_down" and row["evidence_class"] in ("table_stakes", "differentiator") and row["brand"]["n"] > 0:
                    break
                if key == "fix" and row["evidence_class"] == "table_stakes" and row["brand_gap"] > 0:
                    break
                if key == "test" and row["evidence_class"] in ("white_space", "differentiator"):
                    break
                if key == "stop" and row["brand"]["n"] > 0:
                    break
                if key == "must_have" and row["evidence_class"] == "market_standard":
                    break
                if key == "ownable" and row["evidence_class"] == "rare":
                    break
                if key == "avoid" and row["market"]["n"] > 0:
                    break
            else:
                issues.append(f"{key} item {item['text']!r}: {pid} does not pass the {key} gate")
    return issues


def writing_issues(content):
    banned = re.compile(r"\b(powerful|seamless|game-changer|unlock|robust|synergy|cutting-edge|best-in-class|holistic|delve|landscape|journey)\b", re.I)
    vague = re.compile(r"\b(most|many|majority|the market)\b", re.I)
    issues = []
    def walk(obj, where):
        if isinstance(obj, str):
            last = where.split(".")[-1]
            if last in {"badge", "icon", "creative", "parameter", "option", "fmt"}:
                return
            if where.startswith("actions.boxes") and last in {"title", "meaning", "key"}:
                return
            for sentence in re.split(r"(?<=[.!?])\s+", obj):
                if len(sentence.split()) > 25:
                    issues.append(f"{where}: sentence over 25 words")
                    break
            hit = banned.search(obj)
            if hit:
                issues.append(f"{where}: banned word {hit.group(0)!r}")
            if vague.search(obj) and not re.search(r"\d", obj):
                issues.append(f"{where}: vague quantity without a count")
        elif isinstance(obj, dict):
            for k, v in obj.items():
                if k not in {"stats", "logos", "thumbnails", "why_selected", "hooks", "story"}:
                    walk(v, f"{where}.{k}" if where else k)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, f"{where}[{i}]")
    walk(content, "")
    return issues


def workbook_issues(run):
    """The tracked workbook must be the three-tab report, not the legacy calendar."""
    path = Path(run) / "activity_calendar.xlsx"
    if not path.exists():
        return ["activity_calendar.xlsx missing"]
    try:
        from openpyxl import load_workbook
        book = load_workbook(path, data_only=True)
    except Exception as exc:  # noqa: BLE001 - a corrupt workbook is a review issue
        return [f"activity_calendar.xlsx cannot be opened: {exc}"]
    issues = []
    expected = ["Summary", "Past Activity Calendar", "90-Day Plan"]
    if book.sheetnames != expected:
        issues.append(f"activity_calendar.xlsx sheets are {book.sheetnames}, expected {expected}")
        return issues
    summary = book["Summary"]
    calendar = book["Past Activity Calendar"]
    plan = book["90-Day Plan"]

    def text_of(sheet):
        return " ".join(str(c.value or "") for row in sheet.iter_rows() for c in row)

    summary_text = text_of(summary)
    calendar_text = text_of(calendar)
    plan_text = text_of(plan)
    brand = load(run, "brief.json").get("brand", "")
    if brand and brand not in summary_text:
        issues.append(f"Summary does not name the brand {brand!r}")
    for needle in ("Brand snapshot", "Category benchmark", "Tabs and how to read them"):
        if needle not in summary_text:
            issues.append(f"Summary missing {needle!r}")
    for needle in ("Focus — weekly activity", "Monthly view", "Creative focus"):
        if needle not in calendar_text:
            issues.append(f"Past Activity Calendar missing {needle!r}")
    for needle in ("Plan on a page", "13-week sprint", "Creative component library",
                   "Measurement scorecard", "Trigger watch"):
        if needle not in plan_text:
            issues.append(f"90-Day Plan missing {needle!r}")
    module_ids = {str(row[0] or "").strip() for row in plan.iter_rows(values_only=True)
                  if re.fullmatch(r"M\d+", str(row[0] or "").strip())}
    sprint_rows = 0
    for row in plan.iter_rows(values_only=True):
        if row and re.fullmatch(r"W\d{1,2}", str(row[0] or "").strip()):
            sprint_rows += 1
            for mid in re.findall(r"M\d+", str(row[3] or "")):
                if mid not in module_ids:
                    issues.append(f"90-Day Plan week {str(row[0]).strip()} uses {mid}, "
                                  "which has no module-library row")
    if sprint_rows < 8:
        issues.append(f"90-Day Plan has {sprint_rows} week rows, expected at least 8")
    for placeholder in ("[hero SKU]", "[brand site]", "TODO", "TBD"):
        if placeholder in plan_text or placeholder in summary_text:
            issues.append(f"workbook still contains placeholder {placeholder!r}")
    return issues


def check(run):
    run = Path(run)
    issues = []
    if not is_tracked(run):
        return ["not a tracked run; use tools/review.py for legacy reports"]
    brief, comps, stats = load(run, "brief.json"), load(run, "competitors.json"), load(run, "stats.json")
    content = load(run, "report_content.json")
    creatives = {c["id"]: c for c in load(run, "creatives.json")["creatives"]}
    mode, brand = brief["mode"], comps["brand"]["name"]
    issues += [f"report_content.json: {e}" for e in schema_errors(content, "tracked_report")]
    if content.get("mode") != mode:
        issues.append(f"report_content mode {content.get('mode')!r} does not match brief {mode!r}")

    ids = {cid for cid, c in creatives.items() if c.get("kind") in SCORED_KINDS}
    minimum = {"benchmark": 1, "partial": 2, "launch": 3}[mode]
    log = (run / "log.md").read_text(encoding="utf-8") if (run / "log.md").exists() else ""
    for c in comps["competitors"]:
        have = len([cid for cid, x in creatives.items()
                    if x["competitor"] == c["name"] and x.get("kind") in SCORED_KINDS])
        if have < minimum and not any(c["name"] in line and "GAP:" in line for line in log.splitlines()):
            issues.append(f"{c['name']}: {have} scored creatives, {mode} needs at least {minimum} and no GAP line")
    analysed = {p.stem for p in (run / "analysis").glob("*.json")}
    for cid in sorted(analysed - ids):
        issues.append(f"{cid} has an analysis but is not ad/organic/draft material")
    # These maps contain every material id (including pack/site) by design.
    excluded = {"brand_material", "pack_check", "logos", "thumbnails", "why_selected", "hooks", "story"}
    scoring_content = {k: v for k, v in content.items() if k not in excluded}
    seen = set(re.findall(r"\bC\d+-\d+\b", json.dumps(scoring_content)))
    for cid in sorted(seen - set(creatives)):
        issues.append(f"unknown creative id {cid}")
    for cid in sorted((seen & set(creatives)) - ids):
        issues.append(f"{cid} is pack/site material and cannot be cited as a scored ad")
    for row in content.get("brand_material", {}).get("rows", []):
        if row["id"] not in creatives:
            issues.append(f"brand material {row['id']!r} is not in creatives.json")
    known_brands = {brand, *(c["name"] for c in comps["competitors"])}
    for row in content.get("pack_check", {}).get("rows", []):
        if row["name"] not in known_brands:
            issues.append(f"pack check name {row['name']!r} is not in competitors.json")

    if mode == "launch":
        if any(cid.startswith("C0-") for cid in creatives):
            issues.append("launch has brand ad baseline creatives")
        if content.get("scorecard"):
            issues.append("launch must not include a brand scorecard")
        hits = sorted({m.group(0).lower() for m in BRAND_SCORE.finditer(json.dumps(content))})
        if hits:
            issues.append(f"launch content uses brand-score words: {', '.join(hits)}")
        proofs = [p.casefold() for p in brief.get("plan", {}).get("proof", [])]
        for idea in content["ideas"]["items"]:
            proof = idea.get("proof", "")
            if not proof:
                issues.append(f"launch idea {idea['title']!r} has no proof or proof need")
            elif not proof.casefold().startswith("proof needed") and \
                    not any(p in proof.casefold() for p in proofs):
                issues.append(f"launch idea {idea['title']!r} names a proof not in plan.proof")
        for box in content["actions"]["boxes"]:
            if box["key"] != "ownable":
                continue
            for item in box["items"]:
                proof = item.get("proof", "")
                if not proof or (not proof.casefold().startswith("proof needed")
                                 and not any(p in proof.casefold() for p in proofs)):
                    issues.append(f"ownable space {item['text']!r} has no proof from plan.proof")
    if mode in ("partial", "launch") and not content.get("plan_card"):
        issues.append(f"{mode} report has no plan card from brief.json")
    if mode == "partial":
        boxes = {b["key"] for b in content["actions"]["boxes"]}
        if "before_you_advertise" not in boxes:
            issues.append("partial report has no Before you advertise box")
        if not any(b["key"] == "before_you_advertise" and b["items"] for b in content["actions"]["boxes"]):
            issues.append("partial Before you advertise box is empty")
        if not content.get("brand_material", {}).get("rows"):
            issues.append("partial report does not list the brand material it compared")
    if mode == "launch" and not content.get("market_standards", {}).get("rows"):
        issues.append("launch report has no market standards table")
    map_data = content.get("positioning_map")
    if not map_data:
        if mode in ("benchmark", "partial"):
            issues.append(f"{mode} report has no positioning map")
    else:
        names = [p["brand"] for p in map_data["points"]]
        if len(names) != len(set(names)):
            issues.append("positioning map has duplicate brands")
        planned = [p for p in map_data["points"] if p.get("planned")]
        if mode == "launch":
            if len(planned) != 1 or planned[0]["brand"] != brand:
                issues.append("launch positioning map needs exactly the brand's planned dot")
        elif planned:
            issues.append("benchmark/partial positioning map must not use a planned dot")
    if mode in ("benchmark", "partial"):
        for row in content.get("scorecard", {}).get("rows", []):
            if row["status"] == "behind":
                brand_group = stats.get("parameters", {}).get(row["parameter"], {}).get("brand", {})
                if not brand_group.get("of"):
                    issues.append(f"{row['parameter']}: marked behind with no brand material; use not_covered")
        if not content.get("scorecard", {}).get("rows"):
            issues.append("benchmark/partial report has no scorecard rows")

    numbers(content, stats, issues)
    decisions = load(run, "decisions.json") if (run / "decisions.json").exists() else {}
    if (run / "recommendations.json").exists():
        recs = load(run, "recommendations.json")
        if recs.get("mode") != mode:
            issues.append(f"recommendations.json mode {recs.get('mode')!r} does not match brief {mode!r}")
        rec_items = recs.get("recommendations", [])
        report_items = content["ideas"]["items"]
        if len(rec_items) != len(report_items):
            issues.append(f"report has {len(report_items)} ideas but recommendations.json has {len(rec_items)}")
        for i, (rec, rep) in enumerate(zip(rec_items, report_items), 1):
            if rec.get("title") != rep.get("title"):
                issues.append(f"idea {i}: report title {rep.get('title')!r} does not match recommendations {rec.get('title')!r}")
    else:
        issues.append("recommendations.json missing")
    if (run / "synthesis.json").exists():
        syn = load(run, "synthesis.json")
        if syn.get("mode") != mode:
            issues.append(f"synthesis.json mode {syn.get('mode')!r} does not match brief {mode!r}")
        if syn.get("confidence") != stats.get("confidence"):
            issues.append("synthesis confidence does not match stats.json")
        source_tests = syn.get("test_candidates", [])
        report_tests = content.get("actions", {}).get("tests", [])
        if len(source_tests) != len(report_tests):
            issues.append(f"report has {len(report_tests)} tests but synthesis.json has {len(source_tests)}")
        for i, (source, copied) in enumerate(zip(source_tests, report_tests), 1):
            for key in ("class", "hypothesis"):
                if copied.get(key) != source.get(key):
                    issues.append(f"test {i}: {key} differs from synthesis.json")
    else:
        issues.append("synthesis.json missing")
    from tracked_run import pilot_mode
    if pilot_mode(run) and any(b["items"] for b in content["actions"]["boxes"]):
        issues.append("pilot run has decision items; locked boxes must be empty until the threshold")
    issues += box_gate_issues(content, decisions, mode)
    issues += writing_issues(content)
    for a in content.get("annotations", []):
        if a["creative"] not in ids:
            issues.append(f"annotation cites {a['creative']}, which is not a scored creative")
    by_creative = {}
    for a in content.get("annotations", []):
        by_creative.setdefault(a["creative"], []).append(a)
    for cid, pins in by_creative.items():
        nums = [p["n"] for p in pins]
        if sorted(nums) != list(range(1, len(nums) + 1)):
            issues.append(f"annotations on {cid}: n must be 1..{len(nums)}")
        for i, p in enumerate(pins):
            for q in pins[i + 1:]:
                if abs(p["x"] - q["x"]) < 0.06 and abs(p["y"] - q["y"]) < 0.06:
                    issues.append(f"annotations on {cid}: pins {p['n']} and {q['n']} are closer than 0.06")
    for s in content.get("swatches", []):
        if s["threshold"] not in (3, 4.5):
            issues.append(f"swatch {s['label']!r}: threshold must be 3 or 4.5")
        if not (0 < s["ratio"] < 22):
            issues.append(f"swatch {s['label']!r}: implausible contrast ratio")
    for card in content.get("actions", {}).get("tests", []):
        if card.get("variant_a") == card.get("variant_b"):
            issues.append(f"test {card.get('hypothesis')!r}: A and B are identical")
        if VANITY.search(card.get("metric", "")):
            issues.append(f"test {card.get('hypothesis')!r}: metric is a public signal, not first-party")
        if not card.get("guardrail"):
            issues.append(f"test {card.get('hypothesis')!r}: no guardrail")
    if mode == "launch" and len(content["ideas"]["items"]) < 4:
        issues.append("launch plan needs at least 4 ideas")
    if mode == "launch" and not content["ideas"].get("weeks"):
        issues.append("launch plan needs the 13-week plan")

    # Drafts and material kinds must be visible, not presented as live ads
    if mode == "partial" and (run / "report_detailed.html").exists():
        detailed = (run / "report_detailed.html").read_text(encoding="utf-8")
        for cid, c in creatives.items():
            if c.get("kind") != "draft":
                continue
            start = detailed.find(f'id="c-{cid}"')
            end = detailed.find('id="c-', start + 1) if start >= 0 else -1
            section = detailed[start:end if end >= 0 else len(detailed)] if start >= 0 else ""
            if "Draft, not yet live" not in section:
                issues.append(f"{cid}: draft is not labelled in its detailed report note")

    # Outputs, freshness and calendar
    required = ["report_summary.html", "report_detailed.html", "report_content.json", "activity_calendar.xlsx"]
    for name in required:
        if not (run / name).exists():
            issues.append(f"{name} missing")
    issues += workbook_issues(run)
    if (run / "report_content.json").exists():
        newest = (run / "report_content.json").stat().st_mtime
        for name in ("report_summary.html", "report_detailed.html"):
            if (run / name).exists() and (run / name).stat().st_mtime < newest:
                issues.append(f"{name} is older than report_content.json; render again")
    roster = run / "roster.json"
    if not roster.exists():
        issues.append("roster.json missing: full activity was not recorded")
    else:
        from calendar_build import checked_roster
        try:
            checked_roster(run)
        except (KeyError, ValueError) as exc:
            issues.append(f"roster.json: {exc}")

    html = (run / "report_detailed.html").read_text(encoding="utf-8") if (run / "report_detailed.html").exists() else ""
    for num in ("01", "02", "03", "04", "05", "06", "07"):
        if f">{num}<" not in html:
            issues.append(f"report_detailed.html missing section {num}")
    if "Appendix A" not in html and "Creative-by-creative notes" not in html:
        issues.append("report_detailed.html missing Appendix A")
    if "Glossary" not in html:
        issues.append("report_detailed.html missing the glossary")

    # Sourced counts and quotes in findings
    if len(content["findings"]["items"]) < 3:
        issues.append("fewer than 3 findings")
    for item in content["findings"]["items"]:
        if item["highlight"] not in item["key_line"]:
            issues.append(f"finding {item['headline']!r}: highlight not in key line")
        for cid in item["creatives"]:
            if cid not in creatives:
                issues.append(f"finding {item['headline']!r}: unknown creative {cid}")

    return list(dict.fromkeys(issues))


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    run = Path(sys.argv[1]).resolve()
    issues = check(run)
    for i in issues:
        print("ISSUE", i)
    print(f"{len(issues)} issues")
    if len(sys.argv) == 3 and sys.argv[2] == "--write":
        if issues:
            sys.exit("review.json not written: fix the issues first")
        manual_path = run / "review_manual.json"
        if not manual_path.exists():
            sys.exit("review.json not written: add review_manual.json with the manual checks")
        try:
            manual = json.loads(manual_path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            sys.exit(f"review.json not written: review_manual.json is not valid JSON ({exc})")
        if not isinstance(manual, list) or not manual:
            sys.exit("review.json not written: review_manual.json must list the checks")
        open_checks = [m for m in manual if m.get("result") == "open"]
        if open_checks:
            sys.exit("review.json not written: manual checks are still open: "
                     + ", ".join(m.get("check", "?") for m in open_checks))
        from datetime import datetime
        review = {"passed": True, "checked_at": datetime.now().isoformat(timespec="minutes"),
                  "auto_issues": [], "manual_checks": manual}
        (run / "review.json").write_text(json.dumps(review, indent=1) + "\n", encoding="utf-8")
        print("review.json written")
    sys.exit(1 if issues else 0)


if __name__ == "__main__":
    main()
