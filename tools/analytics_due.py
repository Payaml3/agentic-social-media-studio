"""Is today's YouTube analytics snapshot still missing? Exit 0 (and print "due") if so, 1 if not.

GitHub fires scheduled workflows late here: analytics.yml's 06:17 UTC run started at 12:23 on 19 Dec and 12:55 on
18 Dec, so the morning review used the day before's numbers (the founder 2026-12-19: fix it). analytics.yml now has
several crons and skips a scheduled run once the day's snapshot is in; the agents and automerge workflows, which
run many times a day, call this and start analytics.yml as soon as one is due.

  python tools/analytics_due.py [--brand my-brand] [--after 6]
Python 3 standard library only.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AFTER_HOUR_UTC = 6   # YouTube Analytics has the day before's numbers by early morning UTC


def due(root: Path, brand: str, now: datetime, after: int = AFTER_HOUR_UTC) -> bool:
    if now.hour < after:
        return False
    try:
        as_of = json.loads((root / "data" / brand / "channel.json").read_text(encoding="utf-8")).get("as_of")
    except (OSError, ValueError):
        return True
    return as_of != now.date().isoformat()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--brand", default="my-brand")
    ap.add_argument("--after", type=int, default=AFTER_HOUR_UTC)
    ap.add_argument("--root", type=Path, default=ROOT)
    a = ap.parse_args(argv)
    if due(a.root, a.brand, datetime.now(timezone.utc), a.after):
        print("due")
        return 0
    print("not due")
    return 1


if __name__ == "__main__":
    sys.exit(main())
