"""Merge per-brand activity roster parts into the reviewed full roster.

    python tools/merge_roster.py runs/<brand>-<date>

Collectors write ``parts/roster-C<n>.json`` as ``{"activities": [...]}`` for
every observed activity in the window, including ones not selected for
scoring. This tool validates the combined roster against
``schemas/roster.schema.json`` and writes ``roster.json`` with the period
fixed by the brief's ``scope_date`` and ``time_window_days``.
"""

import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate import schema_errors


def merge(run):
    run = Path(run)
    brief = json.loads((run / "brief.json").read_text(encoding="utf-8"))
    if not brief.get("mode"):
        raise ValueError("full roster is required only for tracked runs")
    comps = json.loads((run / "competitors.json").read_text(encoding="utf-8"))
    brands = [c["name"] for c in comps["competitors"]]
    if brief["mode"] != "launch":
        brands.append(comps["brand"]["name"])
    activities, problems = [], []
    for n in range(1, len(comps["competitors"]) + 1):
        path = run / "parts" / f"roster-C{n}.json"
        if not path.exists():
            problems.append(f"parts/roster-C{n}.json missing ({comps['competitors'][n-1]['name']})")
            continue
        part = json.loads(path.read_text(encoding="utf-8"))
        for i, item in enumerate(part.get("activities", []), 1):
            if item.get("brand") != comps["competitors"][n - 1]["name"]:
                problems.append(f"parts/roster-C{n}.json activity {i}: brand {item.get('brand')!r} is not this part's brand")
            activities.append(item)
    if brief["mode"] != "launch":
        path = run / "parts" / "roster-C0.json"
        if path.exists():
            activities += json.loads(path.read_text(encoding="utf-8")).get("activities", [])
    end = date.fromisoformat(brief["scope_date"])
    start = end - timedelta(days=brief["time_window_days"] - 1)
    roster = {"period_start": start.isoformat(), "period_end": end.isoformat(),
              "activities": activities}
    problems += schema_errors(roster, "roster")
    if problems:
        for p in problems:
            print(p)
        print(f"{len(problems)} problems; roster.json not written")
        return 1
    (run / "roster.json").write_text(json.dumps(roster, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"roster.json written: {len(activities)} activities across {len({a['brand'] for a in activities})} brands")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        sys.exit(merge(sys.argv[1]))
    except (FileNotFoundError, KeyError, ValueError) as exc:
        sys.exit(f"Roster not written: {exc}")
