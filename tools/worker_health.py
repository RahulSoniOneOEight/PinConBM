"""Container health check for the private queue worker.

  python tools/worker_health.py --max-age 300

Exit 0 when the heartbeat is fresh, 1 when it is missing, stale or unreadable.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path


def heartbeat_age(path: Path, now: datetime | None = None) -> float | None:
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        stamp = datetime.fromisoformat(str(payload["at"]).replace("Z", "+00:00"))
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return (now - stamp.astimezone(timezone.utc)).total_seconds()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path,
                        default=Path(os.environ.get("PINCON_STATE_DIR", ".worker-state")))
    parser.add_argument("--max-age", type=float,
                        default=float(os.environ.get("PINCON_HEALTH_MAX_AGE", "300")))
    args = parser.parse_args(argv)
    age = heartbeat_age(args.state_dir / "heartbeat.json")
    if age is None:
        print("unhealthy: heartbeat missing or unreadable", file=sys.stderr)
        return 1
    if age > args.max_age:
        print(f"unhealthy: heartbeat is {age:.0f}s old (limit {args.max_age:.0f}s)", file=sys.stderr)
        return 1
    print(f"ok: heartbeat {age:.0f}s old")
    return 0


if __name__ == "__main__":
    sys.exit(main())
