"""Post a Short to Instagram as a Reel, through Meta's Instagram Content Publishing API (Instagram API with
Facebook Login, Graph API v27.0).

It reuses the Facebook Page's credentials: the Instagram professional account linked to the Page, reached with the
same Page access token (FB_PAGE_ACCESS_TOKEN), once that token also carries instagram_basic and
instagram_content_publish. The Instagram account id comes from IG_USER_ID when set, else from the Page
(GET /{page}?fields=instagram_business_account). Each name may be prefixed with the brand, like the others.
Without them nothing is sent.

Instagram has no scheduled publishing in the API, so the caller publishes at the slot (channelkit/publish.py).

Four steps (developers.facebook.com/docs/instagram-platform/content-publishing):
  1. POST graph.facebook.com/{ig-user}/media media_type=REELS upload_type=resumable caption ...  -> container id
  2. POST rupload.facebook.com/ig-api-upload/{container} (the file bytes)
  3. GET  /{container}?fields=status_code until FINISHED (ERROR or EXPIRED stop)
  4. POST /{ig-user}/media_publish creation_id={container}                                     -> media id
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable

from . import config
from .facebook import GRAPH, VERSION, FacebookError, _check

RUPLOAD = f"https://rupload.facebook.com/ig-api-upload/{VERSION}"
TOKEN = "FB_PAGE_ACCESS_TOKEN"


class InstagramError(FacebookError):
    pass


def connected() -> bool:
    return bool(config.secret(TOKEN) and (config.secret("IG_USER_ID") or config.secret("FB_PAGE_ID")))


def _post(path: str, token: str, data: dict[str, Any]) -> dict[str, Any]:
    import requests
    form = {k: (str(v).lower() if isinstance(v, bool) else v) for k, v in data.items()}
    return _check(requests.post(f"{GRAPH}{path}", data={**form, "access_token": token}, timeout=60))


def _get(path: str, token: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    import requests
    return _check(requests.get(f"{GRAPH}{path}", params={**(params or {}), "access_token": token}, timeout=60))


def credentials() -> dict[str, str]:
    """The token and the Instagram account id (from IG_USER_ID, else the account linked to the Page)."""
    token = config.secret(TOKEN) or ""
    if not token:
        raise InstagramError(f"missing credentials for brand {config.brand()}: {TOKEN}")
    ig = config.secret("IG_USER_ID") or ""
    if not ig:
        page = config.secret("FB_PAGE_ID") or ""
        if not page:
            raise InstagramError("missing IG_USER_ID (or FB_PAGE_ID to find the linked Instagram account)")
        ig = ((_get(f"/{page}", token, {"fields": "instagram_business_account"})
               .get("instagram_business_account")) or {}).get("id", "")
        if not ig:
            raise InstagramError("no Instagram professional account is linked to the Facebook Page, or the token "
                                 "lacks instagram_basic")
    return {"IG_USER_ID": ig, TOKEN: token}


def container_params(caption: str, ai: bool) -> dict[str, Any]:
    """The Reel container: resumable upload, also shown in the grid, with the caption and Meta's AI label."""
    return {"media_type": "REELS", "upload_type": "resumable", "caption": caption[:2200], "share_to_feed": True,
            "thumb_offset": 0, "is_ai_generated": bool(ai)}   # frame 0 of the Instagram cut is the topic cover


def _upload(container: str, token: str, path: Path) -> None:
    import requests
    size = path.stat().st_size
    with path.open("rb") as f:
        r = requests.post(f"{RUPLOAD}/{container}", data=f, timeout=600, headers={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size),
            "Content-Type": "application/octet-stream"})
    data = _check(r)
    if data.get("success") is False:
        raise InstagramError(f"upload not accepted: {str(data)[:200]}")


def upload_into(container: str, token: str, path: Path) -> None:
    """Send the film into its container. The upload host often answers a Page-token upload with a spurious
    400 ProcessingFailedError while it keeps the file, and a second identical send into the same container
    usually succeeds; one container can only ever become one post, so retrying here cannot double the Reel.
    If the second send also fails, the caller still polls the container: it fails there if the file is missing."""
    for attempt in (1, 2):
        try:
            _upload(container, token, path)
            return
        except FacebookError as exc:
            if "ProcessingFailedError" not in str(exc):
                raise
            if attempt == 2:
                return


def wait_finished(container: str, token: str, sleep: Callable[[float], None] = time.sleep, tries: int = 60) -> str:
    """Wait until Instagram has processed the film (status_code FINISHED); ERROR or EXPIRED stop at once."""
    st: dict[str, Any] = {}
    for _ in range(tries):
        st = _get(f"/{container}", token, {"fields": "status_code,status"})
        code = st.get("status_code", "")
        if code in ("FINISHED", "PUBLISHED"):
            return code
        if code in ("ERROR", "EXPIRED"):
            raise InstagramError(f"processing {code}: {st.get('status', '')}")
        sleep(10)
    raise InstagramError(f"processing did not finish: {str(st)[:200]}")


def recent_media(token: str, ig_user: str, limit: int = 100) -> list[tuple[str, str, str]]:
    """(media id, caption, permalink) of the account's newest posts, for the duplicate check, including Reels
    posted by hand in the app."""
    data = _get(f"/{ig_user}/media", token, {"fields": "id,caption,permalink", "limit": limit})
    return [(d.get("id", ""), d.get("caption", "") or "", d.get("permalink", "") or "") for d in data.get("data", [])]


def _unsupported_ai_field(exc: Exception) -> bool:
    return "is_ai_generated" in str(exc)


def post(path: Path, caption: str, ai: bool, sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Upload one file and publish it now as a Reel. One attempt: a retry after a half-finished run could double the
    Reel; the next run decides, and the account's own posts stop a second upload."""
    c = credentials()
    ig, token = c["IG_USER_ID"], c[TOKEN]
    params = container_params(caption, ai)
    label = "is_ai_generated"
    try:
        made = _post(f"/{ig}/media", token, params)
    except FacebookError as exc:
        if not (ai and _unsupported_ai_field(exc)):
            raise
        # The API version took no AI field: say it in the caption instead, so the disclosure still travels.
        params.pop("is_ai_generated")
        params["caption"] = (caption.rstrip() + "\n\nMade with AI.")[:2200]
        label = "caption"
        made = _post(f"/{ig}/media", token, params)
    container = made.get("id")
    if not container:
        raise InstagramError(f"no container id: {str(made)[:200]}")
    upload_into(container, token, path)
    wait_finished(container, token, sleep=sleep)
    done = _post(f"/{ig}/media_publish", token, {"creation_id": container})
    media = done.get("id")
    if not media:
        raise InstagramError(f"publish refused: {str(done)[:200]}")
    try:
        link = _get(f"/{media}", token, {"fields": "permalink"}).get("permalink", "")
    except FacebookError:
        link = ""
    return {"media_id": media, "container_id": container, "permalink": link, "ai_label": label if ai else "",
            "is_ai_generated": bool(ai)}


def post_story(path: Path, sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Upload one clip and publish it now as a Story (channelkit/stories.py). Stories take no caption; only a
    Business account may publish them through the API. One attempt, like post()."""
    c = credentials()
    ig, token = c["IG_USER_ID"], c[TOKEN]
    made = _post(f"/{ig}/media", token, {"media_type": "STORIES", "upload_type": "resumable"})
    container = made.get("id")
    if not container:
        raise InstagramError(f"no story container id: {str(made)[:200]}")
    upload_into(container, token, path)
    wait_finished(container, token, sleep=sleep)
    done = _post(f"/{ig}/media_publish", token, {"creation_id": container})
    media = done.get("id")
    if not media:
        raise InstagramError(f"story publish refused: {str(done)[:200]}")
    return {"media_id": media, "container_id": container}
