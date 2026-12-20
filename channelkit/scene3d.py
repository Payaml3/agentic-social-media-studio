"""3D shots for script beats (renderers/blender). A beat whose scene is {"kind": "3d", "shot": {...}} gets a
Blender clip rendered for it; renderers/mascot-ar plays that clip full-bleed under the mascot and the captions.

The scriptwriter picks per beat, from the story: a kit (the world), a focus (a named place in it), a move
(how the camera travels) and props (the story object, e.g. a QR code). See renderers/blender/README.md.

Backends:
- local:  Blender's Python on this machine (CPU here; slow, fine for previews)
- runpod: a rented GPU, started for the job and deleted after it (channelkit/runpod.py)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import config
from .video import Video

BLENDER_DIR = config.ROOT / "renderers" / "blender"
KITS = {p.stem for p in (BLENDER_DIR / "kits").glob("*.py") if p.stem != "__init__"}
MOVES = {"glide_in", "push_in", "orbit", "crane_down", "pan_across"}


def settings() -> dict[str, Any]:
    return {"backend": "runpod", "fps": 30, "samples": 64, "scale": 100, "pad_seconds": 0.6,
            **((config.load().get("production", {}) or {}).get("render3d", {}) or {})}


def beat_seconds(text: str, wpm: int, pad: float) -> float:
    """How long a beat is on screen: its words at the brand's speaking rate, plus a little slack (Remotion cuts
    the clip where the next beat starts, so a clip a bit too long is fine; too short would freeze)."""
    return round(len(re.findall(r"[\w'’,.]+", text)) * 60 / wpm + pad, 2)


def shots(v: Video, backend: str | None = None) -> list[dict[str, Any]]:
    """One shot spec per 3D beat, with its beat index, validated against the kits and moves that exist."""
    s = settings()
    wpm = (config.load().get("production", {}) or {}).get("words_per_minute", 150)
    out = []
    for i, b in enumerate((v.read("script.json", {}) or {}).get("beats", [])):
        sc = b.get("scene", {})
        if sc.get("kind") != "3d":
            continue
        shot = dict(sc.get("shot", {}))
        if shot.get("kit") not in KITS:
            raise ValueError(f"beat {i}: unknown kit {shot.get('kit')!r} (have {sorted(KITS)})")
        if shot.get("move", "push_in") not in MOVES:
            raise ValueError(f"beat {i}: unknown move {shot.get('move')!r} (have {sorted(MOVES)})")
        if not shot.get("focus"):
            raise ValueError(f"beat {i}: a 3D shot needs a focus (a named place in the kit)")
        shot.setdefault("seconds", beat_seconds(b.get("text", ""), wpm, s["pad_seconds"]))
        shot["quality"] = {"fps": s["fps"], "samples": s["samples"], "scale": s["scale"],
                           "device": "OPTIX" if (backend or s["backend"]) == "runpod" else "CPU", **shot.get("quality", {})}
        out.append({"beat": i, "name": f"b{i:02d}", "shot": shot})
    return out


def write_jobs(v: Video, backend: str | None = None) -> Path:
    """render/3d/jobs/<name>.json for every 3D beat. Returns the 3d folder."""
    root = v.dir / "render" / "3d"
    (root / "jobs").mkdir(parents=True, exist_ok=True)
    for s in shots(v, backend):
        (root / "jobs" / f"{s['name']}.json").write_text(json.dumps(s["shot"], indent=1))
    return root


def kits_needed(v: Video) -> list[str]:
    return sorted({s["shot"]["kit"] for s in shots(v)})


def render_local(v: Video, preview: bool = False, python: str | None = None) -> list[Path]:
    root = write_jobs(v, "local")
    py = python or os.environ.get("BLENDER_PYTHON") or sys.executable
    subprocess.run([sys.executable, str(BLENDER_DIR / "assets.py"), *kits_needed(v)], check=True)
    done = []
    for job in sorted((root / "jobs").glob("*.json")):
        out = root / job.stem
        cmd = [py, str(BLENDER_DIR / "render_shot.py"), str(job), str(out)] + (["--preview"] if preview else [])
        subprocess.run(cmd, check=True, cwd=BLENDER_DIR)
        done.append(out / ("report.json" if preview else "clip.mp4"))
    return done


def render(v: Video, backend: str | None = None, preview: bool = False) -> list[Path]:
    backend = backend or settings()["backend"]
    from . import genvideo
    if genvideo.shots(v):  # AI shots always run on the rented GPU
        from . import runpod
        done = runpod.render(v, preview, engine="gen")
        if not shots(v):
            return done
    if not shots(v):
        return []
    if backend == "local":
        return render_local(v, preview)
    if backend == "runpod":
        from . import runpod
        return runpod.render(v, preview)
    raise ValueError(f"unknown 3D backend {backend!r}")


def clip_for(v: Video, beat: int) -> Path | None:
    p = v.dir / "render" / "3d" / f"b{beat:02d}" / "clip.mp4"
    return p if p.exists() else None
