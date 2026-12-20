"""One-time YouTube sign-in on the channel owner's own computer: python -m channelkit youtube-auth

Asks Google for uploads, read-only channel data, YouTube Analytics (yt-analytics.readonly) and comment replies
(youtube.force-ssl, for channelkit/comments.py) in one
refresh token, and prints it once for the owner to paste into the YT_REFRESH_TOKEN GitHub secret.
The client secret is typed hidden; nothing is written to disk.

Google sends the browser back to http://127.0.0.1:8765/ on this computer. A "Desktop app" OAuth
client accepts that as is; a "Web application" client needs that exact URI added under Authorised
redirect URIs first.
"""
from __future__ import annotations

import http.server
import json
import secrets
import urllib.parse
import urllib.request
import webbrowser
from typing import Any, Callable

from .comments import REPLY_SCOPE
from .publish import ANALYTICS_SCOPE, SCOPES

AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
PORT = 8765
REDIRECT_URI = f"http://127.0.0.1:{PORT}/"
ALL_SCOPES = SCOPES + [ANALYTICS_SCOPE, REPLY_SCOPE]


def auth_url(client_id: str, state: str, redirect_uri: str = REDIRECT_URI) -> str:
    q = {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code",
         "scope": " ".join(ALL_SCOPES), "access_type": "offline", "prompt": "consent",
         "include_granted_scopes": "true", "state": state}
    return AUTHORIZE + "?" + urllib.parse.urlencode(q)


def missing_scopes(granted: str) -> list[str]:
    have = set(granted.split())
    return [s for s in ALL_SCOPES if s not in have]


def _wait_for_code(state: str, port: int = PORT) -> str:
    got: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (http.server's name)
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            if q.get("state") == state and (q.get("code") or q.get("error")):
                got.update(q)
            ok = bool(got.get("code"))
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(("Signed in. You can close this tab and go back to the terminal." if ok
                              else "Sign-in did not finish. Go back to the terminal.").encode())

        def log_message(self, *args: Any) -> None:
            pass

    with http.server.HTTPServer(("127.0.0.1", port), Handler) as srv:
        while not got:
            srv.handle_request()
    if got.get("error"):
        raise RuntimeError(f"Google refused the sign-in: {got['error']}")
    return got["code"]


def exchange_code(client_id: str, client_secret: str, code: str, redirect_uri: str = REDIRECT_URI) -> dict[str, Any]:
    body = urllib.parse.urlencode({"code": code, "client_id": client_id, "client_secret": client_secret,
                                   "redirect_uri": redirect_uri, "grant_type": "authorization_code"}).encode()
    with urllib.request.urlopen(urllib.request.Request(TOKEN, data=body), timeout=30) as r:
        return json.loads(r.read())


def sign_in(ask: Callable[[str], str] = input, ask_secret: Callable[[str], str] | None = None,
            say: Callable[[str], None] = print, wait: Callable[[str], str] = _wait_for_code) -> dict[str, Any]:
    import getpass
    ask_secret = ask_secret or getpass.getpass
    client_id = ask("YouTube OAuth client ID (the YT_CLIENT_ID secret): ").strip()
    client_secret = ask_secret("Client secret (YT_CLIENT_SECRET, hidden as you type): ").strip()
    state = secrets.token_urlsafe(16)
    url = auth_url(client_id, state)
    say("\nSign in with the Google account that owns the channel and allow every box:\n")
    say(url)
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001 (no browser here: the printed link still works)
        pass
    code = wait(state)
    tok = exchange_code(client_id, client_secret, code)
    if not tok.get("refresh_token"):
        raise RuntimeError("Google sent no refresh token; run this again (it asks for consent each time)")
    gaps = missing_scopes(tok.get("scope", ""))
    if gaps:
        say("\nWarning: these were not allowed, tick them next time: " + ", ".join(gaps))
    say("\nReplace this GitHub secret (repo Settings > Secrets and variables > Actions):")
    say(f"  YT_REFRESH_TOKEN = {tok['refresh_token']}")
    say("Close this window after copying it.")
    return {"scope": tok.get("scope", ""), "missing": gaps}
