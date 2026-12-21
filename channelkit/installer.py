"""`python -m channelkit init`: set up a new brand (a new content line) in one go.

It asks what the brand is and how it makes videos, copies brands/_template to brands/<slug>, writes the answers
into its config.yaml, checks the result (modes.check) and prints the steps left: secrets, a sample video, agents.

Every answer can come from a flag; anything missing is asked on the terminal, or takes its default with --yes.
Safe defaults: every video waits for the owner's approval, the voice is free, the budget is lean. The choices (who
is on screen, the look, the voice, where 3D is filmed, the script shape) and their plain-word labels come from
channelkit/setup_guide.yaml; `python -m channelkit.guide recommend` turns the owner's intention into these flags.

--own-repo is for a fresh repo made from the template: it makes the new brand the default and sets brands/MAC to
this brand when it films 3D on its own Mac (--film mac), else empties it. It refuses while another brand's folder
is still in the repo, so it can never take the Mac from a brand that is still here.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Callable

from . import brands, config, guide, modes

MASCOTS = ("none", "2d", "3d")
G = guide.load()
PRESENTERS = tuple(G["presenters"])
FREE_VOICES = tuple(G["voices"]["free"])
VOICES = FREE_VOICES + tuple(G["voices"]["other"]) + ("piper",)   # piper: the default free voice
FILMS = ("github", "mac", "gpu")
SCRIPTS = tuple(G["script_presets"])
PLATFORMS = ("youtube", "tiktok", "instagram")
PUBLISH = ("founder_approval", "auto_after_qa")

QUESTIONS: list[tuple[str, str, Any]] = [   # key, question, default
    ("slug", "Folder name (lowercase, dashes)", None),
    ("name", "Brand name", None),
    ("owner", "Owner (approves videos)", "the owner"),
    ("niche", "Niche", ""),
    ("audience", "Audience", ""),
    ("language", "Language code", "en"),
    ("presenter", "Who is on screen: " + " | ".join(PRESENTERS), "faceless"),
    ("mode", "How videos look: " + " | ".join(m for m, d in modes.MODES.items() if d["ready"]), ""),
    ("style", "Animation style (free text, or a style library's style name)", ""),
    ("mascot", "Mascot: none | 2d | 3d (default: from who is on screen)", ""),
    ("voice", "Voice: a free voice (python -m channelkit.guide voices) | clone | record | google", G["voices"]["default"]),
    ("film", "Where 3D films are made: github (no 3D) | mac | gpu", ""),
    ("gpu_cap", "Monthly cap for the rented GPU, USD", G["film"]["gpu_cap_default"]),
    ("script", "Script shape: " + " | ".join(SCRIPTS), "explainer"),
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
        if default == "":   # follows from earlier answers (derive)
            out[key] = ""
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
    return derive(out)


def derive(a: dict[str, Any]) -> dict[str, Any]:
    """Fill what follows from other answers: the look and mascot from who is on screen, the filming machine from
    the look, the default free voice for `piper`."""
    p = G["presenters"].get(a.get("presenter") or "faceless")
    if p:
        a["mode"] = a.get("mode") or p["modes"][0]
        a["mascot"] = a.get("mascot") or p["mascot"]
    a["mascot"] = a.get("mascot") or "none"
    a["mode"] = a.get("mode") or "motion2d"
    if a.get("voice") == "piper":
        a["voice"] = G["voices"]["default"]
    if not a.get("film"):
        a["film"] = "gpu" if a["mode"] == "film3d" else "github"
    a.setdefault("gpu_cap", G["film"]["gpu_cap_default"])
    a.setdefault("script", "explainer")
    a.setdefault("presenter", "faceless")
    return a


def problems(a: dict[str, Any]) -> list[str]:
    out = []
    if not brands.SLUG.match(str(a.get("slug", ""))):
        out.append("slug: 3 to 40 lowercase letters, digits and dashes, e.g. 'deep-sea-daily'")
    if a["mode"] not in modes.MODES or not modes.MODES[a["mode"]]["ready"]:
        out.append(f"mode must be one of {', '.join(m for m, d in modes.MODES.items() if d['ready'])}")
    if a["presenter"] not in PRESENTERS:
        out.append(f"presenter must be one of {', '.join(PRESENTERS)}")
    elif a["mode"] in modes.MODES and a["mode"] not in G["presenters"][a["presenter"]]["modes"]:
        out.append(f"presenter {a['presenter']} goes with {', '.join(G['presenters'][a['presenter']]['modes'])}, "
                   f"not mode {a['mode']}")
    if a["film"] not in FILMS:
        out.append(f"film must be one of {', '.join(FILMS)}")
    elif a["mode"] == "film3d" and a["film"] == "github":
        out.append("3D films need a filming machine: --film mac (your own Mac) or --film gpu (a rented GPU)")
    if a["script"] not in SCRIPTS:
        out.append(f"script must be one of {', '.join(SCRIPTS)}")
    try:
        if float(a["gpu_cap"]) < 0:
            raise ValueError
    except (TypeError, ValueError):
        out.append("gpu_cap: a number of USD, 0 or more")
    if a["mascot"] not in MASCOTS:
        out.append(f"mascot must be one of {', '.join(MASCOTS)}")
    if a["voice"] not in VOICES:
        out.append(f"voice must be a free voice ({', '.join(FREE_VOICES)}), clone, record or google")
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
    if a["mode"] == "film3d" and a["film"] == "mac":
        out.append("3D films render on your Mac: connect it as a GitHub self-hosted runner and add the repository "
                   "variable FILM_MACHINE = mac (docs/new-brand.md, Filming)")
    if a["mode"] == "film3d" and a["film"] == "gpu":
        out.append(f"3D films render on a rented RunPod GPU: add the RUNPOD_API_KEY secret; spend never passes "
                   f"{float(a['gpu_cap']):g} USD a month (production.render3d.runpod.monthly_usd_cap)")
    if a["mode"] != "film3d" and a["film"] != "github":
        out.append(f"--film {a['film']} only matters for 3D films; mode {a['mode']} renders free on GitHub")
    if a["mascot"] == "3d":
        out.append(f"a 3D host needs its character in brands/{a['slug']}/mascot/ (mascot3d.py builds it in Blender; "
                   "docs/new-brand.md, Your host)")
    if a["mascot"] != "none":
        out.append(f"put the mascot's sheet in brands/{a['slug']}/mascot/ (2D: mascot/puppet pose0-2.png + poses.json)")
    if a["voice"] == "clone":
        out.append(f"put a 30-60 s reference recording at brands/{a['slug']}/voice/reference.m4a; the cloned voice "
                   "is made on a Mac (the FILM_MACHINE=mac runner)" + ("" if a["film"] == "mac" else
                   ", so without one choose a free voice or record"))
    if a["voice"] == "record":
        out.append("you record each script: save it as narration.mp3 in the video's folder (your assistant can do it)")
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
    provider, voice_id = {"google": ("google", "en-GB-Neural2-B"),
                          "clone": ("clone", f"brands/{a['slug']}/voice/reference.m4a"),
                          "record": ("record", "own-recording")}.get(a["voice"], ("piper", f"voices/{a['voice']}.onnx"))
    t = _set(t, r"^  tts_provider: .*$", f"  tts_provider: {provider}")
    t = _set(t, r"^  tts_voice_id: .*$", f"  tts_voice_id: {voice_id}"
             + ("   # a free voice (setup guide); fetched on first use" if provider == "piper" else ""))
    film = {"mac": "\n  render3d: {backend: local}             # the brand's own Mac (brands/MAC, FILM_MACHINE=mac)"
                   "\n  render: {machine: mac}",
            "gpu": f"\n  render3d: {{backend: runpod, runpod: {{monthly_usd_cap: {float(a['gpu_cap']):g}}}}}"
                   "   # rented GPU, never past the cap"}.get(a["film"], "") if a["mode"] == "film3d" else ""
    t = _set(t, r"^(  mascot: (none|2d|3d) .*)$", r"\1" + f"\n  presenter: {a['presenter']}" + film)
    cap = float(a["credits_cap"])
    t = _set(t, r"^    monthly_credits_cap: .*$", f"    monthly_credits_cap: {cap:g}")
    if cap == 0:
        t = _set(t, r"^    per_long_max: .*$", "    per_long_max: 0")
        t = _set(t, r"^    per_short_max: .*$", "    per_short_max: 0")
        t = _set(t, r"^    ai_clips_per_long_max: .*$", "    ai_clips_per_long_max: 0")
    t = _set(t, r'^  palette: \{bg: "#111111", (.*)accent: "#FF7A1A", (.*)\}$',
             f'  palette: {{bg: "{a["bg"]}", \\1accent: "{a["accent"]}", \\2}}')
    rules = G["script_presets"][a["script"]]["rules"]
    block = "".join(f"\n  {k}: {json.dumps(v)}" for k, v in rules.items() if k != "enabled")
    t = _set(t, r"^script_rules:\n  enabled: true$",
             f"script_rules:                    # preset: {a['script']}\n  enabled: {str(rules.get('enabled', True)).lower()}{block}")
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
    if a["mode"] == "film3d" and a["film"] == "mac" and not own_repo and a["slug"] not in modes.mac_brands():
        raise ValueError("--film mac: the Mac films only for the brands in brands/MAC; in a fresh repo of its own, "
                         "run init with --own-repo")
    d = brands.new_brand(a["slug"], a["name"], a["owner"], a["niche"], a["audience"])
    mac = config.BRANDS / "MAC"
    old_mac = mac.read_text(encoding="utf-8") if mac.exists() else None
    if own_repo:
        mac.write_text(a["slug"] + "\n" if a["mode"] == "film3d" and a["film"] == "mac" else "", encoding="utf-8")
    try:
        write_config(d / "config.yaml", a)
        cfg = config.load_brand(a["slug"])
        left = modes.check(a["slug"], cfg)
        if left:
            raise ValueError("; ".join(left))
    except Exception:
        import shutil
        shutil.rmtree(d)
        if old_mac is not None:
            mac.write_text(old_mac, encoding="utf-8")
        raise
    if own_repo:
        (config.BRANDS / "DEFAULT").write_text(a["slug"] + "\n", encoding="utf-8")
    return d


def next_steps(a: dict[str, Any]) -> list[str]:
    slug = a["slug"]
    prefix = re.sub(r"[^A-Z0-9]", "_", slug.upper())
    secrets = {"youtube": "YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN (python -m channelkit youtube-auth)",
               "tiktok": "TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET, TIKTOK_REFRESH_TOKEN",
               "instagram": "Instagram tokens, once connected"}
    steps = [f"Fill in brands/{slug}/brand.md, voice.md and roles.json (tone, topics, what the agents do)."]
    if a["voice"] in FREE_VOICES:
        steps.append(f"Fetch the voice once on this computer: python -m channelkit.guide get-voice {a['voice']} "
                     f"(listen first: {guide.sample_url(a['voice'])})")
    steps += [f"Add repository secrets for {p}: {secrets[p]} (prefix {prefix}_ when several brands share a repo)"
              for p in a["platforms"]]
    steps += [f"Make one sample video: python -m channelkit --brand {slug} new \"<title>\" --kind short, write its "
              f"script, then python -m channelkit --brand {slug} voice <id>, render <id> and qa <id>. Publishing stays off until "
              f"a sample passes QA and the owner has seen it.",
              f"Propose the agents: python -m channelkit --brand {slug} roles --live (the owner approves each role)."]
    return steps
