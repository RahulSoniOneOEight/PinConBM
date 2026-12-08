"""Retrospective checker-sampling experiment; NEVER changes checks or validation.

  python tools/check_sampling.py runs/<run> [--seed 42] [--fraction .2]

Displays which already-observed disagreements a proposed reduced check would
have missed. This cannot estimate unseen errors or authorize sampling in a run.
"""
import argparse
import hashlib
import json
from pathlib import Path
from validate import judged

# Judgment-heavy or decision-gating options always receive an independent check.
ALWAYS = {"B02", "B03", "B05", "B06", "B10", "B14", "B16", "B17",
          "B18", "B21", "B23", "B25", "B26", "B27", "S06", "S08",
          "S10", "S13", "S17", "S18", "S20", "S21", "S25"}


def selected(cid, fmt, seed, fraction):
    all_ids = judged(fmt)
    base = set(all_ids) & ALWAYS
    others = sorted(set(all_ids) - base)
    # Stable per-creative selection, independent of Python's randomized hash().
    order = sorted(others, key=lambda pid: hashlib.sha256(
        f"{seed}:{cid}:{pid}".encode()).digest())
    count = round(len(others) * fraction)
    return base | set(order[:count])


def compare(run, seed=42, fraction=.2):
    creatives = json.loads((run / "creatives.json").read_text(encoding="utf-8"))["creatives"]
    missed, total, checked = 0, 0, 0
    for c in creatives:
        cid = c["id"]
        path = run / "checks" / f"{cid}.json"
        if not path.is_file():
            print(f"{cid}: no full independent checker available; cannot evaluate")
            return 1
        check = json.loads(path.read_text(encoding="utf-8"))
        full = set(judged(c["format"]))
        if set(check["answers"]) != full:
            print(f"{cid}: checker is not full; cannot evaluate")
            return 1
        sample = selected(cid, c["format"], seed, fraction)
        disagreements = {d["parameter"] for d in check.get("disagreements", [])}
        omissions = sorted(disagreements - sample)
        print(f"{cid}: {len(sample)}/{len(full)} checked; "
              f"{len(omissions)}/{len(disagreements)} known disagreements missed: {', '.join(omissions) or 'none'}")
        missed += len(omissions)
        total += len(disagreements)
        checked += len(sample)
    print(f"EXPERIMENT ONLY: {checked} checks across {len(creatives)} creatives; "
          f"{missed}/{total} observed disagreements would be missed. Default remains full.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--fraction", type=float, default=.2)
    args = parser.parse_args()
    if not 0 <= args.fraction <= 1:
        parser.error("--fraction must be between 0 and 1")
    raise SystemExit(compare(args.run, args.seed, args.fraction))
