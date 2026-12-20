"""`python -m channelkit init`: set up a new brand (a new content line) in one go.

It asks what the brand is and how it makes videos, copies brands/_template to brands/<slug>, writes the answers
into its config.yaml, checks the result (modes.check) and prints the steps left: secrets, a sample video, agents.

Every answer can come from a flag; anything missing is asked on the terminal, or takes its default with --yes.
Safe defaults: every video waits for the owner's approval, the voice is free (Piper), the budget is lean.

--own-repo is for a fresh repo made from the template: it makes the new brand the default and takes every other
slug out of brands/MAC. It refuses while another brand's folder is still in the repo, so it can never take the Mac
from a brand that is still here.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any, Callable

from . import brands, config, modes

MASCOTS = ("none", "2d", "3d")
VOICES = ("piper", "google", "clone")
PLATFORMS = ("youtube", "tiktok", "instagram")
PUBLISH = ("founder_approval", "auto_after_qa")

QUESTIONS: list[tuple[str, str, Any]] = [   # key, question, default
    ("slug", "Folder name (lowercase, dashes)", None),
    ("name", "Brand name", None),
    ("owner", "Owner (approves videos)", "the owner"),
    ("niche", "Niche", ""),
    ("audience", "Audience", ""),
    ("language", "Language code", "en"),
    ("mode", "How videos are made: " + " | ".join(m for m, d in modes.MODES.items() if d["ready"]), "motion2d"),
    ("style", "Animation style (free text, or a style library's style name)", ""),
    ("mascot", "Mascot: none | 2d | 3d", "none"),
    ("voice", "Voice: piper (free) | google | clone", "piper"),
    ("platforms", "Platforms, comma-separated: youtube,tiktok,instagram", "youtube"),
    ("shorts", "Shorts publishing: founder_approval | auto_after_qa", "founder_approval"),
    ("credits_cap", "Monthly AI-credit cap (0 = no paid AI)", 0),
    ("accent", "Accent colour (hex)", "#FF7A1A"),
    ("bg", "Background colour (hex)", "#111111"),
]


def ask(given: dict[str, Any], yes: bool = False, prompt: Callable[[str], str] = input) -> dict[str, Any]:
    """Fill the answers: given values first, then the terminal (or the defaults with yes=True)."""
    out = dict(given)
    for key, q, default in QUESTIONS:
        if out.get(key) not in (None, ""):
            continue
        if yes or not sys.stdin.isatty():
            if default is None:
                raise ValueError(f"--{key.replace('_', '-')} is required")
            out[key] = default
            continue
        a = prompt(f"{q}{f' [{default}]' if default not in (None, '') else ''}: ").strip()
        out[key] = a or default
    if isinstance(out["platforms"], str):
        out["platforms"] = [p.strip() for p in out["platforms"].split(",") if p.strip()]
    return out


def problems(a: dict[str, Any]) -> list[str]:
    out = []
    if not brands.SLUG.match(str(a.get("slug", ""))):
        out.append("slug: 3 to 40 lowercase letters, digits and dashes, e.g. 'deep-sea-daily'")
    if a["mode"] not in modes.MODES or not modes.MODES[a["mode"]]["ready"]:
        out.append(f"mode must be one of {', '.join(m for m, d in modes.MODES.items() if d['ready'])}")
    if a["mascot"] not in MASCOTS:
        out.append(f"mascot must be one of {', '.join(MASCOTS)}")
    if a["voice"] not in VOICES:
        out.append(f"voice must be one of {', '.join(VOICES)}")
    if not a["platforms"] or any(p not in PLATFORMS for p in a["platforms"]):
        out.append(f"platforms: one or more of {', '.join(PLATFORMS)}")
    if a["shorts"] not in PUBLISH:
        out.append(f"shorts must be one of {', '.join(PUBLISH)}")
    for k in ("accent", "bg"):
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(a[k])):
            out.append(f"{k}: a hex colour like #FF7A1A")
    if a["mode"] == "ar" and a["mascot"] != "2d":
        out.append("mode ar puts a 2D mascot over real shots: pick mascot 2d, or another mode")
    try:
        float(a["credits_cap"])
    except (TypeError, ValueError):
        out.append("credits_cap: a number")
    return out


def warnings(a: dict[str, Any]) -> list[str]:
    out = []
    if a["mode"] == "film3d":
        out.append("film3d renders on a rented GPU (render3d.backend: runpod), never the Mac; a brand's own 3D mascot "
                   "needs the optional-mascot step (docs/multi-brand-plan.md, step 2) before 3D films pass QA")
    if a["mascot"] != "none":
        out.append(f"put the mascot's sheet in brands/{a['slug']}/mascot/ (2D: mascot/puppet pose0-2.png + poses.json)")
    if a["voice"] == "clone":
        out.append(f"put a 30-60 s reference recording at brands/{a['slug']}/voice/reference.m4a")
    return out


def _set(text: str, pattern: str, line: str) -> str:
    new, n = re.subn(pattern, line, text, count=1, flags=re.M)
    if n != 1:
        raise RuntimeError(f"template changed: no line matches {pattern!r}")
    return new


def write_config(path: Path, a: dict[str, Any]) -> None:
    t = path.read_text(encoding="utf-8")
    t = _set(t, r"^  language: .*$", f"  language: {a['language']}")
    t = _set(t, r"^  mode: cards$",
             f"  mode: {a['mode']}\n  mascot: {a['mascot']}                   # none | 2d | 3d"
             f"\n  style: \"{a['style']}\"                   # animation style: free text, or a style library's style name")
    t = _set(t, r"^  shorts: founder_approval .*$", f"  shorts: {a['shorts']}")
    t = _set(t, r"^(  slots_utc: .*)$", r"\1" + f"\n  platforms: [{', '.join(a['platforms'])}]")
    voice_id = {"piper": "voices/en_GB-alan-medium.onnx", "google": "en-GB-Neural2-B",
                "clone": f"brands/{a['slug']}/voice/reference.m4a"}[a["voice"]]
    t = _set(t, r"^  tts_provider: .*$", f"  tts_provider: {a['voice']}")
    t = _set(t, r"^  tts_voice_id: .*$", f"  tts_voice_id: {voice_id}")
    cap = float(a["credits_cap"])
    t = _set(t, r"^    monthly_credits_cap: .*$", f"    monthly_credits_cap: {cap:g}")
    if cap == 0:
        t = _set(t, r"^    per_long_max: .*$", "    per_long_max: 0")
        t = _set(t, r"^    per_short_max: .*$", "    per_short_max: 0")
        t = _set(t, r"^    ai_clips_per_long_max: .*$", "    ai_clips_per_long_max: 0")
    t = _set(t, r'^  palette: \{bg: "#111111", (.*)accent: "#FF7A1A", (.*)\}$',
             f'  palette: {{bg: "{a["bg"]}", \\1accent: "{a["accent"]}", \\2}}')
    path.write_text(t, encoding="utf-8")


def install(a: dict[str, Any], own_repo: bool = False) -> Path:
    """Create brands/<slug> from the answers. Raises ValueError listing every problem; writes nothing then."""
    bad = problems(a)
    others = [b for b in config.brands() if b != a.get("slug")]
    if own_repo and others:
        bad.append(f"--own-repo: delete the other brand folders first ({', '.join(others)}); "
                   "brands/MAC keeps serving them while they are here")
    if bad:
        raise ValueError("; ".join(bad))
    d = brands.new_brand(a["slug"], a["name"], a["owner"], a["niche"], a["audience"])
    try:
        write_config(d / "config.yaml", a)
        cfg = config.load_brand(a["slug"])
        left = modes.check(a["slug"], cfg)
        if left:
            raise ValueError("; ".join(left))
    except Exception:
        import shutil
        shutil.rmtree(d)
        raise
    if own_repo:
        (config.BRANDS / "DEFAULT").write_text(a["slug"] + "\n", encoding="utf-8")
        (config.BRANDS / "MAC").write_text("", encoding="utf-8")
    return d


def next_steps(a: dict[str, Any]) -> list[str]:
    slug = a["slug"]
    prefix = re.sub(r"[^A-Z0-9]", "_", slug.upper())
    secrets = {"youtube": "YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN (python -m channelkit youtube-auth)",
               "tiktok": "TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET, TIKTOK_REFRESH_TOKEN",
               "instagram": "Instagram tokens, once connected"}
    steps = [f"Fill in brands/{slug}/brand.md, voice.md and roles.json (tone, topics, what the agents do)."]
    steps += [f"Add repository secrets for {p}: {secrets[p]} (prefix {prefix}_ when several brands share a repo)"
              for p in a["platforms"]]
    steps += [f"Make one sample video: python -m channelkit --brand {slug} new \"<title>\" --kind short, write its "
              f"script, then python -m channelkit --brand {slug} render <id> and qa <id>. Publishing stays off until "
              f"a sample passes QA and the owner has seen it.",
              f"Propose the agents: python -m channelkit --brand {slug} roles --live (the owner approves each role)."]
    return steps
