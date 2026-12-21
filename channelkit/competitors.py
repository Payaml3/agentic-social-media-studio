"""Competitor watch for the format-analyst: what the best faceless science Shorts do, every day, with numbers.

  python -m channelkit competitors            # sweep the watched channels and the niche, write today's file
  python -m channelkit competitors --lessons  # the lessons ledger and what each may do now (the churn guard)

Two parts:

1. The sweep (`sweep`): for each channel in brands/<brand>/competitors.json, its recent Shorts (3 minutes or
   less) with views, length, title shape, posting rate and each Short's outlier score (views / the channel's own
   median); plus this week's breakout Shorts in the niche from search. Every number comes from the YouTube Data
   API with the video's link as its source. Writes data/<brand>/competitors/<date>.json. YouTube blocks video
   downloads from the cloud, so pacing (cuts per second) and frame-level looks are not measured here: the agent
   reads them from the page or marks them as estimates.

2. The lessons ledger (data/<brand>/format-lessons.json) and its guard (`guard`). A lesson is a concrete change to
   how we make Shorts ("no end card", "a person at frame 0"), with its evidence. The guard decides what the
   analyst may do with it today, so the pipeline doesn't churn and never fights the publisher-analyst's A/B tests
   (data/<brand>/experiments.json):
   - watching: not enough evidence yet (needs MIN_SOURCES videos from MIN_CHANNELS channels, seen on MIN_DAYS
     different sweeps)
   - wait: an experiment in the same area is still measuring, or another competitor lesson is still on trial
   - blocked: we already tried this area and undid it, the lesson contradicts a change we kept, or it needs the
     founder (spend, posting rate)
   - ready: apply it by pull request and register it as a new experiment, so our own numbers judge it
   - applied / dropped: done

Needs YOUTUBE_API_KEY (read-only, free; a sweep uses about 700 of the 10,000 daily quota units).
"""
from __future__ import annotations

import json
import re
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import config
from .trends import Fetch, _chunks, _http, channel_median, on_brand

SHORT_MAX_S = 180          # YouTube Shorts can be up to 3 minutes
RECENT = 30                # uploads read per channel
BREAKOUT_DAYS = 7
BREAKOUT_MIN_VIEWS = 100_000
KNOWLEDGE = "/m/01k8wb"    # YouTube's "Knowledge" topic: keeps gaming, vlogs and street interviews out of breakouts
MIN_SOURCES, MIN_CHANNELS, MIN_DAYS = 3, 2, 2

AREAS = ("hook", "length", "ending", "pacing", "visuals", "captions", "voice", "titles", "topics", "cadence")
# How an experiment's change text maps to areas, when it names none itself (experiments.json "areas").
AREA_WORDS = {
    "hook": ("hook", "first 3", "0:00", "frame 0", "opening", "first shot"),
    "length": (" s,", " s ", "seconds", "length", "shorter", "longer", "answer within"),
    "ending": ("loop", "end card", "ending", "outro"),
    "pacing": ("shots", "cuts", "pace", "pacing"),
    "visuals": ("sig in", "3d", "realistic", "person", "visual", "x-ray", "cut-away"),
    "captions": ("caption", "subtitle"),
    "voice": ("voice", "narrat"),
    "titles": ("video title", "titles", "emoji"),
    "topics": ("topic",),
    "cadence": ("per day", "a day", "slot", "cadence"),
}
FOUNDER_AREAS = {"cadence"}   # the posting rate lives in brands/*/config.yaml caps: the founder's call
MAX_RUNNING = 3               # experiments measured at once; more and no verdict can be trusted
# Founder 2026-12-20: retention is the main goal. A hook or visuals lesson is judged on stayed to watch (the first
# seconds); every other area but titles, topics and cadence on the average % of the Short watched.
METRIC = {"titles": "views", "topics": "views", "cadence": "views", "hook": "stayed_pct", "visuals": "stayed_pct"}

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
QWORD = re.compile(r"^(why|how|what|when|where|which|who|does|do|is|are|can)\b", re.I)


# --- the sweep ------------------------------------------------------------------------------------------------

def seconds(iso: str) -> int:
    """ISO 8601 duration (PT1M5S) to seconds."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def title_shape(titles: list[str]) -> dict[str, Any]:
    """How titles are written: share with an emoji, ending in '?', opening with a question word, saying 'you'."""
    n = len(titles)
    if not n:
        return {"n": 0}
    share = lambda f: round(sum(1 for t in titles if f(t)) / n, 2)  # noqa: E731
    return {"n": n, "emoji": share(lambda t: bool(EMOJI.search(t))), "question_mark": share(lambda t: "?" in t),
            "question_word_first": share(lambda t: bool(QWORD.match(t.strip()))),
            "says_you": share(lambda t: bool(re.search(r"\byou(r)?\b", t, re.I))),
            "median_words": statistics.median(len(t.split()) for t in titles)}


def _videos(ids: list[str], fetch: Fetch) -> list[dict[str, Any]]:
    out = []
    for part in _chunks(ids):
        res = fetch("videos", {"part": "snippet,statistics,contentDetails", "id": ",".join(part), "maxResults": 50})
        for it in res.get("items", []):
            sn, st = it["snippet"], it.get("statistics", {})
            out.append({"id": it["id"], "title": sn["title"], "channel": sn["channelTitle"], "channel_id": sn["channelId"],
                        "published": sn["publishedAt"], "seconds": seconds(it.get("contentDetails", {}).get("duration", "")),
                        "views": int(st.get("viewCount", 0) or 0), "likes": int(st.get("likeCount", 0) or 0),
                        "comments": int(st.get("commentCount", 0) or 0),
                        "source": f"https://www.youtube.com/shorts/{it['id']}"})
    return out


def _per_day(published: list[str], now: datetime, days: int = 14) -> float:
    since = now - timedelta(days=days)
    n = sum(1 for p in published if datetime.fromisoformat(p.replace("Z", "+00:00")) >= since)
    return round(n / days, 2)


def channel_profile(handle: str, fetch: Fetch, now: datetime, recent: int = RECENT) -> dict[str, Any]:
    ch = fetch("channels", {"part": "snippet,statistics,contentDetails", "forHandle": handle})
    items = ch.get("items", [])
    if not items:
        return {"handle": handle, "error": "channel not found"}
    c = items[0]
    uploads = c["contentDetails"]["relatedPlaylists"]["uploads"]
    pl = fetch("playlistItems", {"part": "contentDetails", "playlistId": uploads, "maxResults": recent})
    vids = _videos([i["contentDetails"]["videoId"] for i in pl.get("items", [])], fetch)
    shorts = [v for v in vids if 0 < v["seconds"] <= SHORT_MAX_S]
    med = statistics.median(v["views"] for v in shorts) if shorts else 0
    for v in shorts:
        v["outlier"] = round(v["views"] / med, 2) if med else None
    top = sorted(shorts, key=lambda v: -v["views"])[:5]
    return {"handle": handle, "name": c["snippet"]["title"], "channel_id": c["id"],
            "subscribers": int(c.get("statistics", {}).get("subscriberCount", 0) or 0),
            "recent_uploads": len(vids), "recent_shorts": len(shorts),
            "shorts_per_day_14d": _per_day([v["published"] for v in shorts], now),
            "median_views": int(med), "median_seconds": statistics.median(v["seconds"] for v in shorts) if shorts else None,
            "titles": title_shape([v["title"] for v in shorts]),
            "top": [{k: v[k] for k in ("title", "views", "outlier", "seconds", "published", "source")} for v in top]}


def niche_breakouts(queries: list[str], fetch: Fetch, now: datetime, days: int = BREAKOUT_DAYS,
                    min_views: int = BREAKOUT_MIN_VIEWS, top: int = 15) -> list[dict[str, Any]]:
    after = (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids: list[str] = []
    for q in queries:
        res = fetch("search", {"part": "id", "type": "video", "q": q, "order": "viewCount", "maxResults": 25,
                               "publishedAfter": after, "videoDuration": "short", "relevanceLanguage": "en",
                               "topicId": KNOWLEDGE, "safeSearch": "strict"})
        ids += [it["id"]["videoId"] for it in res.get("items", []) if it["id"]["videoId"] not in ids]
    vids = [v for v in _videos(ids, fetch)
            if 0 < v["seconds"] <= SHORT_MAX_S and v["views"] >= min_views and on_brand(v["title"])]
    vids.sort(key=lambda v: -v["views"])
    vids = vids[:top]
    medians: dict[str, tuple[float, int]] = {}
    for v in vids:
        if v["channel_id"] not in medians:
            medians[v["channel_id"]] = channel_median(v["channel_id"], fetch)
        med, _ = medians[v["channel_id"]]
        v["channel_median"] = int(med)
        v["outlier"] = round(v["views"] / med, 2) if med else None
    return [{k: v[k] for k in ("title", "channel", "views", "channel_median", "outlier", "seconds", "published", "source")}
            for v in vids]


def signals(channels: list[dict[str, Any]], breakouts: list[dict[str, Any]], ours: dict[str, Any] | None) -> dict[str, Any]:
    """The numbers a lesson can cite: what the winners' Shorts look like, next to ours."""
    winners = [t for c in channels for t in c.get("top", [])] + breakouts
    secs = [w["seconds"] for w in winners if w.get("seconds")]
    out = {"winning_shorts": len(winners),
           "median_seconds": statistics.median(secs) if secs else None,
           "seconds_range": [min(secs), max(secs)] if secs else None,
           "titles": title_shape([w["title"] for w in winners]),
           "shorts_per_day": {c["handle"]: c.get("shorts_per_day_14d") for c in channels if "error" not in c}}
    if ours and "error" not in ours:
        out["ours"] = {"median_seconds": ours.get("median_seconds"), "titles": ours.get("titles"),
                       "shorts_per_day": ours.get("shorts_per_day_14d"), "median_views": ours.get("median_views")}
    return out


def watchlist(slug: str | None = None) -> dict[str, Any]:
    p = config.BRANDS / (slug or config.brand()) / "competitors.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"channels": [], "niche_queries": []}


def sweep(fetch: Fetch | None = None, now: datetime | None = None, slug: str | None = None) -> dict[str, Any]:
    fetch = fetch or _http
    now = now or datetime.now(timezone.utc)
    wl = watchlist(slug)
    channels = [channel_profile(c["handle"], fetch, now) for c in wl.get("channels", [])]
    breakouts = niche_breakouts(wl.get("niche_queries", []), fetch, now)
    own = (config.load_brand(slug or config.brand()).get("channel") or {}).get("handle")
    ours = channel_profile(own, fetch, now) if own else None
    sig = signals(channels, breakouts, ours)
    return {"as_of": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "method": "YouTube Data API v3: recent uploads of each watched channel (Shorts = 3 min or less), outlier ="
                      " views / the channel's median; breakouts = this week's most-viewed niche Shorts",
            "channels": channels, "breakouts": breakouts, "ours": ours, "signals": sig,
            "summary": auto_summary(sig, channels, breakouts),
            "lessons_today": []}


def auto_summary(sig: dict[str, Any], channels: list[dict[str, Any]], breakouts: list[dict[str, Any]]) -> str:
    """One plain line for the dashboard. The analyst replaces it with its own takeaway after reading the day."""
    best = max(breakouts, key=lambda b: b.get("outlier") or 0, default=None)
    parts = []
    if sig.get("median_seconds"):
        parts.append(f"winning Shorts run a median {sig['median_seconds']:.0f} s")
        mine = (sig.get("ours") or {}).get("median_seconds")
        if mine:
            parts[-1] += f" (ours {mine:.0f} s)"
    t = sig.get("titles") or {}
    if t.get("n"):
        parts.append(f"{t['emoji']:.0%} of their titles have an emoji, {t['question_mark']:.0%} end in '?'")
    if best:
        parts.append(f"breakout of the week: \"{best['title']}\" by {best['channel']}, {best['views']:,} views"
                     + (f", {best['outlier']}x its channel" if best.get("outlier") else ""))
    return "; ".join(parts) + "." if parts else "No data today."


def write(result: dict[str, Any]) -> str:
    d = config.data_dir() / "competitors"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{result['as_of'][:10]}.json"
    f.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return str(f.relative_to(config.ROOT))


def latest(data_dir: Path) -> dict[str, Any] | None:
    files = sorted((data_dir / "competitors").glob("20*.json"))
    if not files:
        return None
    try:
        return json.loads(files[-1].read_text(encoding="utf-8"))
    except ValueError:
        return None


# --- the lessons ledger and its guard ----------------------------------------------------------------------------

def lessons_path(data_dir: Path) -> Path:
    return data_dir / "format-lessons.json"


def load_lessons(data_dir: Path) -> dict[str, Any]:
    p = lessons_path(data_dir)
    if not p.exists():
        return {"lessons": []}
    return json.loads(p.read_text(encoding="utf-8"))


def areas_of(exp: dict[str, Any]) -> set[str]:
    if exp.get("areas"):
        return set(exp["areas"])
    text = " " + str(exp.get("change", "")).lower() + " "
    return {a for a, words in AREA_WORDS.items() if any(w in text for w in words)}


def evidence_count(lesson: dict[str, Any]) -> tuple[int, int, int]:
    ev = lesson.get("evidence") or []
    sources = {e.get("source") for e in ev if e.get("source")}
    chans = {e.get("channel") for e in ev if e.get("channel")}
    days = {str(e.get("seen", ""))[:10] for e in ev if e.get("seen")}
    return len(sources), len(chans), len(days)


# Founder 2026-12-18: at most 2 changes on trial at once. Experiments that start on the same day share one set of
# Shorts, so they count as one trial (tools/learn.py MAX_TRIALS says the same).
MAX_TRIALS = 2


def running_trials(experiments: list[dict[str, Any]]) -> list[str]:
    """The start dates of the running experiments: one trial per date."""
    return sorted({str(e.get("from", "")) for e in experiments if e.get("status") == "running"})


def guard(lesson: dict[str, Any], experiments: list[dict[str, Any]], lessons: list[dict[str, Any]]) -> tuple[str, str]:
    """(state, why) for one lesson: watching, wait, blocked, ready, applied or dropped. Pure."""
    if lesson.get("status") in ("applied", "dropped"):
        return lesson["status"], lesson.get("note", "")
    area = lesson.get("area")
    if area not in AREAS:
        return "blocked", f"unknown area {area!r}: use one of {', '.join(AREAS)}"
    if lesson.get("needs_founder") or area in FOUNDER_AREAS:
        return "blocked", "needs the founder (spend, posting rate or budget): put it on a ticket for them"
    by_id = {e.get("id"): e for e in experiments}
    trials = running_trials(experiments)
    if len(trials) >= MAX_TRIALS:
        return "wait", (f"{len(trials)} trials already running (from {', '.join(trials)}); at most {MAX_TRIALS} at once,"
                        " so each verdict says which change did it")
    for eid in lesson.get("contradicts") or []:
        e = by_id.get(eid)
        if e and e.get("status") in ("kept", "running"):
            return "blocked", f"contradicts experiment {eid} ({e.get('status')}): our own numbers win over other channels'"
    for e in experiments:
        if area in areas_of(e) and e.get("status") == "undone" and not lesson.get("retry_of") == e.get("id"):
            return "blocked", f"we tried {area} in {e.get('id')} and undid it; needs the founder to retry"
    n_src, n_ch, n_days = evidence_count(lesson)
    if n_src < MIN_SOURCES or n_ch < MIN_CHANNELS or n_days < MIN_DAYS:
        return "watching", (f"evidence {n_src}/{MIN_SOURCES} videos, {n_ch}/{MIN_CHANNELS} channels,"
                            f" {n_days}/{MIN_DAYS} days")
    for e in experiments:
        if e.get("status") == "running" and area in areas_of(e):
            return "wait", f"experiment {e.get('id')} is still measuring {area}"
    running = [e for e in experiments if e.get("status") == "running"]
    if len(running) >= MAX_RUNNING:
        return "wait", f"{len(running)} experiments are already measuring; at most {MAX_RUNNING} at once"
    trial = [x for x in lessons if x.get("status") == "applied" and x is not lesson
             and str((x.get("applied") or {}).get("experiment", "")).startswith("fa-")
             and (by_id.get((x.get("applied") or {}).get("experiment")) or {}).get("status") == "running"]
    if trial:
        return "wait", f"lesson {trial[0].get('id')} is still on trial; one competitor change at a time"
    return "ready", f"apply by pull request, then add experiment fa-{lesson.get('id')} (metric {METRIC.get(area, 'averageViewPercentage')})"


def experiment_for(lesson: dict[str, Any], today: str) -> dict[str, Any]:
    """The experiments.json entry that puts an applied lesson on trial."""
    return {"id": f"fa-{lesson['id']}", "change": f"{lesson['lesson']} (format-analyst, from competitor evidence)",
            "areas": [lesson["area"]], "from": today, "metric": METRIC.get(lesson["area"], "averageViewPercentage"),
            "goal": "up", "status": "running"}


def ledger_report(data_dir: Path) -> list[dict[str, Any]]:
    ex = json.loads((data_dir / "experiments.json").read_text(encoding="utf-8")) if (data_dir / "experiments.json").exists() else {}
    exps = ex.get("experiments") or []
    lessons = load_lessons(data_dir).get("lessons") or []
    out = []
    for l in lessons:
        state, why = guard(l, exps, lessons)
        out.append({"id": l.get("id"), "area": l.get("area"), "lesson": l.get("lesson"), "state": state, "why": why})
    return out
