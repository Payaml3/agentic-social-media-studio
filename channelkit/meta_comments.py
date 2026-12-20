"""Comments on the Facebook Page's Reels and the Instagram account's posts, for the comment-reply agent
(founder 2026-12-18: "what about answering comments on Facebook, Instagram and TikTok, automatically?").

channelkit/comments.py runs this next to YouTube: fetch() adds these comments to the same inbox, and post() sends
the agent's replies here by platform. Inbox ids carry the platform ("fb:<id>", "ig:<id>") so they never clash with
YouTube's and state.json keeps them apart.

Both use the Page access token the publishers already use (FB_PAGE_ACCESS_TOKEN, FB_PAGE_ID, IG_USER_ID), once
it also carries these permissions (developers.facebook.com/docs/pages-api/comments-mentions and
developers.facebook.com/docs/instagram-platform/comment-moderation):
- Facebook: pages_read_engagement and pages_read_user_content to read comments, pages_manage_engagement to reply,
  like and hide. Replies come from the Page, never a person.
- Instagram: instagram_basic and instagram_manage_comments to read, reply and hide.
Standard access covers a Page and account we own, so no app review is needed. Without a permission, that platform
is skipped and the run says which permission to add; the others still run.

Spam is hidden, not deleted (reversible in Meta Business Suite); abuse is skipped. Facebook comments that get a
reply are also liked from the Page; Instagram's API has no like for comments.

TikTok is not here: its public API (Login Kit, Content Posting, Display) has no comment endpoints. Replies need a
TikTok Business account and a separate, reviewed TikTok API for Business app.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from collections.abc import Callable

from . import config

Get = Callable[[str, str, dict[str, Any]], dict[str, Any]]
Post = Callable[[str, str, dict[str, Any]], dict[str, Any]]

PLATFORMS = ("facebook", "instagram")
PREFIX = {"facebook": "fb:", "instagram": "ig:"}
NEEDS = {"facebook": ("pages_read_engagement", "pages_manage_engagement"),
         "instagram": ("instagram_basic", "instagram_manage_comments")}
MEDIA_PER_RUN = 15   # newest Reels / posts scanned each run


class NeedsPermission(RuntimeError):
    pass


def _http() -> tuple[Get, Post]:
    from .facebook import _get, _post
    return (lambda p, t, q: _get(p, t, q)), (lambda p, t, d: _post(p, t, d))


def platform_of(cid: str) -> str:
    for name, pre in PREFIX.items():
        if cid.startswith(pre):
            return name
    return "youtube"


def raw_id(cid: str) -> str:
    return cid.split(":", 1)[1] if platform_of(cid) != "youtube" else cid


def token() -> str:
    return config.secret("FB_PAGE_ACCESS_TOKEN") or ""


def connected(platform: str) -> bool:
    if platform == "facebook":
        return bool(token() and config.secret("FB_PAGE_ID"))
    return bool(token() and (config.secret("IG_USER_ID") or config.secret("FB_PAGE_ID")))


def missing_scopes(platform: str, tok: str, get: Get) -> list[str]:
    """The permissions the token lacks for this platform, from debug_token; [] when Meta won't say."""
    try:
        data = get("/debug_token", tok, {"input_token": tok}).get("data") or {}
    except Exception:  # noqa: BLE001
        return []
    scopes = set(data.get("scopes") or [])
    return [s for s in NEEDS[platform] if s not in scopes] if scopes else []


def permission_error(exc: Exception) -> bool:
    m = str(exc)
    return m.startswith(("10:", "10/", "200:", "200/", "283:", "283/")) or "permission" in m.lower()


def _young(when: str, max_age_days: int, now: datetime) -> bool:
    try:
        t = datetime.fromisoformat(when.replace("Z", "+00:00").replace("+0000", "+00:00"))
    except ValueError:
        return True
    return now - t <= timedelta(days=max_age_days)


def facebook_comments(tok: str, page_id: str, st: dict[str, Any], max_age_days: int, get: Get,
                      now: datetime | None = None) -> list[dict[str, Any]]:
    """Top-level comments on the Page's newest Reels that are not the Page's own and have no reply from it."""
    now = now or datetime.now(timezone.utc)
    reels = get(f"/{page_id}/video_reels", tok, {"fields": "id,description", "limit": MEDIA_PER_RUN}).get("data", [])
    out = []
    for r in reels:
        title = (r.get("description") or "").strip().splitlines()[0:1]
        res = get(f"/{r['id']}/comments", tok, {
            "fields": "id,message,from{id,name},created_time,like_count,comments.limit(25){from{id}}",
            "filter": "toplevel", "order": "reverse_chronological", "limit": 50})
        for c in res.get("data", []):
            cid = PREFIX["facebook"] + c.get("id", "")
            if not c.get("id") or cid in st["handled"]:
                continue
            if (c.get("from") or {}).get("id") == page_id:
                continue
            if any((x.get("from") or {}).get("id") == page_id for x in (c.get("comments") or {}).get("data", [])):
                continue
            if not _young(c.get("created_time", ""), max_age_days, now):
                continue
            out.append({"id": cid, "platform": "facebook", "video_id": r["id"], "video_title": title[0] if title else "",
                        "author": (c.get("from") or {}).get("name", ""), "text": (c.get("message") or "")[:1000],
                        "likes": c.get("like_count", 0), "published": c.get("created_time", "")})
    return out


def instagram_user(tok: str, get: Get) -> str:
    ig = config.secret("IG_USER_ID") or ""
    if ig:
        return ig
    page = config.secret("FB_PAGE_ID") or ""
    return ((get(f"/{page}", tok, {"fields": "instagram_business_account"}).get("instagram_business_account"))
            or {}).get("id", "")


def instagram_comments(tok: str, ig_user: str, st: dict[str, Any], max_age_days: int, get: Get,
                       now: datetime | None = None) -> list[dict[str, Any]]:
    """Top-level comments on the account's newest posts that are not its own and have no reply from it."""
    now = now or datetime.now(timezone.utc)
    own = get(f"/{ig_user}", tok, {"fields": "username"}).get("username", "")
    media = get(f"/{ig_user}/media", tok, {"fields": "id,caption", "limit": MEDIA_PER_RUN}).get("data", [])
    out = []
    for m in media:
        title = (m.get("caption") or "").strip().splitlines()[0:1]
        res = get(f"/{m['id']}/comments", tok, {"fields": "id,text,username,timestamp,like_count,replies{username}",
                                                "limit": 50})
        for c in res.get("data", []):
            cid = PREFIX["instagram"] + c.get("id", "")
            if not c.get("id") or cid in st["handled"]:
                continue
            if own and c.get("username") == own:
                continue
            if own and any(x.get("username") == own for x in (c.get("replies") or {}).get("data", [])):
                continue
            if not _young(c.get("timestamp", ""), max_age_days, now):
                continue
            out.append({"id": cid, "platform": "instagram", "video_id": m["id"], "video_title": title[0] if title else "",
                        "author": c.get("username", ""), "text": (c.get("text") or "")[:1000],
                        "likes": c.get("like_count", 0), "published": c.get("timestamp", "")})
    return out


def collect(platform: str, st: dict[str, Any], max_age_days: int, get: Get | None = None) -> list[dict[str, Any]]:
    """This platform's comments to consider; raises NeedsPermission naming what the token lacks."""
    get = get or _http()[0]
    tok = token()
    lacks = missing_scopes(platform, tok, get)
    if lacks:
        raise NeedsPermission(f"{platform}: the Page token lacks {', '.join(lacks)}")
    try:
        if platform == "facebook":
            return facebook_comments(tok, config.secret("FB_PAGE_ID") or "", st, max_age_days, get)
        ig = instagram_user(tok, get)
        if not ig:
            raise NeedsPermission("instagram: no Instagram account is linked to the Page, or the token lacks "
                                  "instagram_basic")
        return instagram_comments(tok, ig, st, max_age_days, get)
    except NeedsPermission:
        raise
    except Exception as e:  # noqa: BLE001
        if permission_error(e):
            need = ", ".join(NEEDS[platform]) + (", pages_read_user_content" if platform == "facebook" else "")
            raise NeedsPermission(f"{platform}: Meta refused ({str(e)[:120]}); the Page token needs {need}") from e
        raise


def hide(cid: str, post: Post | None = None) -> None:
    post = post or _http()[1]
    field = {"is_hidden": "true"} if platform_of(cid) == "facebook" else {"hide": "true"}
    post(f"/{raw_id(cid)}", token(), field)


def reply(cid: str, text: str, post: Post | None = None) -> None:
    """Answer as the Page (Facebook) or the account (Instagram); a Facebook comment that gets a reply is liked too."""
    post = post or _http()[1]
    tok, rid = token(), raw_id(cid)
    if platform_of(cid) == "facebook":
        post(f"/{rid}/comments", tok, {"message": text})
        try:
            post(f"/{rid}/likes", tok, {})
        except Exception:  # noqa: BLE001  a like is a nicety; the reply already went out
            pass
    else:
        post(f"/{rid}/replies", tok, {"message": text})

