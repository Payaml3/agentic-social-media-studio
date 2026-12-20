"""AI shots for script beats (renderers/genvideo): a 3D-look still from a prompt (Qwen-Image), brought to life
with image-to-video (Wan 2.2), both open models run on a rented GPU (channelkit/runpod.py).

A beat whose scene is {"kind": "gen", "gen": {"image": "...", "motion": "..."}} gets a clip. Prompts describe
the world and the camera, never exact text or codes: those are laid over the clip by the engine. Keep one world
across a video by repeating the same setting words in every beat's image prompt.

Prompt rules (learned from the first test):
- image: the place, light and mood. No signs unless the beat sets "signs": true (then symbols only, never
  words; real words are overlaid afterwards). Asking every shot for symbol signs scattered icons everywhere.
- motion: one strong, named camera move ("fast dolly forward", "slow orbit left", "crane down") plus what
  moves in the scene (rain, neon flicker). Weak wording gives a nearly still clip.
- parked cars stay still (added to every motion prompt); moving traffic must say its direction plainly,
  e.g. "a car drives forward away from the camera", or the model may run it backwards.
- the script states, per beat, who is in the shot ("people": false, or who: "a girl holding a phone") and
  what moves with its direction ("moving": "a red bus drives toward the camera"). The video model gets these
  as instructions, and the inspector fails a clip that shows anything else. A shot where something besides
  the camera, rain and light moves sets "objects_move": true; otherwise measured motion (optical flow)
  of any object fails the clip.
"""
from __future__ import annotations

import io
import json
import tarfile
from pathlib import Path
from typing import Any

from . import config, scene3d
from .video import Video

GEN_DIR = config.ROOT / "renderers" / "genvideo"


# the bigger video model: two 14B experts (better motion), 16 fps native; needs an 80 GB GPU to run without offload
WAN_14B = {"video_model": "Wan-AI/Wan2.2-I2V-A14B-Diffusers", "fps": 16, "guidance": 3.5, "video_steps": 30,
           "offload": True,  # two 14B experts + T5 do not fit 80 GB together; swap whole models, not layers
           "runpod": {"gpu": "NVIDIA A100 80GB PCIe", "fallback_gpus": ["NVIDIA A100-SXM4-80GB", "NVIDIA H100 80GB HBM3",
                                                                     "NVIDIA H100 PCIe", "NVIDIA H100 NVL"],
                      "usd_per_hour": 2.7, "disk": 260}}


def settings(v: Video | None = None) -> dict[str, Any]:
    """Engine settings; a video's script.json can override them with "gen_settings" (e.g. {"model": "14b"})."""
    base = _settings()
    own = ((v.read("script.json", {}) or {}).get("gen_settings", {}) if v else {}) or {}
    if own.get("model") == "14b":
        base = {**base, **{k: x for k, x in WAN_14B.items() if k != "runpod"}, "runpod": {**base["runpod"], **WAN_14B["runpod"]}}
    return {**base, **{k: x for k, x in own.items() if k not in ("model", "runpod")},
            "runpod": {**base["runpod"], **(own.get("runpod") or {})}}


def _settings() -> dict[str, Any]:
    return {"image_steps": 40, "video_steps": 40,
            "runpod": {"gpu": "NVIDIA L40S", "fallback_gpus": ["NVIDIA RTX 6000 Ada Generation", "NVIDIA L40", "NVIDIA RTX A6000",
                                                         "NVIDIA A40", "NVIDIA A100 80GB PCIe"],
                       "usd_per_hour": 1.11, "disk": 150, "max_minutes_per_job": 90,
                       # founder said yes to a storage volume on 2026-12-11 (about 7 USD a month; 120 GB = 8.40 USD, as the
                       # three models take about 97 GB), switched on once the first full AI Short is judged good:
                       # "volume": {"name": "odd-signal-models", "size_gb": 120},
                       },
            **((config.load().get("production", {}) or {}).get("genvideo", {}) or {})}


def shots(v: Video) -> list[dict[str, Any]]:
    s = settings(v)
    wpm = (config.load().get("production", {}) or {}).get("words_per_minute", 150)
    out = []
    for i, b in enumerate((v.read("script.json", {}) or {}).get("beats", [])):
        sc = b.get("scene", {})
        if sc.get("kind") != "gen":
            continue
        g = sc.get("gen", {})
        if g.get("judge_file"):  # inspector self-test: judge a known clip, generate nothing
            out.append({"beat": i, "name": f"b{i:02d}", "job": {"judge_file": g["judge_file"], "image_prompt": g.get("image", ""),
                        "motion_prompt": g.get("motion", ""), "people": g.get("people", False), "moving": g.get("moving", ""),
                        "moving_objects": bool(g.get("objects_move") or g.get("people"))}})
            continue
        if not g.get("image") or not g.get("motion"):
            raise ValueError(f"beat {i}: an AI shot needs gen.image and gen.motion prompts")
        out.append({"beat": i, "name": f"b{i:02d}", "job": {
            "image_prompt": g["image"], "motion_prompt": g["motion"], "seed": g.get("seed", 7 + i),
            "people": g.get("people", False), "moving": g.get("moving", ""),
            "moving_objects": bool(g.get("objects_move") or g.get("people")), "signs": bool(g.get("signs")),
            "seconds": g.get("seconds", scene3d.beat_seconds(b.get("text", ""), wpm, 0.6)),
            "image_steps": s["image_steps"], "video_steps": s["video_steps"],
            **{k: s[k] for k in ("video_model", "fps", "guidance", "offload") if k in s}}})
    return out


def write_jobs(v: Video) -> Path:
    root = v.dir / "render" / "gen"
    (root / "jobs").mkdir(parents=True, exist_ok=True)
    for s in shots(v):
        (root / "jobs" / f"{s['name']}.json").write_text(json.dumps(s["job"], indent=1))
    return root


def package(v: Video) -> bytes:
    root = write_jobs(v)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        t.add(GEN_DIR, arcname="genvideo", filter=lambda ti: None if "__pycache__" in ti.name else ti)
        t.add(GEN_DIR / "run.sh", arcname="run.sh")
        t.add(root / "jobs", arcname="jobs")
        # gen.py starts no new clip past this, so the run delivers (with safe shots) before the pod's time cap
        budget = json.dumps({"seconds": (settings(v)["runpod"]["max_minutes_per_job"] - 15) * 60}).encode()
        ti = tarfile.TarInfo("budget.json"); ti.size = len(budget)
        t.addfile(ti, io.BytesIO(budget))
    return buf.getvalue()


def clip_for(v: Video, beat: int) -> Path | None:
    p = v.dir / "render" / "gen" / f"b{beat:02d}" / "clip.mp4"
    return p if p.exists() else None
