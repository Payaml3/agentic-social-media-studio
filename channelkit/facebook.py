"""Post a Short to a Facebook Page as a Reel, through Meta's official Reels Publishing API (Graph API v27.0).

Credentials come from the environment, like YouTube's and TikTok's (repository secrets, never committed):
FB_PAGE_ID and FB_PAGE_ACCESS_TOKEN, each optionally prefixed with the brand
(MY_BRAND_FB_PAGE_ACCESS_TOKEN wins over FB_PAGE_ACCESS_TOKEN). Without them nothing is sent.

The token is a Page access token with pages_show_list, pages_read_engagement and pages_manage_posts. A Page token
made from a long-lived user token does not expire.

Three calls (developers.facebook.com/docs/video-api/guides/reels-publishing):
  1. POST graph.facebook.com/{page}/video_reels upload_phase=start      -> video_id
  2. POST rupload.facebook.com/video-upload/{video_id} (the file bytes)
  3. POST graph.facebook.com/{page}/video_reels upload_phase=finish with the caption, is_ai_generated, and
     video_state=SCHEDULED + scheduled_publish_time (the YouTube slot) or PUBLISHED.
Reels must be 3 to 90 seconds, 9:16, at least 540x960; Meta allows 30 API reels per Page per 24 hours.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import config

VERSION = "v27.0"
GRAPH = f"https://graph.facebook.com/{VERSION}"
RUPLOAD = f"https://rupload.facebook.com/video-upload/{VERSION}"
NEEDS = ("FB_PAGE_ID", "FB_PAGE_ACCESS_TOKEN")
MIN_LEAD_S = 15 * 60          # Facebook schedules no sooner than 10 minutes ahead; under 15 minutes, publish now
MAX_LEAD_S = 29 * 24 * 3600   # and no later than about 30 days ahead


class FacebookError(RuntimeError):
    pass


# Meta's codes for a film that breaks a Reels rule: aspect ratio, resolution, duration, frame rate.
SPEC_CODES = ("1363040", "1363127", "1363128", "1363129")


def spec_refusal(message: str) -> bool:
    return any(code in message for code in SPEC_CODES)


def connected() -> bool:
    return all(config.secret(k) for k in NEEDS)


def credentials() -> dict[str, str]:
    got = {k: config.secret(k) or "" for k in NEEDS}
    missing = [k for k, v in got.items() if not v]
    if missing:
        raise FacebookError(f"missing credentials for brand {config.brand()}: {', '.join(missing)}")
    return got


def _check(resp: Any) -> dict[str, Any]:
    try:
        data = resp.json()
    except ValueError:
        raise FacebookError(f"HTTP {resp.status_code}: {resp.text[:200]}")
    err = data.get("error") if isinstance(data, dict) else None
    if err:
        sub = f"/{err['error_subcode']}" if err.get("error_subcode") else ""
        raise FacebookError(f"{err.get('code')}{sub}: {err.get('message', '')} (fbtrace_id {err.get('fbtrace_id', '')})")
    if resp.status_code >= 400:
        raise FacebookError(f"HTTP {resp.status_code}: {str(data)[:200]}")
    return data


def finish_params(caption: str, ai: bool, publish_at: datetime | None, now: datetime | None = None) -> dict[str, Any]:
    """The publish step's fields: the caption, the AI label, and when it goes public.

    The Reel goes public at the same time as the YouTube Short (the slot the spacing scheduler chose), so Facebook
    keeps the one-at-a-time rhythm. A slot less than 15 minutes away, already past, or none publishes now."""
    now = now or datetime.now(timezone.utc)
    p: dict[str, Any] = {"upload_phase": "finish", "description": caption[:2200], "is_ai_generated": bool(ai)}
    lead = (publish_at - now).total_seconds() if publish_at else 0
    if lead >= MIN_LEAD_S:
        p["video_state"] = "SCHEDULED"
        p["scheduled_publish_time"] = int(min(lead, MAX_LEAD_S) + now.timestamp())
    else:
        p["video_state"] = "PUBLISHED"
    return p


def _post(path: str, token: str, data: dict[str, Any]) -> dict[str, Any]:
    import requests
    form = {k: (str(v).lower() if isinstance(v, bool) else v) for k, v in data.items()}
    r = requests.post(f"{GRAPH}{path}", data={**form, "access_token": token}, timeout=60)
    return _check(r)


def _get(path: str, token: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    import requests
    r = requests.get(f"{GRAPH}{path}", params={**(params or {}), "access_token": token}, timeout=60)
    return _check(r)


def _upload(video_id: str, token: str, path: Path) -> None:
    import requests
    size = path.stat().st_size
    with path.open("rb") as f:
        r = requests.post(f"{RUPLOAD}/{video_id}", data=f, timeout=600, headers={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size),
            "Content-Type": "application/octet-stream"})
    data = _check(r)
    if not data.get("success"):
        raise FacebookError(f"upload not accepted: {str(data)[:200]}")


def wait_uploaded(video_id: str, token: str, sleep: Callable[[float], None] = time.sleep, tries: int = 60) -> dict[str, Any]:
    """Wait until Facebook has the whole file (uploading_phase complete); a processing error stops at once."""
    status: dict[str, Any] = {}
    for _ in range(tries):
        status = _get(f"/{video_id}", token, {"fields": "status"}).get("status", {}) or {}
        for phase in ("uploading_phase", "processing_phase"):
            err = (status.get(phase) or {}).get("error")
            if err:
                raise FacebookError(f"{phase}: {err.get('message', err)}")
        if (status.get("uploading_phase") or {}).get("status") == "complete":
            return status
        sleep(5)
    raise FacebookError(f"upload did not complete: {str(status)[:200]}")


def page_reels(token: str, page_id: str, limit: int = 100) -> list[tuple[str, str]]:
    """(video id, description) of the Page's newest reels, for the duplicate check."""
    data = _get(f"/{page_id}/video_reels", token, {"fields": "id,description", "limit": limit})
    return [(d.get("id", ""), d.get("description", "") or "") for d in data.get("data", [])]


def set_cover(video_id: str, token: str, image: Path) -> None:
    """Make the topic cover (cover.png) the Reel's thumbnail, rather than whatever frame Facebook picks."""
    import requests
    with image.open("rb") as f:
        r = requests.post(f"{GRAPH}/{video_id}/thumbnails", data={"is_preferred": "true", "access_token": token},
                          files={"source": (image.name, f, "image/png")}, timeout=120)
    _check(r)


def post(path: Path, caption: str, ai: bool, publish_at: datetime | None = None,
         cover: Path | None = None) -> dict[str, Any]:
    """Upload one file and publish (or schedule) it as a Reel on the Page. One attempt: Meta's upload has no
    idempotency key, so a retry after a half-finished run could double the Reel; the next publish run decides."""
    c = credentials()
    page, token = c["FB_PAGE_ID"], c["FB_PAGE_ACCESS_TOKEN"]
    start = _post(f"/{page}/video_reels", token, {"upload_phase": "start"})
    video_id = start.get("video_id")
    if not video_id:
        raise FacebookError(f"no video_id from the start call: {str(start)[:200]}")
    _upload(video_id, token, path)
    wait_uploaded(video_id, token)
    params = finish_params(caption, ai, publish_at)
    done = _post(f"/{page}/video_reels", token, {**params, "video_id": video_id})
    if not done.get("success"):
        raise FacebookError(f"publish refused: {done.get('message') or str(done)[:200]}")
    out = {"video_id": video_id, "post_id": done.get("post_id", ""), "video_state": params["video_state"],
           "is_ai_generated": params["is_ai_generated"]}
    if cover is not None:
        try:   # the Reel is already up; a refused cover only means Facebook keeps its own frame
            set_cover(video_id, token, cover)
            out["cover"] = "set"
        except FacebookError as exc:
            out["cover"] = f"not set: {exc}"[:200]
    if "scheduled_publish_time" in params:
        out["publish_at"] = datetime.fromtimestamp(params["scheduled_publish_time"], timezone.utc).isoformat()
    return out


def post_story(path: Path, sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Upload one clip and publish it now as a Page Story (developers.facebook.com/docs/page-stories-api):
    /{page}/video_stories start, the file bytes, then finish. Same token and permissions as the Reels."""
    c = credentials()
    page, token = c["FB_PAGE_ID"], c["FB_PAGE_ACCESS_TOKEN"]
    start = _post(f"/{page}/video_stories", token, {"upload_phase": "start"})
    video_id = start.get("video_id")
    if not video_id:
        raise FacebookError(f"no video_id from the story start call: {str(start)[:200]}")
    _upload(video_id, token, path)
    wait_uploaded(video_id, token, sleep=sleep)
    done = _post(f"/{page}/video_stories", token, {"upload_phase": "finish", "video_id": video_id})
    if not done.get("success"):
        raise FacebookError(f"story publish refused: {done.get('message') or str(done)[:200]}")
    return {"video_id": video_id, "post_id": done.get("post_id", "")}
