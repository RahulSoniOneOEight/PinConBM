"""Content-addressed run state for deterministic handoffs.

  python tools/run_state.py <run> record <stage>
  python tools/run_state.py <run> verify
  python tools/run_state.py <run> show

The pipeline records a stage only after its gate passes. Verification compares
SHA-256 hashes, so touching or copying a file cannot make stale output look new.
Legacy runs without run_state.json keep the mtime checks for compatibility.
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

MANIFEST = "run_state.json"
STAGE_IO = {
    "collection": {
        "inputs": ["brief.json", "competitors.json", "parts/*.json"],
        "outputs": ["creatives.json", "media/**/*"],
        "skip": ["media/logos/"],
    },
    "analysis": {
        "inputs": ["creatives.json", "analysis/parts/*.json", "checks/*.json", "media/**/*"],
        "outputs": ["analysis/*.json", "canary.json"],
        "skip": ["media/logos/"],
    },
    "derive": {
        "inputs": ["creatives.json", "analysis/*.json"],
        "outputs": ["stats.json", "decisions.json"],
    },
    "authored": {
        "inputs": ["stats.json", "decisions.json"],
        "outputs": ["synthesis.json", "recommendations.json"],
    },
    "report": {
        "inputs": ["synthesis.json", "recommendations.json", "report_content.json",
                   "stats.json", "decisions.json", "creatives.json", "media/logos/*"],
        "outputs": ["report.md", "creative_notes.md", "report.html", "report_detailed.html"],
    },
    "report_tracked": {
        "inputs": ["synthesis.json", "recommendations.json", "report_content.json",
                   "stats.json", "decisions.json", "creatives.json", "roster.json",
                   "media/logos/*"],
        "outputs": ["report_summary.html", "report_detailed.html", "activity_calendar.xlsx"],
    },
    "review": {
        "inputs": ["report.md", "report.html", "report_detailed.html", "report_content.json"],
        "outputs": ["review.json"],
    },
    "review_tracked": {
        "inputs": ["report_summary.html", "report_detailed.html", "report_content.json",
                   "activity_calendar.xlsx"],
        "outputs": ["review.json"],
    },
}


def load(run):
    path = Path(run) / MANIFEST
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stage_files(run, stage, kind):
    spec = STAGE_IO[stage]
    skip = spec.get("skip", [])
    found = {}
    for pattern in spec[kind]:
        for path in sorted(Path(run).glob(pattern)):
            if not path.is_file():
                continue
            rel = path.relative_to(run).as_posix()
            if any(rel.startswith(prefix) for prefix in skip):
                continue
            found[rel] = file_hash(path)
    return found


def record(run, stage, inputs=None, outputs=None):
    if stage not in STAGE_IO:
        raise ValueError(f"unknown stage {stage!r}")
    run = Path(run)
    manifest = load(run) or {"version": 1, "stages": {}}
    manifest.setdefault("stages", {})[stage] = {
        "inputs": inputs if inputs is not None else stage_files(run, stage, "inputs"),
        "outputs": outputs if outputs is not None else stage_files(run, stage, "outputs"),
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    path = run / MANIFEST
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    temp.replace(path)
    return manifest


def verify(run, stages=None):
    """Return (issues, warnings) comparing the manifest with the files on disk."""
    run = Path(run)
    manifest = load(run)
    if manifest is None:
        return [], ["run_state.json missing; legacy run uses mtime checks"]
    issues, warnings = [], []
    stages = stages or list(manifest.get("stages", {}))
    for stage in stages:
        recorded = manifest.get("stages", {}).get(stage)
        if not recorded:
            warnings.append(f"run_state: stage {stage!r} not recorded")
            continue
        for kind in ("inputs", "outputs"):
            current = stage_files(run, stage, kind)
            expected = recorded.get(kind, {})
            for path, digest in expected.items():
                if path not in current:
                    issues.append(f"run_state {stage}: {kind[:-1]} missing {path}")
                elif current[path] != digest:
                    issues.append(f"run_state {stage}: {kind[:-1]} changed {path}")
            for path in sorted(set(current) - set(expected)):
                issues.append(f"run_state {stage}: new {kind[:-1]} {path}")
    return issues, warnings


def artifact_hashes(run, stage="report"):
    manifest = load(run) or {}
    return dict(manifest.get("stages", {}).get(stage, {}).get("outputs", {}))


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("command", choices=("record", "verify", "show"))
    parser.add_argument("stage", nargs="?", choices=tuple(STAGE_IO))
    args = parser.parse_args(argv)
    if args.command == "record":
        if not args.stage:
            parser.error("record needs a stage")
        record(args.run, args.stage)
        print(f"recorded {args.stage}")
        return 0
    if args.command == "show":
        print(json.dumps(load(args.run) or {}, indent=1))
        return 0
    issues, warnings = verify(args.run)
    for warning in warnings:
        print("WARN", warning)
    for issue in issues:
        print("ERROR", issue)
    print(f"{len(issues)} issues")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
