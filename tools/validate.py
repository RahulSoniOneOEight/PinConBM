"""Check a run folder: which steps are done, and whether each output matches its schema and the knowledge.

  python tools/validate.py runs/<brand>-<date>                  whole run
  python tools/validate.py runs/<brand>-<date> <file in run>    one file (workers): parts/C2.json, analysis/parts/C2-3-B.json,
                                                                analysis/C2-3.json, checks/C2-3.json or report_content.json
  python tools/validate.py runs/<brand>-<date> --gates          also run the shared stage gates
  python tools/validate.py --judged <Image|Video>              the parameters a checker answers

Prints one line per step (OK / MISSING / ERROR) and the step to resume from. Exit 1 if any error.
"""
import json, re, sys
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker
from options import MULTI, combination_errors, split_options
from report_contract import track_issues

ROOT = Path(__file__).resolve().parent.parent
PARAMS = {p["id"]: p for p in json.loads((ROOT / "knowledge/parameters.json").read_text(encoding="utf-8"))}
BD = json.loads((ROOT / "knowledge/breakdown.json").read_text(encoding="utf-8"))
SHOTS = set(BD["shots"])
ASSETS = {l["layer"]: set(l["assets"]) for l in BD["layers"]}


def schema_errors(data, name):
    schema = json.loads((ROOT / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))
    v = Draft202012Validator(schema, format_checker=FormatChecker())
    return [f"{'/'.join(map(str, e.path)) or '(root)'}: {e.message}" for e in v.iter_errors(data)]


def applies(p, fmt):
    return p["applies_to"] == "Both" or p["applies_to"] == ("Video" if fmt == "Video" else "Image")


def judged(fmt):
    """Parameters with an option list that apply to this format: the ones the checker re-reads."""
    return sorted(pid for pid, p in PARAMS.items() if p["options"] and applies(p, fmt))


def analysis_errors(a, part=None):
    """Knowledge checks the schema cannot express: IDs, options, shots, layers, assets.
    part = "B" or "S" checks one analyst's half (analysis/parts/<id>-B.json)."""
    errs, fmt = [], a.get("format")
    for pid, f in a.get("findings", {}).items():
        p = PARAMS.get(pid)
        if not p:
            errs.append(f"{pid}: unknown parameter"); continue
        if part and not pid.startswith(part):
            errs.append(f"{pid}: not a {part} parameter (this file is the {part} half)")
        if a.get("version") == 2 and f.get("visible") and not f.get("evidence"):
            errs.append(f"{pid}: visible finding without evidence (say where it was seen)")
        if (p["applies_to"] == "Video" and fmt != "Video") or (p["applies_to"] == "Image" and fmt == "Video"):
            errs.append(f"{pid}: applies to {p['applies_to']}, creative is {fmt}")
        if f.get("visible") and p["options"]:
            if not f.get("option"):
                errs.append(f"{pid}: visible finding needs an option (or set visible:false)")
            else:
                opts = split_options(f["option"], p["options"])
                bad = [o for o in opts if o not in p["options"]]
                if bad:
                    errs.append(f"{pid}: option not in list: {bad}")
                elif len(opts) > 1:
                    if pid not in MULTI:
                        errs.append(f"{pid}: one option only (multiple options are for {', '.join(sorted(MULTI))})")
                    else:
                        errs += combination_errors(pid, opts)
        if not f.get("visible") and f.get("option"):
            errs.append(f"{pid}: option must be null when visible is false")
        for w in f.get("where", []):
            if w["layer"] not in ASSETS:
                errs.append(f"{pid}: unknown layer {w['layer']}")
            else:
                # allowed: the layer's asset list + property terms this parameter's mapping uses for the layer (e.g. Colours, Position)
                own = {a for m in p["photo"] + p["video"] if m["layer"] == w["layer"] for a in m["assets"]}
                extra = set(w["assets"]) - ASSETS[w["layer"]] - own
                if ASSETS[w["layer"]] and extra:
                    errs.append(f"{pid}: assets not in {w['layer']}: {sorted(extra)}")
            if fmt == "Video" and w.get("shot") not in SHOTS:
                errs.append(f"{pid}: video needs a shot from the list, got {w.get('shot')!r}")
    expected = {pid for pid, p in PARAMS.items() if applies(p, fmt) and (not part or pid.startswith(part))}
    missing = sorted(expected - set(a.get("findings", {})))
    if missing:
        errs.append(f"missing parameters: {missing}")
    return errs


def decisions_errors(data, run):
    """decisions.json must agree with stats.json and the collected creatives."""
    errs = []
    stats_path = Path(run) / "stats.json"
    if not stats_path.exists():
        return ["decisions.json needs stats.json - run tools/stats.py again"]
    st = json.loads(stats_path.read_text(encoding="utf-8")).get("parameters", {})
    creatives_path = Path(run) / "creatives.json"
    ids = set()
    if creatives_path.exists():
        ids = {c["id"] for c in json.loads(creatives_path.read_text(encoding="utf-8"))["creatives"]}
    for d in data.get("parameter_decisions", []):
        pid = d.get("parameter")
        p = PARAMS.get(pid)
        if not p:
            errs.append(f"{pid}: unknown parameter")
            continue
        if d.get("option") not in p["options"]:
            errs.append(f"{pid}: option not in list: {d.get('option')!r}")
        for group in ("market", "brand"):
            x = d.get(group, {})
            if x.get("n", 0) > x.get("of", 0):
                errs.append(f"{pid} {group}: n={x.get('n')} exceeds of={x.get('of')}")
            actual = st.get(pid, {}).get(group, {})
            if actual:
                expected_n = len(actual.get("options", {}).get(d.get("option"), []))
                if x.get("of") != actual.get("of"):
                    errs.append(f"{pid} {group}: of={x.get('of')}, stats.json says {actual.get('of')}")
                if x.get("n") != expected_n:
                    errs.append(f"{pid} {group}: n={x.get('n')}, stats.json says {expected_n}")
    for c in data.get("claim_proof_pairs", []):
        if ids and c.get("creative") not in ids:
            errs.append(f"claim_proof_pairs: unknown creative {c.get('creative')}")
    for v in data.get("video_sequences", []):
        if ids and v.get("creative") not in ids:
            errs.append(f"video_sequences: unknown creative {v.get('creative')}")
    house = data.get("message_house", {})
    for group in ("brand", "market"):
        h = house.get(group, {})
        for kind, pid in (("promise", "B03"), ("pillars", "B05"), ("proofs", "B16")):
            rows = [h.get(kind)] if kind == "promise" else h.get(kind, [])
            for r in [x for x in rows if x]:
                if r.get("option") not in PARAMS[pid]["options"]:
                    errs.append(f"message_house {group} {kind}: option not in {pid}: {r.get('option')!r}")
                if r.get("n", 0) > r.get("of", 0):
                    errs.append(f"message_house {group} {kind}: n={r.get('n')} exceeds of={r.get('of')}")
    return errs


def tracked_decisions_errors(data, run):
    """Mode-aware decisions.json must agree with the tracked stats and creatives."""
    errs = []
    stats_path = Path(run) / "stats.json"
    if not stats_path.exists():
        return ["decisions.json needs stats.json - run tools/tracked_stats.py again"]
    st = json.loads(stats_path.read_text(encoding="utf-8")).get("parameters", {})
    creatives_path = Path(run) / "creatives.json"
    ids = set()
    if creatives_path.exists():
        ids = {c["id"] for c in json.loads(creatives_path.read_text(encoding="utf-8"))["creatives"]}
    for d in data.get("parameter_decisions", []):
        pid = d.get("parameter")
        p = PARAMS.get(pid)
        if not p:
            errs.append(f"{pid}: unknown parameter")
            continue
        if d.get("option") not in p["options"]:
            errs.append(f"{pid}: option not in list: {d.get('option')!r}")
        for group in ("market", "brand"):
            x = d.get(group, {})
            if x.get("n", 0) > x.get("of", 0):
                errs.append(f"{pid} {group}: n={x.get('n')} exceeds of={x.get('of')}")
            actual = st.get(pid, {}).get(group, {})
            expected_n = len(actual.get("options", {}).get(d.get("option"), []))
            if x.get("of") != actual.get("of"):
                errs.append(f"{pid} {group}: of={x.get('of')}, stats.json says {actual.get('of')}")
            if x.get("n") != expected_n:
                errs.append(f"{pid} {group}: n={x.get('n')}, stats.json says {expected_n}")
    for key in ("claim_proof_pairs", "risk_candidates", "video_sequences"):
        for row in data.get(key, []):
            if ids and row.get("creative") not in ids:
                errs.append(f"{key}: unknown creative {row.get('creative')}")
    house = data.get("message_house", {})
    for group in ("brand", "market"):
        h = house.get(group, {})
        for kind, pid in (("promise", "B03"), ("pillars", "B05"), ("proofs", "B16")):
            rows = [h.get(kind)] if kind == "promise" else h.get(kind, [])
            for r in [x for x in rows if x]:
                if r.get("option") not in PARAMS[pid]["options"]:
                    errs.append(f"message_house {group} {kind}: option not in {pid}: {r.get('option')!r}")
                if r.get("n", 0) > r.get("of", 0):
                    errs.append(f"message_house {group} {kind}: n={r.get('n')} exceeds of={r.get('of')}")
    return errs


def checks_errors(run, cid, fmt, analysis=None):
    """checks/<id>.json: the checker answered every judged parameter; with the analysis, every
    disagreement found by tools/check_compare.py has a resolution."""
    path = Path(run) / "checks" / f"{cid}.json"
    if not path.exists():
        return [f"checks/{cid}.json missing (checker has not run)"]
    c = json.loads(path.read_text(encoding="utf-8"))
    errs = schema_errors(c, "checks")
    if c.get("creative_id") != cid:
        errs.append(f"checks/{cid}.json: creative_id {c.get('creative_id')!r} does not match {cid}")
    missing = sorted(set(judged(fmt)) - set(c.get("answers", {})))
    if missing:
        errs.append(f"checks/{cid}.json: checker did not answer {missing}")
    for pid, a in c.get("answers", {}).items():
        p = PARAMS.get(pid)
        if not p:
            errs.append(f"{pid}: unknown parameter")
            continue
        if a.get("visible") and p["options"]:
            if not a.get("option"):
                errs.append(f"{pid}: visible answer needs an option (or set visible:false)")
            else:
                opts = split_options(a["option"], p["options"])
                bad = [o for o in opts if o not in p["options"]]
                if bad:
                    errs.append(f"{pid}: option not in list: {bad}")
                elif len(opts) > 1:
                    if pid not in MULTI:
                        errs.append(f"{pid}: one option only (multiple options are for {', '.join(sorted(MULTI))})")
                    else:
                        errs += combination_errors(pid, opts)
        if not a.get("visible") and a.get("option"):
            errs.append(f"{pid}: option must be null when visible is false")
    if analysis is not None:
        from check_compare import answers_digest, options
        if "disagreements" not in c:
            errs.append(f"checks/{cid}.json: run tools/check_compare.py {run} {cid}")
        if c.get("compared_answers_sha256") and c["compared_answers_sha256"] != answers_digest(c["answers"]):
            errs.append(f"checks/{cid}.json: checker answers changed since comparison; re-compare and resolve")
        disagreements = c.get("disagreements", [])
        seen = set()
        for d in disagreements:
            pid = d.get("parameter")
            if pid in seen:
                errs.append(f"{pid}: duplicate disagreement")
            seen.add(pid)
            answer = c.get("answers", {}).get(pid)
            if answer is None or d.get("checker_option") != answer.get("option"):
                errs.append(f"{pid}: saved disagreement no longer matches checker answer; re-compare")
            if (answer is not None and options(analysis["findings"].get(pid, {"visible": False}), pid)
                    == options(answer, pid) and (d.get("resolution") or "").startswith("kept:")):
                errs.append(f"{pid}: kept disagreement now agrees with checker; re-compare")
        for pid, answer in c.get("answers", {}).items():
            if (pid in PARAMS and options(analysis["findings"].get(pid, {"visible": False}), pid)
                    != options(answer, pid) and pid not in seen):
                errs.append(f"{pid}: unrecorded checker disagreement; re-compare and resolve")
        for d in disagreements:
            r = d.get("resolution") or ""
            now = analysis["findings"].get(d["parameter"], {}).get("option")
            if not (r == "changed" or (r.startswith("kept:") and len(r) > 10)):
                errs.append(f"{d['parameter']}: disagreement not resolved (analyst {d['analyst_option']!r}, "
                            f"checker {d['checker_option']!r})")
            elif r == "changed" and now == d["analyst_option"]:
                errs.append(f"{d['parameter']}: marked changed but the analysis still says {now!r}")
    return errs


def stale_errors(run, target, inputs):
    """Reject downstream artifacts older than a required upstream source."""
    target = Path(run) / target
    if not target.is_file():
        return []
    return [f"{target.name} is older than {source.relative_to(run)}; rebuild and review downstream outputs"
            for source in (Path(run) / f for f in inputs)
            if source.is_file() and source.stat().st_mtime_ns > target.stat().st_mtime_ns]


def tracked(run):
    try:
        return bool(json.loads((Path(run) / "brief.json").read_text(encoding="utf-8")).get("mode"))
    except FileNotFoundError:
        return False


def roster_part_errors(run, data, n):
    schema = json.loads((ROOT / "schemas" / "roster.schema.json").read_text(encoding="utf-8"))
    item_schema = schema["properties"]["activities"]["items"]
    validator = Draft202012Validator(item_schema, format_checker=FormatChecker())
    comp = json.loads((Path(run) / "competitors.json").read_text(encoding="utf-8"))
    if n < 0 or n > len(comp["competitors"]):
        return [f"roster part C{n} has no matching competitor"]
    expected = comp["brand"]["name"] if n == 0 else comp["competitors"][n - 1]["name"]
    errs = []
    for i, item in enumerate(data.get("activities", []), 1):
        errs += [f"activity {i}: {'/'.join(map(str, e.path))}: {e.message}"
                 for e in validator.iter_errors(item)]
        if item.get("brand") != expected:
            errs.append(f"activity {i}: brand {item.get('brand')!r}, expected {expected!r}")
    return errs


def check_file(run, rel):
    """One worker output: parts/C<n>.json, analysis/parts/<id>-B|S.json, analysis/<id>.json or checks/<id>.json."""
    path = Path(run) / rel
    rel = rel.replace("\\", "/")
    if not path.exists():
        print(f"MISSING {rel}"); return 1
    data = json.loads(path.read_text(encoding="utf-8"))
    if rel.startswith("analysis/parts/"):
        errs = schema_errors(data, "analysis") + analysis_errors(data, part=path.stem[-1])
    elif rel.startswith("analysis/"):
        errs = schema_errors(data, "analysis") + analysis_errors(data)
        if data.get("version") == 2:
            errs += checks_errors(run, data["creative_id"], data["format"], data)
    elif rel == "report_content.json" and tracked(run):
        errs = schema_errors(data, "tracked_report")
    elif rel in ("synthesis.json", "recommendations.json") and tracked(run):
        errs = schema_errors(data, "tracked_" + rel.removesuffix(".json"))
    elif rel in ("report_content.json", "review.json"):
        errs = schema_errors(data, rel.removesuffix(".json"))
        if rel == "review.json" and data.get("passed"):
            errs += review_errors(data, require_manual=not tracked(run))
    elif rel == "roster.json":
        try:
            from calendar_build import checked_roster
            checked_roster(run)
            errs = []
        except (ValueError, KeyError) as exc:
            errs = [str(exc)]
    elif rel == "decisions.json":
        if tracked(run):
            errs = schema_errors(data, "tracked_decisions") + tracked_decisions_errors(data, run)
        else:
            errs = schema_errors(data, "decisions") + decisions_errors(data, run)
    elif rel.startswith("checks/"):
        errs = checks_errors(run, data.get("creative_id", path.stem), fmt_of(run, path.stem))
    elif rel in ("brief.json", "competitors.json", "creatives.json", "synthesis.json", "recommendations.json"):
        errs = schema_errors(data, rel.removesuffix(".json"))
        if rel == "brief.json":
            errs += track_issues(data)
    elif re.fullmatch(r"roster-C[0-9]+\.json", Path(rel).name):
        n = int(Path(rel).stem.split("C")[1])
        errs = roster_part_errors(run, data, n)
    elif re.fullmatch(r"C[0-9]+\.json", Path(rel).name):
        from merge_parts import brand_names, part_problems  # same checks the boss's merge runs
        n = int(Path(rel).stem[1:])
        errs = part_problems(Path(run), n, brand_names(Path(run)))[0]
    else:
        errs = [f"unknown file for validation: {rel}"]
    print(f"{'ERROR' if errs else 'OK':7} {rel}")
    for e in errs:
        print("        ", e)
    return 1 if errs else 0


def review_errors(data, require_manual=True):
    if not data.get("passed"):
        return []
    errs = []
    if require_manual and not data.get("manual_checks"):
        errs.append("review.json: passed review requires manual checks")
    if any(c.get("result") == "open" for c in data.get("manual_checks", [])):
        errs.append("review.json: passed review has open manual checks")
    if any(not i.startswith("link check by hand") for i in data.get("auto_issues", [])):
        errs.append("review.json: passed review has unresolved automatic issues")
    return errs


def fmt_of(run, cid):
    cr = json.loads((Path(run) / "creatives.json").read_text(encoding="utf-8"))["creatives"]
    return next((c["format"] for c in cr if c["id"] == cid), None)


def main(run, gates=False):
    run = Path(run)
    is_tracked = tracked(run)
    report_files = (["report_content.json", "report_summary.html", "report_detailed.html",
                     "activity_calendar.xlsx"] if is_tracked else
                    ["report_content.json", "report.html", "report_detailed.html"])
    steps = [("brief-intake", ["brief.json"]), ("competitor-discovery", ["competitors.json"]),
             ("creative-collection", ["creatives.json"]), ("creative-analysis", ["analysis/"]),
             ("benchmark-synthesis", ["synthesis.json", "decisions.json"]),
             ("content-recommendation", (["recommendations.json"] if is_tracked else
                                         ["recommendations.json", "report.md"])),
             ("report-document", report_files),
             ("report-review", ["review.json"])]
    resume, failed = None, False
    creative_ids = []
    analyses = []
    for step, files in steps:
        errs, missing = [], []
        for f in files:
            path = run / f
            if f == "analysis/":
                done = {p.stem for p in path.glob("*.json")} if path.exists() else set()
                todo = [c for c in creative_ids if c not in done]
                if not done or todo:
                    missing.append(f"analysis for {todo or 'all creatives'}")
                for p in sorted(path.glob("*.json")) if path.exists() else []:
                    analyses.append(str(p.relative_to(run)))
                    a = json.loads(p.read_text(encoding="utf-8"))
                    errs += [f"{p.name} {e}" for e in schema_errors(a, "analysis") + analysis_errors(a)]
                    if a.get("version") == 2:
                        errs += [f"{p.name} {e}" for e in checks_errors(run, a["creative_id"], a["format"], a)]
            elif not path.exists():
                parts = sorted(p.stem for p in (run / "parts").glob("C*.json")) if f == "creatives.json" else []
                missing.append(f + (f" (team mode: parts done {', '.join(parts)}; merge with tools/merge_parts.py when all are in)"
                                    if parts else ""))
            elif f.endswith(".json"):
                data = json.loads(path.read_text(encoding="utf-8"))
                if is_tracked and f in ("report_content.json", "synthesis.json", "recommendations.json", "decisions.json"):
                    schema_name = {"report_content.json": "tracked_report"}.get(f, "tracked_" + f.removesuffix(".json"))
                else:
                    schema_name = f.removesuffix(".json")
                errs += [f"{f} {e}" for e in schema_errors(data, schema_name)]
                if f == "brief.json":
                    errs += [f"{f} {e}" for e in track_issues(data)]
                    if data.get("mode"):
                        from tracked_run import tracked_issues
                        errs += [f"{f} {e}" for e in tracked_issues(run)]
                if f == "decisions.json":
                    checker = tracked_decisions_errors if is_tracked else decisions_errors
                    errs += [f"{f} {e}" for e in checker(data, run)]
                if f == "creatives.json":
                    if is_tracked:
                        from tracked_run import SCORED_KINDS
                        creative_ids = [c["id"] for c in data.get("creatives", [])
                                        if c.get("kind") in SCORED_KINDS]
                    else:
                        creative_ids = [c["id"] for c in data.get("creatives", [])]
                if f == "competitors.json" and not data.get("approved_by_user"):
                    errs.append("competitors.json: waiting for user approval")
                if f == "review.json" and not data.get("passed"):
                    errs.append("review.json: review has not passed yet")
                if f == "review.json":
                    errs += review_errors(data, require_manual=not is_tracked)
        freshness = {
            "benchmark-synthesis": [
                ("stats.json", ["creatives.json", *analyses]),
                ("decisions.json", ["stats.json"]),
                ("synthesis.json", ["stats.json", "decisions.json"]),
            ],
            "content-recommendation": [
                ("recommendations.json", ["synthesis.json", "decisions.json"]),
                ("report.md", ["recommendations.json", "synthesis.json", "creatives.json", *analyses]),
                ("creative_notes.md", ["creatives.json", *analyses]),
            ],
            "report-document": [
                ("report_content.json", ["synthesis.json", "recommendations.json", "stats.json", "decisions.json"]),
                ("report.html", ["report_content.json", "stats.json", "decisions.json", *analyses]),
                ("report_detailed.html", ["report_content.json", "stats.json", "decisions.json", *analyses]),
            ],
            "report-review": [
                ("review.json", ["report.html", "report_detailed.html", "report.md", "report_content.json"]),
            ],
        }
        if is_tracked:
            freshness = {}
        for target, sources in freshness.get(step, []):
            if target == "creative_notes.md" and not (run / target).is_file():
                missing.append(target)
            errs += stale_errors(run, target, sources)
        status = "ERROR" if errs else ("MISSING" if missing else "OK")
        print(f"{status:7} {step}" + (f"  ({'; '.join(missing)})" if missing and not errs else ""))
        for e in errs[:20]:
            print("        ", e)
        if status != "OK" and resume is None:
            resume = step
        failed |= bool(errs)
    if gates:
        import stage_gates
        gate_issues, gate_warnings = stage_gates.verify_all(run)
        for warning in gate_warnings:
            print("GATE WARN", warning)
        for issue in gate_issues:
            print("GATE ERROR", issue)
        failed |= bool(gate_issues)
        if gate_issues and resume is None:
            resume = "stage gates"
    print("resume from:", resume or "done")
    return 1 if failed else 0


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--gates"]
    if len(args) == 2 and args[0] == "--judged":  # the parameters a checker answers for a format
        print(" ".join(judged(args[1]))); sys.exit(0)
    if len(args) == 2:
        sys.exit(check_file(args[0], args[1]))
    if len(args) != 1:
        print(__doc__); sys.exit(1)
    sys.exit(main(args[0], gates="--gates" in sys.argv))
