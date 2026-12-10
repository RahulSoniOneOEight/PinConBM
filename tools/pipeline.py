"""Deterministic handoffs for the approved PinCon workflow (no model calls).

  python tools/pipeline.py runs/<run> track        # apply sourced track selection after discovery
  python tools/pipeline.py runs/<run> collection   # coverage gate, validate parts, merge creatives
  python tools/pipeline.py runs/<run> analysis     # merge ready halves, compare checks, require canary
  python tools/pipeline.py runs/<run> canary       # one image + one video resolved before the batch
  python tools/pipeline.py runs/<run> derive       # stats + decisions, after analyses resolve
  python tools/pipeline.py runs/<run> render       # authored content, structured gates and reports
  python tools/pipeline.py runs/<run> verify       # all gates, writes review_auto.json
  python tools/pipeline.py runs/<run> status       # steps done, resume point

The boss still authors synthesis, recommendations, report_content and review.
No step creates a creative or runs a paid worker. A valid resolved analysis is
never overwritten merely because its two analyst halves still exist.
"""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import run_state
import stage_gates
from check_compare import compare
from merge_parts import brand_names, part_problems
from resolver_packet import packet
from review_tracked import check as tracked_review
from tracked_run import is_tracked
from validate import analysis_errors, check_file, checks_errors, schema_errors


def tool(name, *args):
    result = subprocess.run([sys.executable, str(ROOT / "tools" / name), *map(str, args)],
                            cwd=ROOT)
    if result.returncode:
        raise RuntimeError(f"{name} failed ({result.returncode})")


def tracked(run):
    try:
        return is_tracked(run)
    except (FileNotFoundError, json.JSONDecodeError):
        return False


def tracked_review_issues(run):
    try:
        return tracked_review(run)
    except (FileNotFoundError, KeyError, ValueError) as exc:
        return [f"tracked review could not run: {exc}"]


def is_v2(run):
    brief = json.loads((run / "brief.json").read_text(encoding="utf-8")) if (run / "brief.json").is_file() else {}
    return brief.get("pipeline_version", 1) >= 2


def report_gate(run, issues, warnings, label):
    for warning in warnings:
        print("WARN", f"{label}: {warning}")
    if issues:
        for issue in issues:
            print("GATE", f"{label}: {issue}")
        raise RuntimeError(f"{label} gate failed ({len(issues)} issues)")


def collection(run):
    names = brand_names(run)
    for n in names:
        problems, _ = part_problems(run, n, names)
        if problems:
            raise RuntimeError("\n".join(problems))
    path = run / "creatives.json"
    sources = [run / "parts" / f"C{n}.json" for n in names]
    if not path.exists() or any(p.stat().st_mtime > path.stat().st_mtime for p in sources):
        tool("merge_parts.py", run)
    if check_file(run, "creatives.json"):
        raise RuntimeError("creatives.json invalid")
    source_issues, source_warnings = stage_gates.gate(run, "sources", stage_gates.source_plan_issues)
    report_gate(run, source_issues, source_warnings, "sources")
    issues, warnings = stage_gates.gate(run, "collection", stage_gates.collection_gate)
    report_gate(run, issues, warnings, "collection")
    if is_v2(run):
        run_state.record(run, "collection")
        print("run_state: collection recorded")


def analysis(run):
    creatives = json.loads((run / "creatives.json").read_text(encoding="utf-8"))["creatives"]
    pending = []
    for c in creatives:
        cid = c["id"]
        path = run / "analysis" / f"{cid}.json"
        check_path = run / "checks" / f"{cid}.json"
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if not (schema_errors(data, "analysis") + analysis_errors(data)
                    + checks_errors(run, cid, c["format"], data)):
                print(f"{cid}: resolved analysis already valid; kept")
                continue
            if check_path.is_file():
                check = json.loads(check_path.read_text(encoding="utf-8"))
                if any(d.get("resolution") for d in check.get("disagreements", [])):
                    pending.append(f"{cid}: saved resolutions need review after changed evidence; "
                                   "do not overwrite them with an automatic comparison")
                    continue
        halves = [run / "analysis" / "parts" / f"{cid}-{kind}.json" for kind in "BS"]
        if not all(p.is_file() for p in halves) or not check_path.is_file():
            pending.append(f"{cid}: waiting for analyst B/S or independent checker")
            continue
        for p in halves:
            if check_file(run, str(p.relative_to(run))):
                raise RuntimeError(f"{p} invalid; repair only this worker artifact")
        if check_file(run, str(check_path.relative_to(run))):
            raise RuntimeError(f"{check_path} invalid; repair only this worker artifact")
        if not path.is_file() or any(p.stat().st_mtime > path.stat().st_mtime for p in halves):
            # Never overwrite an existing resolution. The boss must inspect stale
            # halves/evidence and explicitly decide whether to re-merge.
            if path.is_file():
                pending.append(f"{cid}: halves newer than merged analysis; inspect before replacing resolutions")
                continue
            tool("merge_parts.py", run, "--analysis", cid)
        compare(run, cid)
        disputes = packet(run, cid)["unresolved"]
        if disputes:
            pending.append(f"{cid}: {len(disputes)} unresolved; python tools/resolver_packet.py {run} {cid}")
        elif check_file(run, f"analysis/{cid}.json"):
            raise RuntimeError(f"{cid}: analysis invalid")
    for line in pending:
        print("PENDING", line)
    if pending:
        return True
    if is_v2(run) and not (run / "canary.json").is_file():
        issues, warnings = stage_gates.analysis_gate(run, require_canary=False)
        if issues:
            report_gate(run, issues, warnings, "analysis")
        print("PENDING canary: run pipeline.py canary after one image and one video are resolved")
        return True
    issues, warnings = stage_gates.gate(run, "analysis", stage_gates.analysis_gate)
    if issues:
        report_gate(run, issues, warnings, "analysis")
    if is_v2(run):
        run_state.record(run, "analysis")
        print("run_state: analysis recorded")
    return False


def derive(run):
    if analysis(run):
        raise RuntimeError("resolve all analyses before generating stats and decisions")
    sources = [run / "creatives.json", *sorted((run / "analysis").glob("*.json"))]
    stats, decisions = run / "stats.json", run / "decisions.json"
    if tracked(run):
        if not stats.exists() or any(p.stat().st_mtime > stats.stat().st_mtime for p in sources):
            tool("tracked_stats.py", run)
        if not decisions.exists() or stats.stat().st_mtime > decisions.stat().st_mtime:
            tool("tracked_decide.py", run)
        for name in ("stats.json", "decisions.json"):
            if not (run / name).is_file():
                raise RuntimeError(f"{name} missing after derive")
        if check_file(run, "decisions.json"):
            raise RuntimeError("decisions.json invalid")
        if is_v2(run):
            run_state.record(run, "derive")
            print("run_state: derive recorded")
        print("Author/review synthesis.json and recommendations.json before rendering.")
        return
    if not stats.exists() or any(p.stat().st_mtime > stats.stat().st_mtime for p in sources):
        tool("stats.py", run)
    if not decisions.exists() or stats.stat().st_mtime > decisions.stat().st_mtime:
        tool("decide.py", run)
    for name in ("stats.json", "decisions.json"):
        if name == "decisions.json" and check_file(run, name):
            raise RuntimeError("decisions.json invalid")
    issues, warnings = stage_gates.gate(run, "decisions", lambda r: stage_gates.decision_gate(r, require_synthesis=False))
    report_gate(run, issues, warnings, "decisions")
    if is_v2(run):
        run_state.record(run, "derive")
        print("run_state: derive recorded")
    print("Author/review synthesis.json and recommendations.json before rendering.")


def render(run):
    if tracked(run):
        for name in ("decisions.json", "synthesis.json", "recommendations.json",
                     "report_content.json"):
            if check_file(run, name):
                raise RuntimeError(f"{name} missing or invalid; the boss must author it")
        from validate import stale_errors
        for target, upstream in (
            ("recommendations.json", ["synthesis.json", "decisions.json"]),
            ("report_content.json", ["synthesis.json", "recommendations.json", "stats.json", "decisions.json"]),
        ):
            problems = stale_errors(run, target, upstream)
            if problems:
                raise RuntimeError("\n".join(problems))
        tool("render_tracked.py", run)
        tool("workbook_build.py", run, "--overwrite")
        if is_v2(run):
            run_state.record(run, "report_tracked")
            print("run_state: report_tracked recorded")
        print("Tracked HTML and activity/90-day workbook rendered. Review with tools/review_tracked.py.")
        return

    for name in ("synthesis.json", "recommendations.json", "report_content.json"):
        if check_file(run, name):
            raise RuntimeError(f"{name} missing or invalid; the boss must author it")
    sources = [run / p for p in ("creatives.json", "synthesis.json", "recommendations.json",
                                "report_content.json", "stats.json", "decisions.json")]
    sources += list((run / "media" / "logos").glob("*"))
    if any(not p.is_file() for p in sources[:6]):
        raise RuntimeError("stats.json and decisions.json must be generated first")
    from validate import stale_errors
    for target, upstream in (
        ("stats.json", ["creatives.json", *[str(p.relative_to(run)) for p in (run / "analysis").glob("*.json")]]),
        ("decisions.json", ["stats.json"]),
        ("synthesis.json", ["decisions.json", "stats.json"]),
        ("recommendations.json", ["synthesis.json", "decisions.json"]),
        ("report_content.json", ["synthesis.json", "recommendations.json", "stats.json", "decisions.json"]),
    ):
        problems = stale_errors(run, target, upstream)
        if problems:
            raise RuntimeError("\n".join(problems))
    report = run / "report.md"
    notes = run / "creative_notes.md"
    html = [run / "report.html", run / "report_detailed.html"]
    report_sources = [run / f for f in ("synthesis.json", "recommendations.json", "creatives.json")]
    report_sources += list((run / "analysis").glob("*.json"))
    if (not report.exists() or not notes.exists()
            or any(p.stat().st_mtime_ns > min(report.stat().st_mtime_ns, notes.stat().st_mtime_ns)
                   for p in report_sources)):
        tool("render_report.py", run)
    # Render once here so the report gate compares the actual current templates,
    # not a report that merely has a newer mtime.
    tool("render_html.py", run)
    issues, warnings = stage_gates.gate(
        run, "decisions", lambda r: stage_gates.decision_gate(r, require_synthesis=True))
    report_gate(run, issues, warnings, "decisions")
    if is_v2(run):
        run_state.record(run, "authored")
    issues, warnings = stage_gates.gate(run, "report", stage_gates.report_gate)
    report_gate(run, issues, warnings, "report")
    if is_v2(run):
        run_state.record(run, "report")
        print("run_state: report recorded")
    print("Review visually and run tools/review.py; only then write review.json.")


def track(run):
    """Apply the sourced track selection after discovery, before collection."""
    run = Path(run)
    brief_path = run / "brief.json"
    if not brief_path.is_file():
        raise RuntimeError("brief.json missing; run brief-intake first")
    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    if brief.get("mode"):
        print(f"track already selected: {brief['mode']}")
        return
    missing = [name for name in ("scope_date", "scope_sources", "scope_evidence")
               if not brief.get(name)]
    if missing:
        raise RuntimeError(
            "track selection needs sourced brand evidence: " + ", ".join(missing)
            + ". Record it in brief.json, then run this stage again.")
    tool("select_track.py", run, "--apply")
    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    print(f"track selected: {brief.get('mode')} ({brief.get('mode_reason', '')})")


def canary(run):
    creatives = json.loads((run / "creatives.json").read_text(encoding="utf-8"))["creatives"]
    chosen = []
    for fmt in ("Image", "Carousel", "Video"):
        match = next((c for c in creatives if c.get("format") == fmt), None)
        if match and all(match["id"] != c["id"] for c in chosen):
            chosen.append(match)
    if not chosen:
        raise RuntimeError("no creatives available for a canary")
    for c in chosen:
        cid = c["id"]
        if not (run / "analysis" / f"{cid}.json").is_file():
            print(f"PENDING {cid}: analysis missing")
            return 2
        if check_file(run, f"analysis/{cid}.json"):
            print(f"PENDING {cid}: analysis or checker resolution invalid")
            return 2
    (run / "canary.json").write_text(json.dumps({
        "version": 1,
        "creatives": [c["id"] for c in chosen],
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }, indent=1) + "\n", encoding="utf-8")
    print("canary OK:", ", ".join(c["id"] for c in chosen))
    return 0


def verify(run):
    if tracked(run):
        stages = ["collection", "analysis", "derive", "authored", "report_tracked"]
        if (run / "review.json").is_file():
            stages.append("review_tracked")
        state_issues, warnings = run_state.verify(run, stages=stages)
        issues = list(state_issues)
        for issue in tracked_review_issues(run):
            if issue not in issues:
                issues.append(issue)
        artifacts = {stage: run_state.artifact_hashes(run, stage)
                     for stage in ("collection", "analysis", "derive", "authored", "report_tracked")}
        if not issues and is_v2(run) and (run / "review.json").is_file():
            run_state.record(run, "review_tracked")
            artifacts["review_tracked"] = run_state.artifact_hashes(run, "review_tracked")
        report = {"version": 1, "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "issues": issues, "warnings": warnings, "artifact_hashes": artifacts}
        (run / "review_auto.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n",
                                              encoding="utf-8")
        for warning in warnings:
            print("WARN", warning)
        for issue in issues:
            print("ERROR", issue)
        print(f"{len(issues)} issues; wrote review_auto.json")
        return 1 if issues else 0

    issues, warnings = stage_gates.verify_all(run)
    if all((run / name).is_file() for name in ("synthesis.json", "recommendations.json",
                                                "report_content.json")):
        from review import check as review_check
        review_warnings = []
        review_issues = review_check(run, links=False, warnings=review_warnings, screens=False)
        for issue in review_issues:
            if issue not in issues:
                issues.append(issue)
        warnings += [w for w in review_warnings if w not in warnings]
    else:
        warnings.append("review.py checks skipped: authored/report files are not complete")
    artifacts = {stage: run_state.artifact_hashes(run, stage)
                 for stage in ("collection", "analysis", "derive", "authored", "report")}
    if not issues and is_v2(run) and (run / "review.json").is_file():
        run_state.record(run, "review")
        artifacts["review"] = run_state.artifact_hashes(run, "review")
    report = {"version": 1, "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "issues": issues, "warnings": warnings, "artifact_hashes": artifacts}
    (run / "review_auto.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n",
                                          encoding="utf-8")
    for warning in warnings:
        print("WARN", warning)
    for issue in issues:
        print("ERROR", issue)
    print(f"{len(issues)} issues; wrote review_auto.json")
    return 1 if issues else 0


def status(run):
    if tracked(run):
        stages = ["collection", "analysis", "derive", "authored", "report_tracked"]
        if (run / "review.json").is_file():
            stages.append("review_tracked")
        state_issues, warnings = run_state.verify(run, stages=stages)
        issues = list(state_issues)
        if (run / "report_content.json").is_file():
            for issue in tracked_review_issues(run):
                if issue not in issues:
                    issues.append(issue)
    else:
        issues, warnings = stage_gates.verify_all(run)
    for warning in warnings:
        print("WARN", warning)
    for issue in issues:
        print("GATE", issue)
    if issues:
        return 2
    result = subprocess.run([sys.executable, str(ROOT / "tools" / "validate.py"), str(run)],
                            cwd=ROOT, capture_output=True, text=True)
    print(result.stdout, end="")
    if result.returncode or "resume from: done" not in result.stdout:
        return 2
    review_tool = "review_tracked.py" if tracked(run) else "review.py"
    review = subprocess.run([sys.executable, str(ROOT / "tools" / review_tool), str(run)],
                            cwd=ROOT, capture_output=True, text=True)
    print(review.stdout, end="")
    if review.returncode:
        print(review.stderr, file=sys.stderr, end="")
        return 2
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("stage", choices=("track", "collection", "analysis", "canary", "derive",
                                          "render", "status", "verify"))
    args = parser.parse_args()
    try:
        if args.stage == "status":
            return status(args.run)
        elif args.stage == "track":
            track(args.run)
        elif args.stage == "collection":
            collection(args.run)
        elif args.stage == "analysis":
            if analysis(args.run):
                return 2
        elif args.stage == "canary":
            return canary(args.run)
        elif args.stage == "derive":
            derive(args.run)
        elif args.stage == "verify":
            return verify(args.run)
        else:
            render(args.run)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print("BLOCKED", exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
