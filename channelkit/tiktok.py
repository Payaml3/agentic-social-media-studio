"""Post to TikTok through the official Content Posting API (Direct Post, push_by_file).

Credentials come from the environment, like YouTube's (repository secrets, never committed):
TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET, TIKTOK_REFRESH_TOKEN, each optionally prefixed with the
brand (MY_BRAND_TIKTOK_REFRESH_TOKEN wins over TIKTOK_REFRESH_TOKEN).

Until TikTok audits the app, it may only post SELF_ONLY to a private account; post() asks
creator_info first and refuses a privacy level the account doesn't offer. Every the mascot video sets
is_aigc=true (the "AI-generated" label, founder 2026-12-11).

One-time sign-in, run by the account owner on their own computer (the secret is typed, never
shown or stored): python -m channelkit tiktok-auth
"""
from __future__ import annotations

import math
import os
import secrets
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable

from . import config

API = "https://open.tiktokapis.com/v2"
AUTHORIZE = "https://www.tiktok.com/v2/auth/authorize/"
REDIRECT_URI = os.environ.get("TIKTOK_REDIRECT_URI", "https://example.com/tiktok/callback.html")
SCOPES = ["user.info.basic", "video.upload", "video.publish"]

MB = 1024 * 1024
CHUNK = 10 * MB  # TikTok: chunks 5 to 64 MB, last chunk up to 128 MB; under 5 MB goes whole.


class TikTokError(RuntimeError):
    pass


def auth_url(client_key: str, state: str | None = None, redirect_uri: str = REDIRECT_URI) -> str:
    q = {"client_key": client_key, "scope": ",".join(SCOPES), "response_type": "code",
         "redirect_uri": redirect_uri, "state": state or secrets.token_urlsafe(16)}
    return AUTHORIZE + "?" + urllib.parse.urlencode(q)


def chunk_plan(size: int, chunk: int = CHUNK) -> tuple[int, int]:
    """(chunk_size, total_chunk_count) as TikTok's FILE_UPLOAD init wants them.

    Files under 5 MB go in one chunk of their own size. Otherwise the count is floor(size/chunk)
    and the remainder rides on the last chunk, which may be up to 128 MB.
    """
    if size <= 0:
        raise TikTokError("empty video file")
    if size < 5 * MB:
        return size, 1
    chunk = min(chunk, size)
    return chunk, max(1, math.floor(size / chunk))


def _check(resp: Any) -> dict[str, Any]:
    try:
        data = resp.json()
    except ValueError:
        raise TikTokError(f"HTTP {resp.status_code}: {resp.text[:200]}")
    err = data.get("error")
    if isinstance(err, dict) and err.get("code") not in (None, "ok"):
        raise TikTokError(f"{err.get('code')}: {err.get('message', '')} (log_id {err.get('log_id', '')})")
    if isinstance(err, str) and err:  # the OAuth endpoint uses a flat shape
        raise TikTokError(f"{err}: {data.get('error_description', '')}")
    if resp.status_code >= 400:
        raise TikTokError(f"HTTP {resp.status_code}: {str(data)[:200]}")
    return data


def _token(form: dict[str, str]) -> dict[str, Any]:
    import requests
    r = requests.post(f"{API}/oauth/token/", data=form, timeout=30,
                      headers={"Content-Type": "application/x-www-form-urlencoded"})
    return _check(r)


def exchange_code(client_key: str, client_secret: str, code: str, redirect_uri: str = REDIRECT_URI) -> dict[str, Any]:
    return _token({"client_key": client_key, "client_secret": client_secret, "code": code,
                   "grant_type": "authorization_code", "redirect_uri": redirect_uri})


def refresh(client_key: str, client_secret: str, refresh_token: str) -> dict[str, Any]:
    return _token({"client_key": client_key, "client_secret": client_secret,
                   "grant_type": "refresh_token", "refresh_token": refresh_token})


def credentials() -> dict[str, str]:
    need = ["TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"]
    got = {k: config.secret(k) or "" for k in need}
    missing = [k for k, v in got.items() if not v]
    if missing:
        raise TikTokError(f"missing credentials for brand {config.brand()}: {', '.join(missing)}")
    return got


def access_token() -> str:
    """A fresh access token. TikTok may rotate the refresh token on every refresh and retire the
    old one, so when TIKTOK_REFRESH_TOKEN_OUT names a file, the newest refresh token is written
    there (never printed) for the workflow to save back to GitHub Secrets."""
    import os
    c = credentials()
    tok = refresh(c["TIKTOK_CLIENT_KEY"], c["TIKTOK_CLIENT_SECRET"], c["TIKTOK_REFRESH_TOKEN"])
    out = os.environ.get("TIKTOK_REFRESH_TOKEN_OUT")
    if out and tok.get("refresh_token"):
        Path(out).write_text(tok["refresh_token"])
    return tok["access_token"]


def _api(token: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    import requests
    r = requests.post(f"{API}{path}", json=body or {}, timeout=60,
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"})
    return _check(r).get("data", {})


def user_info(token: str) -> dict[str, Any]:
    import requests
    r = requests.get(f"{API}/user/info/", params={"fields": "open_id,display_name,avatar_url"}, timeout=30,
                     headers={"Authorization": f"Bearer {token}"})
    return _check(r).get("data", {}).get("user", {})


def creator_info(token: str) -> dict[str, Any]:
    return _api(token, "/post/publish/creator_info/query/")


def post_info(title: str, privacy: str, ai: bool) -> dict[str, Any]:
    return {"title": title[:2200], "privacy_level": privacy, "is_aigc": bool(ai),
            "disable_comment": False, "disable_duet": False, "disable_stitch": False}


def _upload(upload_url: str, path: Path, chunk: int, count: int) -> None:
    import requests
    size = path.stat().st_size
    with path.open("rb") as f:
        for i in range(count):
            start = i * chunk
            end = size - 1 if i == count - 1 else start + chunk - 1
            f.seek(start)
            data = f.read(end - start + 1)
            r = requests.put(upload_url, data=data, timeout=300, headers={
                "Content-Type": "video/mp4", "Content-Length": str(len(data)),
                "Content-Range": f"bytes {start}-{end}/{size}"})
            if r.status_code not in (200, 201, 206):
                raise TikTokError(f"chunk {i + 1}/{count} failed: HTTP {r.status_code} {r.text[:200]}")


def wait(token: str, publish_id: str, sleep: Callable[[float], None] = time.sleep, tries: int = 180) -> dict[str, Any]:
    """Poll until TikTok finishes: PUBLISH_COMPLETE (direct), SEND_TO_USER_INBOX (draft), or FAILED."""
    data: dict[str, Any] = {}
    for _ in range(tries):
        data = _api(token, "/post/publish/status/fetch/", {"publish_id": publish_id})
        if data.get("status") in ("PUBLISH_COMPLETE", "SEND_TO_USER_INBOX", "FAILED"):
            return data
        sleep(5)
    return data


def post(path: Path, title: str, ai: bool, privacy: str = "SELF_ONLY", token: str | None = None) -> dict[str, Any]:
    """Direct Post one video file. Returns publish_id and TikTok's final status."""
    token = token or access_token()
    info = creator_info(token)
    options = info.get("privacy_level_options") or []
    if privacy not in options:
        raise TikTokError(f"privacy {privacy} not offered for this account (options: {', '.join(options) or 'none'})")
    size = path.stat().st_size
    chunk, count = chunk_plan(size)
    init = _api(token, "/post/publish/video/init/", {
        "post_info": post_info(title, privacy, ai),
        "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}})
    _upload(init["upload_url"], path, chunk, count)
    status = wait(token, init["publish_id"])
    return {"publish_id": init["publish_id"], "creator": info.get("creator_username", ""),
            "privacy": privacy, "is_aigc": bool(ai), "status": status.get("status"),
            "fail_reason": status.get("fail_reason", "")}


def sign_in(ask: Callable[[str], str] = input, ask_secret: Callable[[str], str] | None = None,
            say: Callable[[str], None] = print) -> dict[str, Any]:
    """Interactive one-time sign-in on the owner's computer. Prints the refresh token once, for
    the owner to paste into GitHub Secrets; nothing is written to disk."""
    import getpass
    ask_secret = ask_secret or getpass.getpass
    key = ask("TikTok client key: ").strip()
    say("\nOpen this link, sign in with the channel's TikTok account and allow access:\n")
    say(auth_url(key))
    say("\nThe callback page then shows a one-time code. It expires within minutes.")
    code = urllib.parse.unquote(ask("Paste the code: ").strip())
    secret = ask_secret("TikTok client secret (hidden as you type): ").strip()
    tok = exchange_code(key, secret, code)
    who = user_info(tok["access_token"])
    say(f"\nSigned in as {who.get('display_name', '?')}. Scopes: {tok.get('scope', '')}")
    say("Add these GitHub secrets (repo Settings > Secrets and variables > Actions):")
    say("  TIKTOK_CLIENT_KEY      = the client key above")
    say("  TIKTOK_CLIENT_SECRET   = the client secret you typed")
    say(f"  TIKTOK_REFRESH_TOKEN   = {tok['refresh_token']}")
    say(f"The refresh token lasts {int(tok.get('refresh_expires_in', 0)) // 86400} days. Close this window after copying it.")
    return {"display_name": who.get("display_name", ""), "scope": tok.get("scope", "")}


def draft(path: Path, token: str | None = None) -> dict[str, Any]:
    """Upload one video as a draft to the creator's TikTok inbox (video.upload; no audit needed for
    public posts). TikTok's inbox upload takes no caption or AI flag: the creator adds the caption,
    switches on the AI-generated label and posts from the TikTok app."""
    token = token or access_token()
    size = path.stat().st_size
    chunk, count = chunk_plan(size)
    init = _api(token, "/post/publish/inbox/video/init/", {
        "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}})
    _upload(init["upload_url"], path, chunk, count)
    status = wait(token, init["publish_id"])
    return {"publish_id": init["publish_id"], "mode": "draft", "status": status.get("status"),
            "fail_reason": status.get("fail_reason", "")}
