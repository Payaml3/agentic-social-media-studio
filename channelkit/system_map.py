"""The map the dashboard draws: who does what, in which order, with which code and which workflow.

The agent graph and the production pipeline on the dashboard are built from this file and the repo, never typed into
the page, so they follow the latest merge:

- the agents and their schedules come from brands/<slug>/roles.json;
- the workflows (triggers, crons, runner) are read from .github/workflows/*.yml;
- each pipeline step below names the code it runs; a step whose code isn't on main yet shows as "coming";
- the live function adds each workflow's latest run (running, passed, failed, and the runner it used).

When you add a role, a workflow, a channelkit module or a renderer, put it on a step here (or in INFRA). Anything
the build finds that is on no step shows on the dashboard under "Not on the map", and tests/test_system_map.py fails.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import re

import yaml

from . import config

OWNER = "owner"   # the founder: approves long videos, posts TikTok drafts

# The production line, in order. Each step: the role that owns it, the video stage it ends in (video.json), the code
# it runs (paths from the repo root; any one that exists marks it built), the stages it picks a video up at (`takes`),
# and its lanes (parallel ways to do it, each maybe with a workflow and a check) or platforms.
STEPS: list[dict[str, Any]] = [
    {"id": "trends", "title": "Trend sweep", "role": "trend-scout", "stage": None,
     "code": ["channelkit/trends.py"], "out": "ranked questions in data/<brand>/trends/"},
    {"id": "competitors", "title": "Competitor watch (daily)", "role": "format-analyst", "stage": None,
     "code": ["channelkit/competitors.py", "docs/format-analyst.md"],
     "out": "format lessons from the channels that win, applied to the rules one at a time as experiments"},
    {"id": "idea", "title": "Ideas and hooks", "role": "hook-scorer", "stage": "hooked", "takes": ["idea"],
     "code": ["channelkit/policy.py"], "out": "idea.json, 5 scored hooks, near-duplicates rejected"},
    {"id": "script", "title": "Script and shot list", "role": "scriptwriter", "stage": "scripted", "takes": ["hooked"],
     "code": ["channelkit/video.py"], "out": "script.json: beats, a scene per beat"},
    {"id": "facts", "title": "Fact check", "role": "fact-checker", "stage": "fact_checked", "takes": ["scripted"],
     "code": ["channelkit/policy.py"], "out": "sources.json, every number checked"},
    {"id": "voice", "title": "Voice", "role": "voice", "stage": "voiced", "takes": ["fact_checked"],
     "code": ["channelkit/tts.py", "channelkit/voiceclone.py"], "out": "narration (the owner's cloned voice, made on the Mac)"},
    {"id": "visuals", "title": "Visuals", "role": "visuals", "stage": "visualised", "takes": ["voiced"], "out": "a shot per beat",
     "lanes": [
         {"id": "stock", "title": "Real photos", "code": ["channelkit/stock.py"]},
         {"id": "ai-shots", "title": "AI shots on RunPod", "code": ["channelkit/genvideo.py", "renderers/genvideo"],
          "via": ["channelkit/runpod.py", "channelkit/runpod_worker.py"],
          "check": {"title": "Inspector", "code": ["renderers/genvideo/inspect_clip.py"],
                    "loop": "a failed clip is remade with the problem added, 3 times at most, then a push-in on the still"}},
         {"id": "3d", "title": "3D shots (Blender) on RunPod", "code": ["channelkit/scene3d.py", "renderers/blender"],
          "via": ["channelkit/runpod.py", "channelkit/runpod_worker.py"], "workflow": "render3d.yml"},
         {"id": "film3d", "title": "Whole 3D film on the Mac (explainer-3d)", "code": ["docs/explainer-3d-brief.md", "docs/explainer-3d-long-brief.md", "channelkit/film.py", "channelkit/longform.py", "channelkit/sfx.py", "renderers/blender/mascot3d.py"],
          "workflow": "explainer3d.yml"},
     ]},
    {"id": "edit", "title": "Edit: The mascot over the shots", "role": "editor", "stage": "rendered", "takes": ["visualised"],
     "code": ["channelkit/mascot_ar.py", "channelkit/align.py", "renderers/mascot-ar"], "also": ["channelkit/render.py"],
     "out": "captions, music, sound effects"},
    {"id": "endcards", "title": "End card per platform", "role": "editor", "stage": None, "per_platform": True,
     "code": ["channelkit/mascot_ar.py", "renderers/mascot-ar/src"], "marker": r"platform",
     "out": "one render per platform, each with its own end card"},
    {"id": "package", "title": "Package", "role": "packager", "stage": "packaged", "takes": ["rendered"],
     "code": [], "out": "title, description, tags, thumbnail"},
    {"id": "qa", "title": "QA, policy and AI labels", "role": "qa-policy", "stage": "qa_passed", "takes": ["packaged"],
     "code": ["channelkit/policy.py", "channelkit/spoken.py"], "out": "qa.json; a failure holds the video"},
    {"id": "approve", "title": "Your approval (long videos)", "role": OWNER, "stage": "approved", "takes": ["awaiting_approval"],
     "code": [], "gate": "long", "out": "Shorts skip it when publishing.shorts is auto_after_qa"},
    {"id": "publish", "title": "Publish", "role": "publisher-analyst", "stage": "scheduled", "per_platform": True,
     "takes": ["qa_passed", "approved", "scheduled"],
     "code": ["channelkit/publish.py", "channelkit/cover.py", "channelkit/refilm.py"], "out": "scheduled for the next slot, with a topic cover"},
    {"id": "analytics", "title": "Results", "role": "publisher-analyst", "stage": "live",
     "code": ["channelkit/analytics.py", "channelkit/social_insights.py", "channelkit/youtube_auth.py"], "workflow": "analytics.yml",
     "out": "data/<brand>/channel.json; feeds the next trend sweep"},
    {"id": "comments", "title": "Comment replies", "role": "publisher-analyst", "stage": "live",
     "code": ["channelkit/comments.py", "channelkit/meta_comments.py"], "workflow": "comments.yml",
     "out": "replies in the mascot's voice; spam held; a list of comments to heart by hand"},
]

# How each platform gets a video. A platform with none of its code on main shows as "coming".
PLATFORMS: dict[str, dict[str, Any]] = {
    "youtube": {"title": "YouTube", "code": ["channelkit/publish.py"], "workflow": "publish.yml",
                "how": "uploaded private, then goes public at its slot"},
    "tiktok": {"title": "TikTok", "code": ["channelkit/tiktok.py"], "workflow": "tiktok.yml",
               "modes": [{"marker": r"inbox", "how": "sent to your TikTok inbox as a draft; you post it",
                          "hand_off": OWNER},
                         {"how": "posted by the publish runner"}]},
    "instagram": {"title": "Instagram", "code": ["channelkit/instagram.py", "channelkit/stories.py"],
                  "workflow": "instagram.yml",
                  "how": "posted as a Reel at the YouTube slot, then its first 15 s as a Story (Instagram and the "
                         "Facebook Page), once connected"},
    "facebook": {"title": "Facebook", "code": ["channelkit/facebook.py"], "workflow": "publish.yml",
                 "how": "posted to the Page as a Reel at the YouTube slot, once connected"},
}

# Not on the production line: the operating system around it. Listed so the drift check knows they are not forgotten.
INFRA = {
    "workflows": {"test.yml": "runs the tests and the brand-leak check", "engine-upgrade.yml": "opens the weekly engine upgrade pull request", "engine-release.yml": "tags a new engine version", "agents.yml": "starts agent sessions (the autopilot)", "dashboard.yml": "builds this page",
                  "deploy-release.yml": "releases", "founder-gates.yml": "approval gates on pull requests",
                  "governance.yml": "checks", "needs-you.yml": "what needs you", "portfolio.yml": "portfolio",
                  "tickets.yml": "closes tickets", "film-to-inbox.yml": "hands a finished Mac film to the publish inbox",
                  "facebook-backfill.yml": "posts Shorts already on YouTube to the Facebook Page, one per run",
                  "covers.yml": "topic covers for Shorts already on YouTube",
                  "automerge.yml": "merges the agents' video PRs once their checks pass",
                  "reschedule.yml": "moves already-scheduled Shorts onto the current slots (tools/reschedule.py)",
                  "mpfb-preview.yml": "renders a still of the MPFB people on the Mac, to look at before a film"},
    "modules": {"__init__.py", "__main__.py", "cli.py", "config.py", "brands.py", "budget.py", "dashboard.py", "live.py",
                "system_map.py", "modes.py",
                "motion2d.py", "footage.py", "installer.py",
                "guide.py", "shape.py"}   # production modes; motion2d and footage are other brands' modes (not on the first brand's line),
}


def _exists(rel: str) -> bool:
    return (config.ROOT / rel).exists()


def _files(rel: str) -> list[Path]:
    p = config.ROOT / rel
    if p.is_file():
        return [p]
    if p.is_dir():
        return [f for f in sorted(p.rglob("*")) if f.suffix in (".py", ".ts", ".tsx", ".js", ".sh")][:200]
    return []


def _has(code: list[str], marker: str | None) -> bool:
    """Some of this code is on this commit (and, with a marker, mentions it: the feature, not just the file)."""
    if not marker:
        return any(_exists(c) for c in code)
    rx = re.compile(marker, re.I)
    for c in code:
        for f in _files(c):
            try:
                if rx.search(f.read_text(encoding="utf-8", errors="ignore")):
                    return True
            except OSError:
                continue
    return False


def _built(code: list[str], marker: str | None = None) -> bool:
    return not code or _has(code, marker)


def _on(doc: dict[Any, Any]) -> dict[str, Any]:
    on = doc.get("on", doc.get(True))   # YAML 1.1 reads a bare `on` key as True
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return {k: None for k in on}
    return on if isinstance(on, dict) else {}


def _runs_on(doc: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for job in (doc.get("jobs") or {}).values():
        r = (job or {}).get("runs-on")
        r = " + ".join(r) if isinstance(r, list) else str(r or "")
        if r and r not in out:
            out.append(r)
    return out


def runner_kind(text: str) -> str:
    """self-hosted, github, or depends (a repository variable picks it)."""
    t = text.lower()
    if "self-hosted" in t:
        return "self-hosted"
    if "${{" in t:
        return "depends"
    return "github"


def workflows(root: Path | None = None) -> list[dict[str, Any]]:
    """Every workflow file, read as it is on this commit."""
    root = root or config.ROOT
    out = []
    for p in sorted((root / ".github" / "workflows").glob("*.y*ml")):
        try:
            doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError):
            doc = {}
        on = _on(doc)
        crons = [c.get("cron") for c in (on.get("schedule") or []) if isinstance(c, dict) and c.get("cron")]
        runs = _runs_on(doc)
        out.append({"file": p.name, "name": str(doc.get("name") or p.stem), "triggers": sorted(str(k) for k in on),
                    "crons": crons, "runs_on": runs,
                    "runner": "self-hosted" if any(runner_kind(r) == "self-hosted" for r in runs)
                    else "depends" if any(runner_kind(r) == "depends" for r in runs) else "github"})
    return out


def _codes(step: dict[str, Any]) -> list[str]:
    out = list(step.get("code") or []) + list(step.get("also") or []) + list(step.get("via") or [])
    for lane in step.get("lanes") or []:
        out += _codes(lane)
    if step.get("check"):
        out += step["check"].get("code") or []
    return out


def _wfs(step: dict[str, Any]) -> list[str]:
    out = [step["workflow"]] if step.get("workflow") else []
    for lane in step.get("lanes") or []:
        out += _wfs(lane)
    return out


def stage_owner() -> dict[str, str]:
    """Who picks a video up at each stage (the agent graph's trays), from each step's `takes`."""
    return {stage: s["role"] for s in STEPS for stage in s.get("takes") or []}


def brand_map(slug: str, roles: list[dict[str, Any]], cfg: dict[str, Any], wfs: list[dict[str, Any]]) -> dict[str, Any]:
    """The pipeline and agent-graph data for one brand."""
    by_file = {w["file"]: w for w in wfs}
    pub = cfg.get("publishing") or {}
    platforms = [p for p in (pub.get("platforms") or ["youtube"])]

    def wf(name: str | None) -> dict[str, Any] | None:
        if not name:
            return None
        w = by_file.get(name)
        return {"file": name, "name": w["name"], "runner": w["runner"], "crons": w["crons"]} if w else \
            {"file": name, "name": name, "missing": True}

    def plat(p: str) -> dict[str, Any]:
        d = PLATFORMS.get(p, {"title": p.title(), "code": [], "how": ""})
        w = wf(d.get("workflow"))
        built = bool(d.get("code")) and _built(d["code"]) and not (w or {}).get("missing")
        mode = next((m for m in d.get("modes") or [] if _built(d["code"], m.get("marker"))), d)
        return {"id": p, "title": d["title"], "how": mode.get("how", ""), "built": built,
                "workflow": None if (w or {}).get("missing") else w, "hand_off": mode.get("hand_off")}

    steps = []
    for s in STEPS:
        lanes = []
        for ln in s.get("lanes") or []:
            chk = ln.get("check")
            lanes.append({"id": ln["id"], "title": ln["title"], "built": _built(ln["code"]),
                          "code": [c for c in ln["code"] if _exists(c)], "workflow": wf(ln.get("workflow")),
                          "check": None if not chk else {"title": chk["title"], "built": _built(chk["code"]),
                                                         "loop": chk.get("loop", "")}})
        gate = s.get("gate")
        mode = pub.get(gate) if gate else None
        steps.append({"id": s["id"], "title": s["title"], "role": s["role"], "stage": s.get("stage"),
                      "takes": list(s.get("takes") or []),
                      "out": s.get("out", ""), "built": _built(s.get("code") or [], s.get("marker")) or any(x["built"] for x in lanes),
                      "code": [c for c in (s.get("code") or []) if _exists(c)], "lanes": lanes,
                      "gate": None if not gate else {"applies_to": gate, "mode": mode},
                      "platforms": [plat(p) for p in platforms] if s.get("per_platform") else []})

    # The agent graph: the chain of roles in step order, each role once, then roles on no step.
    ids = {r["id"] for r in roles}
    chain: list[str] = []
    for s in STEPS:
        if (s["role"] in ids or s["role"] == OWNER) and s["role"] not in chain:
            if s["role"] == OWNER and not mode_needs_owner(pub):
                continue
            chain.append(s["role"])
    on_steps = {s["role"] for s in STEPS}
    return {"steps": steps, "chain": chain, "side": [r["id"] for r in roles if r["id"] not in on_steps],
            "shorts_skip_owner": pub.get("shorts") == "auto_after_qa",
            "platforms": [plat(p) for p in platforms]}


def mode_needs_owner(pub: dict[str, Any]) -> bool:
    return pub.get("long") == "founder_approval" or pub.get("shorts") not in (None, "auto_after_qa")


def drift(root: Path | None = None, roles_by_brand: dict[str, list[dict[str, Any]]] | None = None) -> list[str]:
    """What the repo has that the map doesn't: new roles, workflows, modules or renderers on no step."""
    root = root or config.ROOT
    mapped_code = {c for s in STEPS for c in _codes(s)} | {c for p in PLATFORMS.values() for c in p["code"]}
    mapped_wf = {w for s in STEPS for w in _wfs(s)} | {p["workflow"] for p in PLATFORMS.values() if p.get("workflow")}
    out = []
    for w in sorted((root / ".github" / "workflows").glob("*.y*ml")):
        if w.name not in mapped_wf and w.name not in INFRA["workflows"]:
            out.append(f"workflow .github/workflows/{w.name}")
    for m in sorted((root / "channelkit").glob("*.py")):
        if m.name not in INFRA["modules"] and f"channelkit/{m.name}" not in mapped_code:
            out.append(f"module channelkit/{m.name}")
    for d in sorted(p for p in (root / "renderers").glob("*") if p.is_dir()):
        rel = f"renderers/{d.name}"
        if not any(c == rel or c.startswith(rel + "/") for c in mapped_code):
            out.append(f"renderer {rel}")
    on_steps = {s["role"] for s in STEPS}
    for slug, roles in (roles_by_brand or {}).items():
        for r in roles:
            if r["id"] not in on_steps:
                out.append(f"role {r['id']} ({slug})")
    return out
