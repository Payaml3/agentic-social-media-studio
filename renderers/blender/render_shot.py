"""Render one 3D shot. Run with a Python that has bpy (pip install -r renderers/blender/requirements.txt):

    python renderers/blender/render_shot.py shot.json out_dir [--preview]

shot.json: {"kit": "street", "seconds": 5, "focus": "shop_window", "move": "glide_in",
            "props": [{"type": "qr", "data": "ODD SIGNAL", "glow": [0.6, 0.75]}],
            "quality": {"scale": 100, "samples": 64, "fps": 30, "device": "OPTIX"}}
--preview renders 3 small stills (start, middle, end) to check light and framing before the full render.
Writes out_dir/clip.mp4 (or preview_*.png) and out_dir/report.json (seconds taken, frames, device).
"""
import importlib
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib  # noqa: E402
import moves  # noqa: E402
import props  # noqa: E402


def main(shot_path: str, out: str, preview: bool = False) -> dict:
    shot = json.loads(Path(shot_path).read_text())
    q = {"scale": 100, "samples": 64, "fps": 30, "device": "OPTIX", **shot.get("quality", {})}
    if preview:
        q.update(scale=30, samples=8)
    fps = q["fps"]; frames = max(2, math.ceil(shot["seconds"] * fps))
    kit = importlib.import_module(f"kits.{shot['kit']}")
    sc = lib.reset(1080, 1920, q["scale"], fps, frames, q["samples"], q["device"])
    kit.build(frames)
    anchor = kit.ANCHORS[shot["focus"]]
    for p in shot.get("props", []):
        args = {k: v for k, v in p.items() if k not in ("type", "at")}
        if p["type"] == "qr":
            args["frames"] = frames
        props.PROPS[p["type"]](kit.ANCHORS[p.get("at", shot["focus"])], **args)
    lib.camera(moves.MOVES[shot.get("move", "push_in")](anchor, frames), fstop=shot.get("fstop", 2.0))
    lib.bloom()
    out_dir = Path(out); out_dir.mkdir(parents=True, exist_ok=True)
    sc.render.image_settings.file_format = "PNG"
    todo = [1, frames // 2, frames] if preview else list(range(1, frames + 1))
    t = time.time()
    print("DEVICE", sc.cycles.device, flush=True)
    for f in todo:
        if f % 30 == 0:
            print(f"frame {f}/{frames} after {time.time() - t:.0f}s", flush=True)
        sc.frame_set(f)
        sc.render.filepath = str(out_dir / (f"preview_{f:04d}.png" if preview else f"frames/f_{f:04d}.png"))
        bpy_render()
    took = round(time.time() - t, 1)
    if not preview:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i", str(out_dir / "frames/f_%04d.png"),
                        "-vf", "scale=1080:1920:flags=lanczos", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17",
                        str(out_dir / "clip.mp4")], check=True)
    report = {"frames": len(todo), "seconds": took, "per_frame": round(took / len(todo), 2), "device": sc.cycles.device,
              "preview": preview, "kit": shot["kit"], "move": shot.get("move")}
    (out_dir / "report.json").write_text(json.dumps(report, indent=1))
    print("REPORT", json.dumps(report))
    return report


def bpy_render():
    import bpy
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    main(a[0], a[1], "--preview" in sys.argv)
