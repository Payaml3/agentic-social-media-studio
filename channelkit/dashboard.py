"""The channel dashboard: one static page for every brand in the repo.

It is the whole deployed dashboard: each brand's content pipeline, videos
waiting for approval, QA results, channel numbers against the goal, publishing mode, caps and the kill switch.

The dashboard workflow builds it into .dashboard/ and deploys it to the host in founder/dashboard.json, behind a login (Vercel Authentication or Cloudflare Access). It reads the repo, plus
(when GH_TOKEN is set, as in the workflow) the open agent tickets on GitHub for the agent graph; it holds no
secrets in the page. Every value is shown as text, never as HTML.
"""
from __future__ import annotations

import base64
import html
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import competitors, config, live, system_map
from .video import STAGES, Video

PIPELINE = [s for s in STAGES if s != "rejected"]

# Who picks a video up at each stage: the agent graph shows each agent's tray from this (channelkit/system_map.py).
STAGE_OWNER = system_map.stage_owner()


def _tickets(repo: str) -> dict[str, Any] | None:
    """Open agent tickets per role from GitHub issues, or None when unavailable (no token, offline)."""
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token or "github.com/" not in repo:
        return None
    try:
        return live.tickets(repo.split("github.com/")[1], token)
    except (OSError, ValueError, KeyError, IndexError):
        return None


def _runs(repo: str) -> dict[str, Any] | None:
    """The latest run of each workflow at build time, or None when unavailable. The page then refreshes it live."""
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token or "github.com/" not in repo:
        return None
    try:
        return live.runs(repo.split("github.com/")[1], token)
    except (OSError, ValueError, KeyError, IndexError):
        return None


def _with_heartbeats(roles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The brand's roles with their real schedules from founder/heartbeats.json (what the autopilot runs), plus any
    operating role with its heartbeat on (e.g. the chief of staff) that the brand's roles report to."""
    hb = _read(config.ROOT / "founder" / "heartbeats.json", {})
    beats = hb.get("roles") or {}
    models = (hb.get("autopilot") or {}).get("models") or {}
    out = []
    for r in roles:
        b = beats.get(r["id"])
        out.append({**r, "cron": (b.get("cron") if b else r.get("cron")), "enabled": bool(b.get("enabled")) if b else True,
                    "model": models.get(r["id"], "")})
    have = {r["id"] for r in roles}
    for rid, b in beats.items():
        if rid not in have and b.get("enabled") and any(r.get("reports_to") == rid for r in roles):
            out.append({"id": rid, "title": rid.replace("-", " ").capitalize(), "cron": b.get("cron"), "enabled": True,
                        "model": models.get(rid, ""), "monthly_budget_usd": b.get("monthly_budget_usd"),
                        "tier": "", "mission": "plans the team's work and hands out tickets"})
    return out


def _agents(roles: list[dict[str, Any]], videos: list[dict[str, Any]], tickets: dict[str, Any] | None) -> list[dict[str, Any]]:
    tray: dict[str, int] = {}
    for v in videos:
        who = STAGE_OWNER.get(v["stage"])
        if who:
            tray[who] = tray.get(who, 0) + 1
    out = []
    for r in roles:
        t = (tickets or {}).get(r["id"], {})
        status = ("blocked" if t.get("blocked") else "working" if t.get("claimed")
                  else "paused" if r.get("enabled") is False
                  else "queued" if t.get("open") or tray.get(r["id"]) else "idle")
        out.append({"id": r["id"], "title": r["title"], "status": status, "tray": tray.get(r["id"], 0),
                    "open": t.get("open", 0), "done_7d": t.get("done_7d", 0), "now": t.get("now", ""),
                    "cron": r.get("cron") or "when a ticket is ready", "model": r.get("model", ""),
                    "enabled": r.get("enabled", True)})
    return out


def _videos(slug: str) -> list[Video]:
    root = config.ROOT / "videos" / slug
    out = []
    for p in sorted(root.glob("*/video.json")):
        try:
            out.append(Video(**json.loads(p.read_text(encoding="utf-8"))))
        except (ValueError, TypeError):
            continue
    return out


def _read(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def brand_data(slug: str, tickets: dict[str, Any] | None = None,
               wfs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    cfg = config.load_brand(slug)
    ch, goal, pub, cad = cfg["channel"], cfg.get("goal") or {}, cfg.get("publishing") or {}, cfg.get("cadence") or {}
    data_dir = config.ROOT / "data" / slug
    stats = _read(data_dir / "channel.json", {})
    roles = _with_heartbeats(_read(config.BRANDS / slug / "roles.json", {}).get("roles", []))
    videos = []
    for v in _videos(slug):
        qa = _read(v.dir / "qa.json", {})
        renders = sorted(p.name for p in (v.dir / "render").glob("*.mp4")) if (v.dir / "render").exists() else []
        last = v.history[-1] if v.history else {}
        videos.append({"id": v.id, "title": v.title, "kind": v.kind, "stage": v.stage, "subtopic": v.subtopic,
                       "created": v.created[:10], "qa": None if not qa else bool(qa.get("passed")),
                       "qa_fails": [c["name"] for c in qa.get("checks", []) if not c.get("ok")],
                       "renders": renders, "updated": (last.get("at") or v.created)[:16].replace("T", " "),
                       "note": last.get("note", "")})
    counts = {s: sum(1 for v in videos if v["stage"] == s) for s in STAGES}
    targets = goal.get("targets") or {}
    due = str(goal.get("due") or "")
    days_left = (date.fromisoformat(due) - date.today()).days if due else None
    kill = (data_dir / "KILL_SWITCH").exists() or (config.ROOT / "data" / "KILL_SWITCH").exists()
    stage = cad.get("stage", "")
    return {
        "slug": slug, "name": ch.get("name", slug), "niche": ch.get("niche", ""), "owner": ch.get("owner", ""),
        "audience": ch.get("audience", ""), "country": ch.get("country", ""),
        "palette": {**config.DEFAULT_PALETTE, **((cfg.get("style") or {}).get("palette") or {})},
        "goal": {"statement": goal.get("statement", ""), "due": due, "days_left": days_left,
                 "subscribers": {"target": targets.get("subscribers"), "current": stats.get("subscribers")},
                 "watch_hours": {"target": targets.get("watch_hours"), "current": stats.get("watch_hours_365d")},
                 "key_results": goal.get("key_results", [])},
        "stats_as_of": stats.get("as_of"),
        "publishing": {"shorts": pub.get("shorts"), "long": pub.get("long"), "slots_utc": pub.get("slots_utc"),
                       "timezone": pub.get("timezone"), "kill_switch": kill},
        "cadence": {"stage": stage, "plan": (cad.get("stages") or {}).get(stage, {}), "caps": cad.get("hard_caps", {})},
        "pipeline": [{"stage": s, "count": counts.get(s, 0)} for s in PIPELINE],
        "rejected": counts.get("rejected", 0),
        "awaiting": [v for v in videos if v["stage"] == "awaiting_approval"],
        "videos": sorted(videos, key=lambda v: v["updated"], reverse=True),
        "roles": [{"id": r["id"], "title": r["title"], "tier": r.get("tier"), "budget": r.get("monthly_budget_usd"),
                   "cron": r.get("cron") or "when a ticket is ready", "mission": r.get("mission", "")} for r in roles],
        "agents": _agents(roles, videos, tickets), "tickets_live": tickets is not None,
        "map": system_map.brand_map(slug, roles, cfg, wfs if wfs is not None else system_map.workflows()),
        "owner_tray": sum(1 for v in videos if v["stage"] == "awaiting_approval"),
        "role_budget_total": sum(r.get("monthly_budget_usd") or 0 for r in roles),
        "budget": _budget(cfg, data_dir),
        "competitors": _competitors(data_dir),
        "growth": _growth(data_dir),
        "queue": _queue(slug, cfg),
        "channels": _channels(ch, pub, slug),
        "schedule": _schedule(slug, pub_cfg=pub),
    }


# Each platform: the public page, then the studio and business dashboards the founder works in. Handles and ids come
# from brands/<slug>/config.yaml (channel.handle, channel.youtube_channel_id, channel.socials).
PLATFORMS = ("youtube", "instagram", "facebook", "tiktok")
RECORD = {"youtube": "publish.json", "instagram": "instagram.json", "facebook": "facebook.json", "tiktok": "tiktok.json"}


def _channels(ch: dict[str, Any], pub: dict[str, Any], slug: str) -> list[dict[str, Any]]:
    """The four platforms with their links and whether the publisher has posted there yet (a record file exists)."""
    socials = ch.get("socials") or {}
    root = config.ROOT / "videos" / slug
    posts = {p: len(list(root.glob(f"*/{RECORD[p]}"))) if root.exists() else 0 for p in PLATFORMS}
    on = set(pub.get("platforms") or ["youtube"])
    yt_handle, yt_id = ch.get("handle") or "", ch.get("youtube_channel_id") or ""
    ig = str(socials.get("instagram") or "").lstrip("@")
    tt = str(socials.get("tiktok") or "").lstrip("@")
    fb = str(socials.get("facebook") or "")
    meta = "https://business.facebook.com/latest/home"
    out = {
        "youtube": {"name": "YouTube", "handle": yt_handle,
                    "page": f"https://www.youtube.com/{yt_handle}" if yt_handle else (f"https://www.youtube.com/channel/{yt_id}" if yt_id else ""),
                    "links": [{"label": "YouTube Studio", "url": f"https://studio.youtube.com/channel/{yt_id}" if yt_id else "https://studio.youtube.com"},
                              {"label": "Analytics", "url": f"https://studio.youtube.com/channel/{yt_id}/analytics/tab-overview/period-default" if yt_id else "https://studio.youtube.com"}]},
        "instagram": {"name": "Instagram", "handle": f"@{ig}" if ig else "",
                      "page": f"https://www.instagram.com/{ig}/" if ig else "",
                      "links": [{"label": "Meta Business Suite", "url": meta},
                                {"label": "Insights", "url": "https://business.facebook.com/latest/insights/"}]},
        "facebook": {"name": "Facebook", "handle": ("Page " + fb.split("id=", 1)[1].split("&")[0] if "id=" in fb
                                else fb.rstrip("/").rsplit("/", 1)[-1] if fb.startswith("http") else fb),
                     "page": fb if fb.startswith("http") else (f"https://www.facebook.com/{fb.lstrip('@')}" if fb else ""),
                     "page_hint": "" if fb else "https://www.facebook.com/pages/?category=your_pages",
                     "links": [{"label": "Meta Business Suite", "url": meta},
                               {"label": "Professional dashboard", "url": "https://www.facebook.com/professional_dashboard/"}]},
        "tiktok": {"name": "TikTok", "handle": f"@{tt}" if tt else "",
                   "page": f"https://www.tiktok.com/@{tt}" if tt else "",
                   "links": [{"label": "TikTok Studio", "url": "https://www.tiktok.com/tiktokstudio"},
                             {"label": "Business Center", "url": "https://business.tiktok.com/"}]},
    }
    live = connected_platforms()
    return [{"id": p, **out[p], "planned": p in on, "posts": posts[p],
             "status": "posting" if posts[p] else ("connected" if p in live and p in on else
                                                   "not connected yet" if p in on else "not planned")} for p in PLATFORMS]


def connected_platforms() -> set[str]:
    """Platforms whose credentials the dashboard workflow saw (CK_CONNECTED, names only, never a secret): Instagram
    and Facebook show as connected before their first post."""
    return {x.strip() for x in os.environ.get("CK_CONNECTED", "").split(",") if x.strip()}


# The backfill runs, UTC hours (facebook-backfill.yml at :00, instagram.yml at :30): one older Short each.
FB_BACKFILL_H, IG_BACKFILL_H = (7, 10, 23), (7, 10, 23)


def _run_times(now: datetime, hours: tuple[int, ...], minute: int, n: int) -> list[datetime]:
    """The next n run times at these hours."""
    out, day = [], now.replace(hour=0, minute=0, second=0, microsecond=0)
    while len(out) < n:
        out += [t for t in (day.replace(hour=h, minute=minute) for h in hours) if t > now]
        day += timedelta(days=1)
    return out[:n]


def _pending(items: list[dict[str, Any]], pub: dict[str, Any], now: datetime) -> None:
    """When a Short with no post yet on Facebook or Instagram will get one: the slot run, or its place in the
    backfill (oldest slot first, one per run). GitHub starts scheduled runs late, so the times are the earliest."""
    fb_q = [i for i in items if "facebook" not in i["posts"]]
    for i, t in zip(fb_q, _run_times(now, FB_BACKFILL_H, 0, len(fb_q))):
        i.setdefault("pending", {})["facebook"] = {"note": "Backfill", "at": t.isoformat()}
    skip = set(pub.get("instagram_skip") or [])
    story = " + Story" if pub.get("stories") else ""
    ig_q = []
    for i in items:
        if "instagram" in i["posts"]:
            continue
        at = datetime.fromisoformat(i["at"])
        if i["id"] in skip:
            i.setdefault("pending", {})["instagram"] = {"note": "Posted by hand"}
        elif at > now - timedelta(hours=12):   # publish.IG_FRESH_H: the slot run posts it
            i.setdefault("pending", {})["instagram"] = {"note": f"Reel{story} at the slot", "at": max(at, now).isoformat()}
        else:
            ig_q.append(i)
    if pub.get("instagram_backfill"):
        for i, t in zip(ig_q, _run_times(now, IG_BACKFILL_H, 30, len(ig_q))):
            i.setdefault("pending", {})["instagram"] = {"note": "Backfill", "at": t.isoformat()}
    else:
        for i in ig_q:
            i.setdefault("pending", {})["instagram"] = {"note": "Backfill off"}


def _schedule(slug: str, now: datetime | None = None, pub_cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """What airs next and the last four that aired, from each video's publish records: the YouTube slot from
    publish.json, and whether the Short is also on Facebook (facebook.json) and TikTok (tiktok.json)."""
    now = now or datetime.now(timezone.utc)
    items = []
    for v in _videos(slug):
        d = config.ROOT / "videos" / slug / v.id
        pub = _read(d / "publish.json", None)
        if not pub or not pub.get("youtube_id"):
            continue
        at = pub.get("publish_at") or pub.get("scheduled_publish_at")
        try:
            when = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
        except ValueError:
            continue
        yid = pub["youtube_id"]
        fb, tt, ig = (_read(d / RECORD[p], None) for p in ("facebook", "tiktok", "instagram"))
        posts = {"youtube": {"url": f"https://www.youtube.com/shorts/{yid}" if v.kind == "short" else f"https://www.youtube.com/watch?v={yid}"}}
        if fb and fb.get("video_id"):
            posts["facebook"] = {"url": f"https://www.facebook.com/reel/{fb['video_id']}"}
        if tt and (tt.get("publish_id") or tt.get("mode") == "manual"):
            posts["tiktok"] = {"url": "", "mode": tt.get("mode", "")}
        if ig and (ig.get("permalink") or ig.get("media_id")):
            posts["instagram"] = {"url": ig.get("permalink", "")}
        items.append({"id": v.id, "title": v.title, "kind": v.kind, "at": when.isoformat(), "aired": when <= now,
                      "posts": posts})
    items.sort(key=lambda x: x["at"])
    _pending([i for i in items if i["kind"] == "short"], pub_cfg or {}, now)
    for i in items:   # a TikTok cut waiting in publish/tiktok/ for the next draft run
        if "tiktok" not in i["posts"] and (config.ROOT / "publish" / "tiktok" / slug / f"{i['id']}.mp4").exists():
            i.setdefault("pending", {})["tiktok"] = {"note": "Draft queued"}
    return {"aired": [i for i in items if i["aired"]][-4:], "next": [i for i in items if not i["aired"]][:6]}


def _competitors(data_dir: Path) -> dict[str, Any] | None:
    """The format-analyst's latest daily watch: its summary, the day's top outliers and the lessons ledger."""
    day = competitors.latest(data_dir)
    if not day:
        return None
    tops = [dict(t, channel=c.get("name", c.get("handle"))) for c in day.get("channels", []) for t in c.get("top", [])[:1]]
    best = sorted(tops + list(day.get("breakouts", [])), key=lambda t: -(t.get("outlier") or 0))[:5]
    try:
        lessons = competitors.ledger_report(data_dir)
    except (OSError, ValueError):
        lessons = []
    return {"as_of": str(day.get("as_of", ""))[:10], "summary": day.get("summary", ""),
            "signals": day.get("signals", {}),
            "best": [{k: t.get(k) for k in ("title", "channel", "views", "outlier", "seconds", "source")} for t in best],
            "lessons": lessons}


def _queue(slug: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """The Mac's production queue, the same test and order as `channelkit next-film`: Shorts whose script, fact
    check and hook are approved, in the order the Mac films them; those held back by a script check, with why;
    and films finished and waiting for their publishing slot."""
    import contextlib, io
    from . import cli
    hook_min = ((cfg.get("style") or {}).get("quality") or {}).get("min_hook_score_film", 81)
    shorts = [v for v in _videos(slug) if v.kind == "short"]
    filmed = lambda v: (v.dir / "render" / "short.mp4").exists() or (v.dir / "render" / "short-youtube.mp4").exists()
    ready, held, done, writing = [], [], [], []
    for v in shorts:
        if (v.dir / "publish.json").exists():
            continue
        if filmed(v):
            done.append({"title": v.title, "id": v.id, "qa": bool((_read(v.dir / "qa.json", {}) or {}).get("passed"))})
            continue
        if v.stage not in cli.FILM_READY:
            if v.stage in ("hooked", "scripted"):
                writing.append({"id": v.id, "title": v.title, "stage": v.stage, "created": str(v.created)[:10]})
            continue
        with contextlib.redirect_stderr(io.StringIO()):
            why = cli._script_problems(v)
        if cli._hook_score(v) < hook_min:
            why = [f"hook {cli._hook_score(v)} (need {hook_min})"] + why
        (held if why else ready).append((v, why))
    order = cli._film_order([v for v, _ in ready], None)
    by_id = {v.id: v for v, _ in ready}
    row = lambda v: {"id": v.id, "title": v.title, "hook": cli._hook_score(v), "stage": v.stage,
                     "created": str(v.created)[:10]}
    return {"ready": [row(by_id[i]) for i in order],
            "held": [{**row(v), "why": "; ".join(w)} for v, w in held],
            "filmed": done, "writing": writing, "hook_min": hook_min}


def _growth(data_dir: Path) -> dict[str, Any]:
    """The daily improvement report (tools/learn.py, written by the analytics workflow): where the channel stands
    against the Partner Program, the next changes in order, and each running experiment's verdict."""
    ins = _read(data_dir / "insights.json", {})
    exps = {e.get("id"): e for e in _read(data_dir / "experiments.json", {}).get("experiments", [])}
    return {"as_of": ins.get("as_of"), "monetization": ins.get("monetization") or {},
            "experiments": [{**r, "change": (exps.get(r.get("id")) or {}).get("change", "")}
                            for r in ins.get("experiments", [])],
            "decided": [{"change": e.get("change", ""), "status": e.get("status")} for e in exps.values()
                        if e.get("status") in ("kept", "undone")],
            "best": (ins.get("leaders") or {}).get("best", [])[:3]}


def _budget(cfg: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    b = cfg.get("budget") or {}
    hf = b.get("higgsfield") or {}
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    spent = 0.0
    p = data_dir / "spend.jsonl"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if str(e.get("at", "")).startswith(month):
                spent += float(e.get("credits") or 0)
    return {"mode": b.get("mode", ""), "hf_plan": hf.get("plan"), "credits_month": round(spent, 2),
            "credits_cap": hf.get("monthly_credits_cap"), "per_long": hf.get("per_long_max"),
            "per_short": hf.get("per_short_max"), "clips_long": hf.get("ai_clips_per_long_max"),
            "claude_cap": (b.get("claude") or {}).get("company_monthly_usd_cap")}


def collect() -> dict[str, Any]:
    repo = _repo()
    tickets = _tickets(repo)
    wfs = system_map.workflows()
    slugs = config.brands()
    roles = {b: _read(config.BRANDS / b / "roles.json", {}).get("roles", []) for b in slugs}
    return {"built": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "commit": _commit(),
            "repo": repo, "workflows": wfs, "runs": _runs(repo), "drift": system_map.drift(roles_by_brand=roles),
            "brands": [brand_data(b, tickets, wfs) for b in slugs]}


def _commit() -> str:
    try:
        import subprocess
        return subprocess.run(["git", "log", "-1", "--format=%h %s"], cwd=config.ROOT,
                              capture_output=True, text=True).stdout.strip()[:100]
    except OSError:
        return ""


def _repo() -> str:
    try:
        import subprocess
        url = subprocess.run(["git", "config", "--get", "remote.origin.url"], cwd=config.ROOT,
                             capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""
    url = url.replace("git@github.com:", "https://github.com/").removesuffix(".git")
    if "github.com/" not in url:
        return ""
    return "https://github.com/" + "/".join(url.split("github.com/")[1].split("/")[-2:])


def build(out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    data = collect()
    page = (Path(__file__).parent / "dashboard.html").read_text(encoding="utf-8")
    blob = json.dumps(data, ensure_ascii=False, default=str).replace("</", "<\\/")
    font = Path(__file__).parent / "assets" / "inter-display-black.woff2"   # the brand's display face, subset (assets/README.md)
    b64 = base64.b64encode(font.read_bytes()).decode("ascii") if font.exists() else ""
    page = page.replace("/*FONT*/", b64).replace("/*DATA*/null", blob).replace("{{built}}", html.escape(data["built"]))
    (out / "index.html").write_text(page, encoding="utf-8")
    (out / "data.json").write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    _live_function(out, data["repo"])
    return out / "index.html"


def _live_function(out: Path, repo_url: str) -> None:
    """Ship channelkit/live.py as the Vercel function /api/live, pointed at this repository."""
    if "github.com/" not in repo_url:
        return
    repo = repo_url.split("github.com/")[1]
    src = (Path(__file__).parent / "live.py").read_text(encoding="utf-8")
    src = "\n".join(f'REPO = "{repo}"   # set by the dashboard build' if ln.startswith("REPO = ") else ln
                     for ln in src.split("\n"))
    (out / "api").mkdir(parents=True, exist_ok=True)
    (out / "api" / "live.py").write_text(src, encoding="utf-8")
    (out / "vercel.json").write_text(json.dumps({"functions": {"api/live.py": {"maxDuration": 30}}}, indent=1) + "\n",
                                     encoding="utf-8")
