"""Daily competitor watch: opens one ticket a day for the format-analyst (docs/format-analyst.md).

The founder (2026-12-16): check the best faceless science Shorts channels every day, not once a week, and apply
what they do better to our pipeline. The autopilot calls `ensure` on every check; it opens the day's ticket when
the role is hired and on, no watch ticket is open, and today's sweep file isn't on the branch yet.

  python tools/format_watch.py ensure [--dry-run]   # what the autopilot does (needs the gh CLI)
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ROLE = "format-analyst"
LABEL = "competitors"
BRAND = "my-brand"


def _labels(t: dict[str, Any]) -> list[str]:
    return [x["name"] if isinstance(x, dict) else str(x) for x in t.get("labels") or []]


def body(brand: str, today: date) -> str:
    return "\n".join([
        f"**Role:** `role:{ROLE}`", "**Opened by:** the autopilot (`tools/format_watch.py`)", "**Parent:** none",
        "**Blocked by:** nothing", "", "## Goal",
        f"> Run today's competitor watch exactly as `docs/format-analyst.md` says: sweep (`python -m channelkit"
        f" competitors`), open the top outliers, add evidence to `data/{brand}/format-lessons.json`, run the guard"
        " (`python -m channelkit competitors --lessons`), apply at most ONE `ready` lesson by pull request with its"
        " experiment, and write the day's summary.", "",
        "> **What to look for (the founder 2026-12-20):** the channel's main goal is retention: stayed to watch (60%+ now,"
        " then 70 to 90%) and average % viewed (70%+, over 100% with rewatches). Look for what in the winners' first"
        " seconds stops the swipe, and what in their middle and ending keeps people to the end and looping. Every"
        " lesson names the number it should move (`moves`), and the summary says where ours stand on both.", "",
        "## Done when",
        f"> `data/{brand}/competitors/{today.isoformat()}.json` is on the default branch with your own `summary`, the"
        " ledger has today's evidence, and any applied lesson has its pull request and experiment.", "",
        "## Why",
        "> The founder's rule (2026-12-16): learn from the channels that win, every day, and put it into the"
        " pipeline; our own A/B numbers keep the final say.", "",
        f"Claim it with `python tools/tickets.py claim <n> --role {ROLE}` before starting."])


def ensure(hub: Any, root: Path, pol: dict[str, Any], open_tickets: list[dict[str, Any]],
           brand: str = BRAND, today: date | None = None) -> list[str]:
    """Open the day's watch ticket when it is due; one line per action."""
    if ((pol.get("roles") or {}).get(ROLE) or {}).get("enabled") is not True:
        return []
    today = today or datetime.now(timezone.utc).date()
    if (root / "data" / brand / "competitors" / f"{today.isoformat()}.json").exists():
        return ["competitors: today's sweep is done"]
    if any(f"role:{ROLE}" in _labels(t) and LABEL in _labels(t) for t in open_tickets):
        return ["competitors: a watch ticket is already open"]
    made = hub.api("issues", "-X", "POST", payload={"title": f"Competitor watch {today.isoformat()}",
                                                    "body": body(brand, today),
                                                    "labels": ["ticket", f"role:{ROLE}", LABEL]})
    hub.record(made["number"], ROLE, "opened", "daily competitor watch", to=ROLE)
    return [f"competitors: opened #{made['number']} for role:{ROLE}"]


def main(argv: list[str] | None = None) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import approval  # noqa: E402
    import heartbeat  # noqa: E402
    import tickets  # noqa: E402

    ap = argparse.ArgumentParser(description="Open the format-analyst's daily competitor watch ticket")
    ap.add_argument("cmd", choices=["ensure"])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    pol = heartbeat.policy(ROOT)
    if a.dry_run:
        on = ((pol.get("roles") or {}).get(ROLE) or {}).get("enabled") is True
        print(f"role {ROLE} {'on' if on else 'not hired or off'}")
        return 0
    hub = tickets.Hub(approval.repo_name(ROOT))
    print("\n".join(ensure(hub, ROOT, pol, hub.tickets("open"))) or f"role {ROLE} is not hired or is off")
    return 0


if __name__ == "__main__":
    sys.exit(main())
