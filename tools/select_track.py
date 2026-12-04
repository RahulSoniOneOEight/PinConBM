"""Read-only by default: select a report track from sourced brand material.

  python tools/select_track.py runs/<name>
  python tools/select_track.py runs/<name> --apply
  python tools/select_track.py runs/<name> --apply --mode partial  # pack-only, after human choice

The brief must record scope_date, scope_sources and scope_evidence. --apply
updates only mode, mode_reason and (when ambiguous) mode_selected_by_user.
The saved mode drives the tracked collection, stats, report and review path.
"""

import json
import sys
from pathlib import Path

from report_contract import scope_decision
from validate import schema_errors


def select(run, apply=False, chosen=None):
    path = Path(run) / "brief.json"
    brief = json.loads(path.read_text(encoding="utf-8"))
    mode, reason = scope_decision(brief)
    if mode is None:
        if chosen not in ("partial", "launch"):
            raise ValueError("pack/logo-only material fits partial and launch; ask the client to choose")
        mode = chosen
        brief["mode_selected_by_user"] = True
    elif chosen and chosen != mode:
        raise ValueError(f"evidence selects {mode}, not {chosen}; correct the evidence or start a new run")
    if brief.get("mode") and brief["mode"] != mode:
        raise ValueError("the saved track cannot change mid-run; start a new run")
    brief.update(mode=mode, mode_reason=reason)
    errors = schema_errors(brief, "brief")
    if errors:
        raise ValueError("brief validation failed: " + "; ".join(errors))
    if apply:
        path.write_text(json.dumps(brief, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return mode, reason


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or any(arg.startswith("-") and arg not in ("--apply", "--mode") for arg in args):
        sys.exit(__doc__)
    try:
        chosen = args[args.index("--mode") + 1] if "--mode" in args else None
        run = Path(args[0])
        mode, reason = select(run, apply="--apply" in args, chosen=chosen)
        print(f"{mode}: {reason}")
        print("Saved brief.json" if "--apply" in args else "Preview only. Pass --apply to save.")
    except (IndexError, KeyError, ValueError) as exc:
        sys.exit(f"Cannot select report track: {exc}")
