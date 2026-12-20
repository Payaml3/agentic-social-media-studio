"""Trend sweep for the trend-scout: rising questions in the niche, ranked by outlier score.

  python -m channelkit trends                 # default queries for the brand
  python -m channelkit trends --query "why does" --query "how does"

Each video's score is its views as a multiple of its OWN channel's median over that channel's recent uploads
(the same rule as skills/yt-viral/swipe.py), so a small channel's breakout beats a big channel's normal day.
Every number comes from the YouTube Data API, with the video's link as its source.

Needs YOUTUBE_API_KEY (or MY_BRAND_YOUTUBE_API_KEY): a read-only API key from a Google Cloud project
with "YouTube Data API v3" enabled. It reads public data only and costs nothing; a sweep uses about 1,500 of the
free 10,000 daily quota units. Writes data/<brand>/trends/<date>.json.
"""
from __future__ import annotations

import json
import re
import statistics
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from . import config

API = "https://www.googleapis.com/youtube/v3/"
DEFAULT_QUERIES = [
    "why does science explained",
    "why is there a",
    "how does it actually work tech",
    "weird science facts",
    "why do we",
    "what happens if you",
    "the reason why",
    "internet explained",
]
CHANNEL_SAMPLE = 15   # recent uploads per channel for its median
MIN_CHANNEL_VIDEOS = 4

QUESTION = re.compile(r"\b(why|how|what|when|where|which|who|does|do|is|are|can|could|would|will|should)\b|\?", re.I)


def on_brand(title: str) -> bool:
    """An English question title: mostly Latin letters and phrased as a question (why / how / what ... or '?')."""
    letters = [c for c in title if c.isalpha()]
    if not letters or sum(c.isascii() for c in letters) / len(letters) < 0.9:
        return False
    return bool(QUESTION.search(title))


Fetch = Callable[[str, dict[str, Any]], dict[str, Any]]


def _http(endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
    key = config.secret("YOUTUBE_API_KEY")
    if not key:
        raise RuntimeError("YOUTUBE_API_KEY is not set: add a YouTube Data API v3 key as a secret")
    url = API + endpoint + "?" + urllib.parse.urlencode({**params, "key": key})
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def _chunks(xs: list[str], n: int = 50):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def _stats(ids: list[str], fetch: Fetch) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for part in _chunks(ids):
        res = fetch("videos", {"part": "snippet,statistics", "id": ",".join(part), "maxResults": 50})
        for it in res.get("items", []):
            out[it["id"]] = {"title": it["snippet"]["title"], "channel_id": it["snippet"]["channelId"],
                             "channel": it["snippet"]["channelTitle"],
                             "published": it["snippet"]["publishedAt"],
                             "views": int(it.get("statistics", {}).get("viewCount", 0) or 0)}
    return out


def channel_median(channel_id: str, fetch: Fetch) -> tuple[float, int]:
    ch = fetch("channels", {"part": "contentDetails", "id": channel_id})
    items = ch.get("items", [])
    if not items:
        return 0.0, 0
    uploads = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    pl = fetch("playlistItems", {"part": "contentDetails", "playlistId": uploads, "maxResults": CHANNEL_SAMPLE})
    ids = [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
    views = [v["views"] for v in _stats(ids, fetch).values()]
    return (statistics.median(views) if views else 0.0), len(views)


def sweep(queries: list[str] | None = None, days: int = 30, top: int = 20,
          fetch: Fetch | None = None, now: datetime | None = None) -> dict[str, Any]:
    fetch = fetch or _http
    now = now or datetime.now(timezone.utc)
    after = (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    queries = queries or DEFAULT_QUERIES
    found: dict[str, str] = {}
    for q in queries:
        res = fetch("search", {"part": "id", "type": "video", "q": q, "order": "viewCount", "maxResults": 50,
                               "publishedAfter": after, "relevanceLanguage": "en", "safeSearch": "strict"})
        for it in res.get("items", []):
            found.setdefault(it["id"]["videoId"], q)
    videos = _stats(list(found), fetch)
    off = [vid for vid, v in videos.items() if not on_brand(v["title"])]
    for vid in off:
        del videos[vid]
    medians: dict[str, tuple[float, int]] = {}
    ranked, thin = [], []
    for vid, v in videos.items():
        if v["channel_id"] not in medians:
            medians[v["channel_id"]] = channel_median(v["channel_id"], fetch)
        med, n = medians[v["channel_id"]]
        if n < MIN_CHANNEL_VIDEOS or not med:
            thin.append(vid)
            continue
        ranked.append({"title": v["title"], "channel": v["channel"], "views": v["views"],
                       "channel_median": int(med), "outlier": round(v["views"] / med, 2),
                       "published": v["published"], "query": found[vid],
                       "source": f"https://www.youtube.com/watch?v={vid}"})
    ranked.sort(key=lambda r: -r["outlier"])
    return {"as_of": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "window_days": days, "queries": queries,
            "method": "views / median views of the channel's last uploads (YouTube Data API v3)",
            "ranked": ranked[:top], "skipped_thin_channels": len(thin),
            "skipped_off_brand": len(off)}


def write(result: dict[str, Any]) -> str:
    d = config.data_dir() / "trends"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{result['as_of'][:10]}.json"
    f.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return str(f.relative_to(config.ROOT))
