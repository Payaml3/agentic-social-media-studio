"""Film an already-scheduled Short again and replace its old upload (founder 2026-12-20).

Goosebumps and Dragon breath were uploaded with the stock "Before you blame ..., stop" line. Holding or bumping
them only delays the old film. `prepare` sends such a Short back to the Mac's film queue (first in line):
its upload records move into replaced.json, old_style.json and hold.json go, and the stage returns to
fact_checked. When the new film passes QA, publish uploads it as usual; `withdraw` first makes the old YouTube
upload private with no publish time, so it never goes live, and the duplicate check ignores it.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .video import Video

RECORDS = ("publish.json", "facebook.json", "tiktok.json", "instagram.json")
MARKERS = ("old_style.json", "hold.json")


def prepare(v: Video, reason: str, now: datetime | None = None) -> dict[str, Any]:
    """Queue `v` to be filmed again. Keeps every old record in replaced.json."""
    now = now or datetime.now(timezone.utc)
    old: dict[str, Any] = {}
    for name in RECORDS:
        rec = v.read(name, None)
        if rec is not None:
            old[name.removesuffix(".json")] = rec
            (v.dir / name).unlink()
    for name in MARKERS:
        (v.dir / name).unlink(missing_ok=True)
    prior = v.read("replaced.json", {}) or {}
    rounds = prior.get("rounds", [])
    rounds.append({"at": now.isoformat(), "reason": reason, "old": old})
    v.write("replaced.json", {"rounds": rounds})
    if v.stage != "fact_checked":
        v.move("fact_checked", f"film again: {reason}")
    return {"video": v.id, "archived": sorted(old)}


def is_refilm(v: Video) -> bool:
    d = getattr(v, "dir", None)
    return bool(d) and (d / "replaced.json").exists()


def replaced_youtube_ids(v: Video) -> set[str]:
    rec = v.read("replaced.json", {}) or {}
    return {r["old"]["publish"]["youtube_id"] for r in rec.get("rounds", [])
            if (r.get("old") or {}).get("publish", {}).get("youtube_id")}


def withdraw(v: Video, yt) -> list[dict[str, str]]:
    """Make each old YouTube upload of `v` private with no publish time. Needs the youtube.force-ssl scope.
    An upload that is already private and unscheduled, or gone, is left alone."""
    out = []
    for vid in sorted(replaced_youtube_ids(v)):
        got = yt.videos().list(part="status", id=vid).execute().get("items") or []
        if not got:
            out.append({"youtube_id": vid, "state": "not on the channel"})
            continue
        status = got[0]["status"]
        if status.get("privacyStatus") == "public":
            out.append({"youtube_id": vid, "state": "already public: left as it is"})
            continue
        if status.get("privacyStatus") == "private" and not status.get("publishAt"):
            out.append({"youtube_id": vid, "state": "already private"})
            continue
        keep = {k: status[k] for k in ("license", "embeddable", "publicStatsViewable",
                                        "selfDeclaredMadeForKids", "containsSyntheticMedia") if k in status}
        keep["privacyStatus"] = "private"
        yt.videos().update(part="status", body={"id": vid, "status": keep}).execute()
        out.append({"youtube_id": vid, "state": "made private (unscheduled)"})
    return out
