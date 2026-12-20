"""Facebook Page Reels and Instagram Reels numbers, next to YouTube's, for the analyst (founder 2026-12-18: the same
film reaches four audiences, so four times the evidence per Short).

Reads the ids that the publisher recorded (videos/<brand>/<id>/facebook.json `video_id`, instagram.json
`media_id`) and asks the Graph API for each one's lifetime numbers:

- Facebook: GET /{video-id}/video_insights (Reels: blue_reels_play_count, fb_reels_total_plays,
  post_video_avg_time_watched, post_impressions_unique). Needs read_insights on the Page token.
- Instagram: GET /{media-id}/insights (views, reach, likes, comments, shares, saved, ig_reels_avg_watch_time).
  `plays` was retired in 2025 for `views`. Needs instagram_manage_insights.

Meta renames and retires metrics often, so a list that is refused is asked again one metric at a time and each
refusal is kept in `errors` (a missing permission shows there too). A failure here never stops the YouTube snapshot.
"""
from __future__ import annotations

from typing import Any, Callable

FB_METRICS = ["blue_reels_play_count", "fb_reels_total_plays", "post_video_avg_time_watched", "post_impressions_unique"]
IG_METRICS = ["views", "reach", "likes", "comments", "shares", "saved", "ig_reels_avg_watch_time"]

Get = Callable[[str, dict[str, Any]], dict[str, Any]]


def _values(data: dict[str, Any]) -> dict[str, Any]:
    """{metric: lifetime value} from a Graph insights answer."""
    out = {}
    for row in data.get("data") or []:
        vals = row.get("values") or []
        if vals:
            out[row.get("name")] = vals[-1].get("value")
        elif "total_value" in row:
            out[row.get("name")] = (row.get("total_value") or {}).get("value")
    return out


def metrics(get: Get, path: str, names: list[str]) -> tuple[dict[str, Any], dict[str, str]]:
    """All the metrics in one call; when that is refused, one call per metric, so one retired name costs only itself."""
    try:
        return _values(get(path, {"metric": ",".join(names)})), {}
    except Exception:  # noqa: BLE001 - asked again one by one below
        pass
    got, errors = {}, {}
    for n in names:
        try:
            got.update(_values(get(path, {"metric": n})))
        except Exception as exc:  # noqa: BLE001
            errors[n] = str(exc)[:200]
    return got, errors


def collect(videos: list[Any], fb_get: Get | None, ig_get: Get | None) -> dict[str, Any]:
    """Per Short: its Facebook and Instagram numbers, by the video folder id."""
    rows, errors = [], {}
    for v in videos:
        row: dict[str, Any] = {"video": v.id}
        fb = v.read("facebook.json", None) or {}
        if fb_get and fb.get("video_id"):
            got, err = metrics(fb_get, f"/{fb['video_id']}/video_insights", FB_METRICS)
            row["facebook"] = got
            errors.update({f"facebook {k}": e for k, e in err.items()})
        ig = v.read("instagram.json", None) or {}
        if ig_get and ig.get("media_id"):
            got, err = metrics(ig_get, f"/{ig['media_id']}/insights", IG_METRICS)
            row["instagram"] = got
            errors.update({f"instagram {k}": e for k, e in err.items()})
        if len(row) > 1:
            rows.append(row)
    return {"per_video": rows, "errors": errors}


def snapshot(videos: list[Any]) -> dict[str, Any]:
    """Live numbers with the brand's Page token (FB_PAGE_ACCESS_TOKEN); `skipped` when it is not set."""
    from . import config, facebook
    token = config.secret("FB_PAGE_ACCESS_TOKEN") or ""
    if not token:
        return {"skipped": "FB_PAGE_ACCESS_TOKEN is not set", "per_video": [], "errors": {}}

    def get(path: str, params: dict[str, Any]) -> dict[str, Any]:
        return facebook._get(path, token, params)

    return collect(videos, get, get)
