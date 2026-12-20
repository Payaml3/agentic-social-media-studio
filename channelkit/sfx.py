"""Per-shot sound effects for the Mac 3D films, made with Earshot (founder 2026-12-16).

Earshot (github.com/Leonxlnx/earshot, MIT) makes a sound effect from a request in words, on the machine, with
no network, no model and no API key. What it renders belongs to us, free for commercial use without credit.

make() reads a plan of sounds, one or more per beat, renders each with `earshot make`, and records them in the
video's sfx.json so QA and the next session can see what each shot got and which picks were only Earshot's guess.

The plan is a JSON list, written by the film session, which knows the shots:
    [{"beat": 0, "sound": "a fork tapping a glass bowl", "offset": 0.2}, ...]
`beat` is the beat's index in script.json and `offset` the seconds after the beat starts. Without a plan, the
beats' own `scene.sfx` entries are used (a string, or {"sound"|"kind", "offset"}).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

EARSHOT_PIN = "7a7f7c5c70d4a763a1eca4b3666af7c77e313f97"   # the commit reviewed and tested on 2026-12-16
INSTALL = f'pip install "earshot @ git+https://github.com/Leonxlnx/earshot@{EARSHOT_PIN}"'
CUT_WHOOSH = "a soft quiet whoosh"   # the one cut sound; the brief keeps whooshes quiet
SEED = 7


def earshot_bin() -> str:
    exe = shutil.which("earshot")
    if not exe:
        raise SystemExit(f"earshot is not installed: {INSTALL}")
    return exe


def plan_from_script(script: dict[str, Any]) -> list[dict[str, Any]]:
    """The beats' own scene.sfx entries as a plan."""
    plan = []
    for i, beat in enumerate(script.get("beats", [])):
        for c in (beat.get("scene") or {}).get("sfx", []) or []:
            if isinstance(c, str):
                plan.append({"beat": i, "sound": c, "offset": 0.0})
            elif isinstance(c, dict) and (c.get("sound") or c.get("kind")):
                plan.append({"beat": i, "sound": c.get("sound") or c["kind"], "offset": float(c.get("offset", 0))})
    return plan


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "sound"


def render(want: str, out: Path, exe: str, seed: int = SEED) -> dict[str, Any]:
    """One sound from words; returns Earshot's pick and whether it was only a guess."""
    out.parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run([exe, "make", want, "-o", str(out), "--seed", str(seed), "--json"],
                         capture_output=True, text=True, check=True)
    info = json.loads(res.stdout)
    take = (info.get("takes") or [{}])[0]
    return {"design": info.get("sound"), "seconds": take.get("dur_s"),
            "guess": bool(info.get("unknown")), "not_understood": info.get("unknown") or []}


def make(v, out_dir: Path, plan: list[dict[str, Any]] | None = None, cut_whoosh: bool = True) -> Path:
    """Render every planned sound into out_dir and write the video's sfx.json."""
    exe = earshot_bin()
    if plan is None:
        plan = plan_from_script(v.read("script.json") or {})
    sounds = []
    if cut_whoosh:
        name = "cut-whoosh.wav"
        sounds.append({"beat": None, "sound": CUT_WHOOSH, "offset": 0.0, "file": name,
                       **render(CUT_WHOOSH, out_dir / name, exe)})
    for n, item in enumerate(plan):
        want = str(item["sound"]).strip()
        name = f"b{int(item['beat']):02d}-{n:02d}-{_slug(want)}.wav"
        sounds.append({"beat": int(item["beat"]), "sound": want, "offset": float(item.get("offset", 0)),
                       "file": name, **render(want, out_dir / name, exe)})
    ver = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.strip()
    v.write("sfx.json", {"tool": ver or "earshot", "pin": EARSHOT_PIN, "licence": "MIT; renders are ours, no credit",
                         "folder": str(out_dir), "sounds": sounds})
    return out_dir
