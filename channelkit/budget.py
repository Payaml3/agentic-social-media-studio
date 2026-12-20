"""Hard money limits for a brand (config.yaml `budget:`).

Every paid generation is recorded in data/<brand>/spend.jsonl:
  {"at": ISO time, "video": id or "", "credits": 2.1, "what": "narration", "job": "<higgsfield job id>"}
`allow()` is what an agent calls before it spends: it refuses when the video's or the month's cap would be passed.
QA re-checks the video against its cap, so nothing over budget can publish.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from . import config


def caps() -> dict[str, Any]:
    hf = ((config.load().get("budget") or {}).get("higgsfield") or {})
    return {"month": float(hf.get("monthly_credits_cap", 0) or 0), "long": float(hf.get("per_long_max", 0) or 0),
            "short": float(hf.get("per_short_max", 0) or 0), "clips_long": int(hf.get("ai_clips_per_long_max", 0) or 0),
            "clips_short": int(hf.get("ai_clips_per_short_max", 0) or 0)}


def _ledger():
    return config.data_dir() / "spend.jsonl"


def entries() -> list[dict[str, Any]]:
    p = _ledger()
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def month_total(month: str | None = None) -> float:
    month = month or datetime.now(timezone.utc).strftime("%Y-%m")
    return round(sum(e["credits"] for e in entries() if e["at"].startswith(month)), 2)


def video_total(video_id: str) -> float:
    return round(sum(e["credits"] for e in entries() if e.get("video") == video_id), 2)


def video_clips(video_id: str) -> int:
    return sum(1 for e in entries() if e.get("video") == video_id and e.get("what") == "video_clip")


def allow(credits: float, video_id: str = "", kind: str = "long", what: str = "") -> tuple[bool, str]:
    c = caps()
    if c["month"] and month_total() + credits > c["month"]:
        return False, f"monthly cap: {month_total()} + {credits} > {c['month']} credits"
    if video_id:
        cap = c["long"] if kind == "long" else c["short"]
        if cap and video_total(video_id) + credits > cap:
            return False, f"video cap: {video_total(video_id)} + {credits} > {cap} credits"
        if what == "video_clip":
            limit = c["clips_long"] if kind == "long" else c["clips_short"]
            if video_clips(video_id) + 1 > limit:
                return False, f"AI clip cap: {limit} for a {kind} video"
    return True, "within budget"


def record(credits: float, video_id: str = "", what: str = "", job: str = "") -> dict[str, Any]:
    e = {"at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(), "video": video_id,
         "credits": round(float(credits), 3), "what": what, "job": job}
    with _ledger().open("a", encoding="utf-8") as f:
        f.write(json.dumps(e) + "\n")
    return e


def check_video(video_id: str, kind: str) -> dict[str, Any]:
    c = caps()
    cap = c["long"] if kind == "long" else c["short"]
    spent, clips = video_total(video_id), video_clips(video_id)
    limit = c["clips_long"] if kind == "long" else c["clips_short"]
    ok = (not cap or spent <= cap) and clips <= limit
    return {"name": "budget", "ok": ok, "detail": f"{spent} of {cap or 'no cap'} credits, {clips} of {limit} AI clips"}
