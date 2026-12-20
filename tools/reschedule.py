"""Move already-scheduled Shorts onto the current London slots (founder 2026-12-19).

When publishing.short_slots_local (or short_slots_weekend_local) changes, Shorts that were uploaded before the
change keep their old publishAt. This moves each one that no longer sits on a slot to a free slot on the same
London day (so the daily cap and the order of days stay as they were), at least publishing.min_gap_hours from every
other video and the Friday long slot, and at least 20 minutes ahead.

It changes YouTube's publishAt, the Facebook Reel's scheduled time, and publish.json / facebook.json. Instagram and
the Stories follow publish.json on their next run; TikTok goes up as a draft the founder posts, so it has no time.
A Short with no free slot on its day is left alone and listed.

  python tools/reschedule.py [--brand my-brand] [--live]   # dry run unless --live
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from channelkit import config, policy, publish

LEAD = timedelta(minutes=20)


def _slots_for(day, pub: dict[str, Any]) -> list[str]:
    weekend = pub.get("short_slots_weekend_local")
    return sorted(weekend if weekend and day.weekday() >= 5 else pub.get("short_slots_local") or [])


def plan(now: datetime | None = None) -> list[dict[str, Any]]:
    """[{video, from, to}] for each scheduled Short off the current slots; to is None when its day has no free slot."""
    from zoneinfo import ZoneInfo

    pub = config.load()["publishing"]
    if not pub.get("short_slots_local"):
        return []
    tz = ZoneInfo(pub.get("timezone") or "UTC")
    gap = timedelta(hours=float(pub.get("min_gap_hours", 0)))
    now = now or datetime.now(timezone.utc)
    moved: dict[str, datetime] = {}
    out = []
    shorts = [v for v in policy.all_videos() if v.kind == "short" and v.stage == "scheduled"]
    for v in sorted(shorts, key=lambda x: policy._publish_time(x) or now):
        at = policy._publish_time(v)
        if not at or at <= now + LEAD:
            continue
        local = at.astimezone(tz)
        if local.strftime("%H:%M") in _slots_for(local.date(), pub):
            continue
        busy = [moved.get(x.id, t) for x in policy.all_videos() if x.id != v.id and x.stage in {"scheduled", "live"}
                and (t := policy._publish_time(x))]
        long_at = publish._long_slot_on(local.date(), pub)
        to = None
        for s in _slots_for(local.date(), pub):
            hh, mm = (int(p) for p in s.split(":"))
            d = local.date()
            cand = datetime(d.year, d.month, d.day, hh, mm, tzinfo=tz).astimezone(timezone.utc)
            if cand <= now + LEAD:
                continue
            if not [b for b in busy + ([long_at] if long_at else []) if abs(b - cand) < gap]:
                to = cand
                break
        if to:
            moved[v.id] = to
        out.append({"video": v, "from": at, "to": to})
    return out


_move_youtube = publish.move_youtube   # shared with the old-style swap (channelkit/publish.py)
_move_facebook = publish.move_facebook


def run(live: bool) -> list[dict[str, Any]]:
    report = []
    # videos.update needs youtube.force-ssl (the comment replies already use it), not the upload scopes
    yt = publish._youtube(publish.SCOPES + [publish.FORCE_SSL]) if live else None
    for item in plan():
        v, to = item["video"], item["to"]
        row: dict[str, Any] = {"video": v.id, "from": item["from"].isoformat(), "to": to.isoformat() if to else None}
        if not to:
            row["note"] = "no free slot on its day; left as it is"
        elif live:
            pub = v.read("publish.json", {}) or {}
            _move_youtube(yt, pub["youtube_id"], to)
            pub["publish_at"] = to.isoformat()
            pub["rescheduled_from"] = item["from"].isoformat()
            v.write("publish.json", pub)
            row["youtube"] = "moved"
            fb = v.read("facebook.json", None)
            if fb and fb.get("video_state") == "SCHEDULED":
                row["facebook"] = _move_facebook(fb, to)
                if row["facebook"] == "moved":
                    fb["publish_at"] = to.isoformat()
                    v.write("facebook.json", fb)
        report.append(row)
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--brand", default=None)
    ap.add_argument("--live", action="store_true", help="really move them (default: dry run)")
    args = ap.parse_args(argv)
    if args.brand:
        config.select(args.brand)
    print(json.dumps({"live": args.live, "moves": run(args.live)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
