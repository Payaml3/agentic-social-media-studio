"""Pull channel and per-video numbers for the dashboard's Channel tab and the analyst agent, plus Studio's audience
breakdowns (countries, ages, gender, devices, traffic sources, subscribed or not, the daily trend).

Writes data/<brand>/channel.json. Needs the same YT_* credentials as the publisher, with a refresh
token that also allows yt-analytics.readonly: make one with `python -m channelkit youtube-auth`.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from . import config
from .video import all_videos



def goal() -> dict[str, Any]:
    g = config.load().get("goal") or {}
    t = g.get("targets") or {}
    return {"statement": g.get("statement", ""), "subscribers": t.get("subscribers", 1000),
            "watch_hours": t.get("watch_hours", 4000), "due": str(g.get("due", ""))}


def pipeline_counts() -> dict[str, int]:
    counts: dict[str, int] = {}
    for v in all_videos():
        counts[v.stage] = counts.get(v.stage, 0) + 1
    return counts


def fetch(days: int = 365) -> dict[str, Any]:
    from googleapiclient.discovery import build

    from .publish import ANALYTICS_SCOPE, SCOPES, _youtube

    yt = _youtube(SCOPES + [ANALYTICS_SCOPE])
    yta = build("youtubeAnalytics", "v2", credentials=yt._http.credentials, cache_discovery=False)
    ch = yt.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]
    end, start = date.today(), date.today() - timedelta(days=days)
    totals = yta.reports().query(ids="channel==MINE", startDate=str(start), endDate=str(end),
                                 metrics="views,estimatedMinutesWatched,averageViewPercentage,subscribersGained").execute()
    base = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained"
    # engagedViews counts the plays that went past the first seconds, so engagedViews / views is close to Studio's
    # "Stayed to watch" for a Short (founder 2026-12-17: the target is 80%). If the API refuses it, keep the rest.
    try:
        per_video = yta.reports().query(ids="channel==MINE", startDate=str(start), endDate=str(end), dimensions="video",
                                        metrics=base + ",engagedViews", sort="-views", maxResults=200).execute()
    except Exception:  # noqa: BLE001 - an HttpError for an unsupported metric must not stop the daily snapshot
        per_video = yta.reports().query(ids="channel==MINE", startDate=str(start), endDate=str(end), dimensions="video",
                                        metrics=base, sort="-views", maxResults=200).execute()
    cols = [c["name"] for c in per_video.get("columnHeaders", [])]
    ids = [r[0] for r in per_video.get("rows", [])]
    return {"statistics": ch, "totals": totals.get("rows", []), "per_video": per_video.get("rows", []),
            "columns": cols, "retention": retention(yta, ids[:RETENTION_VIDEOS], str(start), str(end)),
            "audience": audience(yta, ids[:AUDIENCE_VIDEOS])}


AUDIENCE_DAYS = 28      # Studio's default window: the same numbers the founder sees on the Audience and Content tabs
AUDIENCE_VIDEOS = 8     # the most-viewed Shorts also get their own countries and ages each day

# Founder 2026-12-19: check the entire Studio data (overview, content, audience). Each report is
# one breakdown of the last 28 days. Ages and gender come as viewerPercentage of signed-in viewers with a known age,
# so a small video shows only one or two age groups: read a video's ages only next to its views.
AUDIENCE_REPORTS = {
    "daily": {"dimensions": "day", "metrics": "views,estimatedMinutesWatched,subscribersGained,subscribersLost",
              "sort": "day"},
    "countries": {"dimensions": "country", "metrics": "views,estimatedMinutesWatched,averageViewPercentage",
                  "sort": "-views", "maxResults": 25},
    "ages": {"dimensions": "ageGroup", "metrics": "viewerPercentage"},
    "gender": {"dimensions": "gender", "metrics": "viewerPercentage"},
    "devices": {"dimensions": "deviceType", "metrics": "views,estimatedMinutesWatched"},
    "traffic": {"dimensions": "insightTrafficSourceType", "metrics": "views,estimatedMinutesWatched", "sort": "-views"},
    "subscribed": {"dimensions": "subscribedStatus", "metrics": "views,estimatedMinutesWatched"},
    "content_type": {"dimensions": "creatorContentType", "metrics": "views,estimatedMinutesWatched"},
}
VIDEO_REPORTS = {
    "countries": {"dimensions": "country", "metrics": "views,averageViewPercentage", "sort": "-views", "maxResults": 5},
    "ages": {"dimensions": "ageGroup", "metrics": "viewerPercentage"},
    "traffic": {"dimensions": "insightTrafficSourceType", "metrics": "views", "sort": "-views", "maxResults": 5},
}


def _rows(resp: dict[str, Any]) -> list[dict[str, Any]]:
    cols = [c["name"] for c in resp.get("columnHeaders", [])]
    return [dict(zip(cols, r)) for r in resp.get("rows", [])]


def audience(yta: Any, video_ids: list[str], days: int = AUDIENCE_DAYS, today: date | None = None) -> dict[str, Any]:
    """Studio's Overview, Content and Audience breakdowns for the last `days`, channel-wide and for the top videos.
    A report the API refuses is listed under `errors` and the rest still come through."""
    end = today or date.today()
    start = end - timedelta(days=days)
    out: dict[str, Any] = {"days": days, "start": str(start), "end": str(end), "errors": {}, "videos": {}}
    for name, q in AUDIENCE_REPORTS.items():
        try:
            out[name] = _rows(yta.reports().query(ids="channel==MINE", startDate=str(start), endDate=str(end), **q).execute())
        except Exception as exc:  # noqa: BLE001 - one refused breakdown must not stop the daily snapshot
            out["errors"][name] = str(exc)[:200]
    for vid in video_ids:
        one: dict[str, Any] = {}
        for name, q in VIDEO_REPORTS.items():
            try:
                one[name] = _rows(yta.reports().query(ids="channel==MINE", startDate=str(start), endDate=str(end),
                                                      filters=f"video=={vid}", **q).execute())
            except Exception as exc:  # noqa: BLE001
                out["errors"][f"{vid}/{name}"] = str(exc)[:200]
        out["videos"][vid] = one
    return out


RETENTION_VIDEOS = 30   # the most-viewed videos get a retention curve each day (one query per video)


def retention(yta: Any, ids: list[str], start: str, end: str) -> dict[str, list[list[float]]]:
    """Each video's audience retention curve, the one Studio draws: [share of the video, share of viewers still
    watching] at 100 points (audienceWatchRatio; above 1 when a Short loops). The analyst reads where the curve
    falls hardest and which line of the script was playing there (tools/learn.py, Where viewers leave)."""
    out: dict[str, list[list[float]]] = {}
    for vid in ids:
        try:
            r = yta.reports().query(ids="channel==MINE", startDate=start, endDate=end,
                                    dimensions="elapsedVideoTimeRatio", metrics="audienceWatchRatio",
                                    filters=f"video=={vid};audienceType==ORGANIC", sort="elapsedVideoTimeRatio").execute()
        except Exception:  # noqa: BLE001 - one refused curve must not stop the daily snapshot
            continue
        rows = [[float(x[0]), float(x[1])] for x in r.get("rows", [])]
        if rows:
            out[vid] = rows
    return out


def snapshot(live: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {"as_of": str(date.today()), "pipeline": pipeline_counts(),
                            "goal": goal()}
    if live:
        raw = fetch()
        data["subscribers"] = int(raw["statistics"].get("subscriberCount", 0))
        minutes = raw["totals"][0][1] if raw["totals"] else 0
        data["watch_hours_365d"] = round(minutes / 60, 1)
        data["per_video"] = [dict(zip(raw["columns"], r)) for r in raw["per_video"]]
        data["retention"] = raw.get("retention", {})
        data["audience"] = raw.get("audience", {})
        try:   # Facebook and Instagram Reels of the same Shorts; never stops the YouTube numbers
            from . import social_insights
            data["social"] = social_insights.snapshot([v for v in all_videos() if v.kind == "short"])
        except Exception as exc:  # noqa: BLE001
            data["social"] = {"per_video": [], "errors": {"all": str(exc)[:200]}}
    (config.data_dir() / "channel.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data
