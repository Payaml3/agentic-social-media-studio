"""The live half of the channel dashboard, as a Vercel function (Python 3 standard library only).

The dashboard workflow copies this file to `.dashboard/api/live.py`. GET /api/live answers, fresh from GitHub:
each agent's open tickets (working, blocked, waiting), the pull requests waiting for the founder, the ones
merged lately, and the latest run of every workflow (running, passed or failed, and the runner it ran on). The page
asks every minute and redraws the agent graph, the production pipeline and the activity list without a rebuild.

It reads GitHub with S2S_GITHUB_TOKEN, a fine-grained token for this one repository with read-only Issues,
Pull requests, Actions and Metadata (without Actions it still works, minus the run status), which the founder adds as an environment variable on the Vercel project. It only
sends GET requests. Vercel's cache keeps one answer for a minute, so GitHub is asked at most once a minute however
many tabs are open. The whole deploy sits behind Vercel Authentication. The build also imports `tickets()` from
here for the built page, using the workflow's own read-only token.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler
from typing import Any

TOKEN = "S2S_GITHUB_TOKEN"
REPO = ""   # the dashboard build sets this to the repository it runs in
CACHE_SECONDS = 60


def _get(path: str, token: str) -> Any:
    req = urllib.request.Request("https://api.github.com/repos/" + path, method="GET",
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                          "User-Agent": "channel-dashboard"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def tickets(repo: str, token: str) -> dict[str, Any]:
    """Agent tickets per role (tools/tickets.py labels: ticket, role:<id>, claimed, blocked)."""
    out: dict[str, Any] = {}
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%d")
    for state, since in (("open", ""), ("closed", week_ago)):
        items = _get(f"{repo}/issues?labels=ticket&state={state}&per_page=100"
                     + (f"&since={since}T00:00:00Z" if since else ""), token)
        for it in items:
            if "pull_request" in it:
                continue
            labels = [lb.get("name", "") for lb in it.get("labels", [])]
            role = next((lb[5:] for lb in labels if lb.startswith("role:")), "")
            if not role:
                continue
            e = out.setdefault(role, {"open": 0, "claimed": 0, "blocked": 0, "done_7d": 0, "now": ""})
            if state == "open":
                e["open"] += 1
                if "blocked" in labels:
                    e["blocked"] += 1
                elif "claimed" in labels:
                    e["claimed"] += 1
                    e["now"] = e["now"] or str(it.get("title", ""))[:90]
            else:
                e["done_7d"] += 1
    return out


def _pr(p: dict[str, Any]) -> dict[str, Any]:
    return {"number": p.get("number"), "title": str(p.get("title", ""))[:120], "url": p.get("html_url", ""),
            "branch": (p.get("head") or {}).get("ref", ""), "draft": bool(p.get("draft")),
            "updated": p.get("updated_at", ""), "merged": p.get("merged_at") or ""}


def runs(repo: str, token: str, jobs: bool = True) -> dict[str, Any]:
    """The latest run of each workflow, keyed by its file name (e.g. publish.yml), with the runner its first job used."""
    out: dict[str, Any] = {}
    data = _get(f"{repo}/actions/runs?per_page=60", token)
    for r in (data.get("workflow_runs") if isinstance(data, dict) else None) or []:
        name = str(r.get("path", "")).split("/")[-1].split("@")[0]
        if not name or (name in out and not (out[name]["conclusion"] == "skipped" and r.get("conclusion") != "skipped")):
            continue   # newest first; a run whose jobs were all skipped (nothing to do) gives way to the last real one
        out[name] = {"status": r.get("status", ""), "conclusion": r.get("conclusion") or "",
                     "at": r.get("updated_at") or r.get("created_at") or "", "event": r.get("event", ""),
                     "url": r.get("html_url", ""), "title": str(r.get("display_title", ""))[:90],
                     "id": r.get("id"), "runner": "", "labels": []}
    if jobs:
        for e in out.values():
            try:
                js = _get(f"{repo}/actions/runs/{e['id']}/jobs?per_page=5", token).get("jobs", [])
            except (urllib.error.URLError, OSError, ValueError):
                continue
            j = next((j for j in js if j.get("runner_name")), js[0] if js else {})
            e["runner"] = str(j.get("runner_name") or "")
            e["labels"] = [str(x) for x in (j.get("labels") or [])][:4]
    return out


def answer(repo: str = REPO, token: str | None = None) -> dict[str, Any]:
    token = (token if token is not None else os.environ.get(TOKEN, "")).strip()
    if not token:
        return {"ok": False, "why": f"{TOKEN} isn't set on the Vercel project"}
    open_prs = _get(f"{repo}/pulls?state=open&per_page=50", token)
    closed = _get(f"{repo}/pulls?state=closed&sort=updated&direction=desc&per_page=20", token)
    try:
        wf_runs: dict[str, Any] | None = runs(repo, token)
    except (urllib.error.URLError, OSError, ValueError):
        wf_runs = None   # the token has no Actions read: everything else still shows
    return {"ok": True, "at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "tickets": tickets(repo, token), "runs": wf_runs,
            "open_prs": [_pr(p) for p in open_prs],
            "merged": [_pr(p) for p in closed if p.get("merged_at")][:10]}


class handler(BaseHTTPRequestHandler):  # noqa: N801 - the name Vercel's Python runtime looks for
    def do_GET(self) -> None:  # noqa: N802
        try:
            body = answer()
        except Exception as exc:  # noqa: BLE001 - the page keeps its built data and says why
            body = {"ok": False, "why": f"the live function failed ({type(exc).__name__})"}
        raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "private, no-store")
        if body.get("ok"):
            self.send_header("Vercel-CDN-Cache-Control", f"max-age={CACHE_SECONDS}")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.end_headers()
        self.wfile.write(raw)
