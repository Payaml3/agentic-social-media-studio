"""AI shots: a 3D-look still from a text prompt (Qwen-Image), then that still brought to life (Wan 2.2 image-to-video).

    python gen.py jobs_dir out_dir

Each jobs/<name>.json: {"image_prompt", "motion_prompt", "seconds", "seed"?, "image_steps"?, "video_steps"?}
Writes out/<name>/{still.png, clip.mp4, report.json}. Both models are open weights (Apache 2.0) and run on the
rented GPU, so a shot costs GPU minutes only. Exact text, numbers and QR codes are never generated here: the
engine lays those over the clip afterwards.
"""
import gc
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import torch

IMAGE_MODEL = "Qwen/Qwen-Image"
VIDEO_MODEL = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"
STYLE = ("cinematic 3D animated film still, detailed stylised realism, game-engine render, volumetric light, "
         "shallow depth of field, rich colour, no words, no letters, no watermark")
# a beat with signs in it (a street of shops) says signs: true; asking every shot for symbol-only signs made the
# model scatter neon icons everywhere, even inside a cat's pupil (cats Short, 2026-12-11)
SIGNS = "any signs show simple glowing shapes only, never words"
NO_SIGNS = "signs, neon signs, icons, symbols, glowing symbols, emblems, pictograms, stickers"
NEG = "text, words, letters, writing, watermark, logo, blurry, low quality, distorted, deformed, extra limbs, ugly"
# video models often run vehicles backwards; parked cars stay put, traffic only when the beat asks for it
VEHICLES = ("cars driving backwards, cars reversing, vehicles sliding, moving parked cars, "
            "objects moving in the wrong direction, morphing")
NO_PEOPLE = "people, person, human, pedestrian, crowd, figure, man, woman, character walking into frame"


def neg(j):
    """Video and image models add people unless told not to; a beat that wants a person says people: true."""
    n = f"{NEG}, {VEHICLES}" + ("" if j.get("signs") else f", {NO_SIGNS}")
    return n if j.get("people") else f"{n}, {NO_PEOPLE}"


def log(*a):
    print(*a, flush=True)


def free():
    gc.collect(); torch.cuda.empty_cache()


def stills(jobs, out):
    from diffusers import DiffusionPipeline
    t = time.time()
    # 20B image model: weights stored in FP8 and computed in bf16 layer by layer (half the memory of bf16,
    # near full speed; bitsandbytes 8-bit left the GPU idle)
    pipe = DiffusionPipeline.from_pretrained(IMAGE_MODEL, torch_dtype=torch.bfloat16)
    pipe.transformer.enable_layerwise_casting(storage_dtype=torch.float8_e4m3fn, compute_dtype=torch.bfloat16)
    pipe.to("cuda")
    log(f"STEP image model ready after {time.time() - t:.0f}s")
    for name, j in jobs:
        if j.get("judge_file"):
            continue
        t = time.time()
        img = pipe(prompt=f"{j['image_prompt']}. {STYLE}" + (f", {SIGNS}" if j.get("signs") else ""), negative_prompt=neg(j), width=j.get("image_width", 928), height=j.get("image_height", 1664),
                   num_inference_steps=j.get("image_steps", 40), true_cfg_scale=4.0,
                   generator=torch.Generator("cpu").manual_seed(j.get("seed", 7))).images[0]
        (out / name).mkdir(parents=True, exist_ok=True)
        img.save(out / name / "still.png")
        j["_image_s"] = round(time.time() - t, 1)
        log(f"STEP still {name} after {j['_image_s']}s")
    del pipe


PROBLEM_WORDS = {"unwanted_people": NO_PEOPLE, "wrong_motion": VEHICLES, "garbled_text": "text, letters, signs with words", "stray_symbols": "signs, icons, glowing symbols, pictograms",
                 "deformation": "warping, melting, deformed buildings, deformed cars", "flicker": "flicker, popping objects"}


def motion_text(j):
    """The script's motion for this beat, plus what moves (with direction) and what must stay still."""
    t = j["motion_prompt"]
    if j.get("moving"):
        t += f". Only this moves: {j['moving']}"
    return t + ". Parked cars and buildings stay completely still. Physically correct motion."


def upscale(src, dst):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", "scale=1080:1920:flags=lanczos",
                    "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", str(dst)], check=True)


def fallback(still, seconds, dst, fps=24):
    """The safe shot: a slow push-in over the approved still. It cannot have motion errors."""
    n = int(seconds * fps)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(still), "-vf",
                    f"scale=2160:3840,zoompan=z='1+0.12*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={n}:s=1080x1920:fps={fps}",
                    "-frames:v", str(n), "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", str(dst)], check=True)


def clips(jobs, out, attempts=3, deadline=None):
    """Generate every clip, then judge them all, then remake only the failures, up to `attempts` rounds.

    The video model and the inspector take turns on the GPU (each loads in about 20 s), so both run at full
    speed; sharing the GPU meant CPU offload, which made a clip take 20 minutes instead of 5. Past the
    deadline no new clip starts: what is left gets the safe still push-in, so a run always delivers."""
    from diffusers import WanImageToVideoPipeline
    from diffusers.utils import export_to_video
    from PIL import Image
    from inspect_clip import Inspector
    first = next((j for _, j in jobs if not j.get("judge_file")), {})
    model = first.get("video_model", VIDEO_MODEL)   # one video model per run
    fps = first.get("fps", 24)
    late = lambda: deadline is not None and time.time() > deadline
    todo, state = [], {}
    for name, j in jobs:
        d = out / name; d.mkdir(parents=True, exist_ok=True)
        if j.get("judge_file"):
            todo.append((name, j))  # inspector self-test: judged, never generated
            continue
        frames = int(round(j.get("seconds", 5) * fps / 4)) * 4 + 1  # Wan wants 4k+1 frames
        state[name] = {"j": j, "d": d, "frames": frames, "avoid": neg(j), "tries": [], "passed": False, "t": 0.0}
    tests = [(n, j) for n, j in todo]
    pending = list(state)
    for k in range(attempts):
        if not pending and not (k == 0 and tests):
            break
        if pending and not late():
            t = time.time()
            pipe = WanImageToVideoPipeline.from_pretrained(model, torch_dtype=torch.bfloat16)
            if first.get("offload"):
                pipe.enable_model_cpu_offload()  # whole-model swaps: a few per clip, not per layer
            else:
                pipe = pipe.to("cuda")
            log(f"STEP video model ready after {time.time() - t:.0f}s (round {k + 1})")
            for name in pending:
                if late():
                    log(f"STEP deadline reached, {name} gets the safe shot"); break
                s, t = state[name], time.time()
                w, h = s["j"].get("width", 704), s["j"].get("height", 1280)  # Wan 2.2 5B's 720p, vertical
                img = Image.open(s["d"] / "still.png").convert("RGB").resize((w, h), Image.LANCZOS)
                try:
                    video = pipe(image=img, prompt=motion_text(s["j"]), negative_prompt=s["avoid"], width=w, height=h,
                                 num_frames=s["frames"], num_inference_steps=s["j"].get("video_steps", 40),
                                 guidance_scale=s["j"].get("guidance", 5.0),
                                 generator=torch.Generator("cuda").manual_seed(s["j"].get("seed", 7) + 1000 * k)).frames[0]
                except Exception as e:  # e.g. out of GPU memory: this try fails, the run goes on
                    log(f"STEP clip {name} error: {type(e).__name__}: {str(e)[:200]}"); free(); continue
                export_to_video(video, str(s["d"] / "raw.mp4"), fps=fps)
                s["t"] += time.time() - t
                log(f"STEP clip {name} made in {time.time() - t:.0f}s (try {k + 1})")
            del pipe; free()
        made = [n for n in pending if (state[n]["d"] / "raw.mp4").exists()]
        if not made and not (k == 0 and tests):
            break
        t = time.time()
        judge = Inspector()
        log(f"STEP inspector ready after {time.time() - t:.0f}s")
        if k == 0:
            for name, j in tests:
                v = judge.judge(str(Path(__file__).parent / j["judge_file"]), j)
                log(f"STEP judged {name}: {json.dumps(v)}")
                (out / name / "report.json").write_text(json.dumps({"inspector_test": True, "verdict": v}))
        for name in made:
            s = state[name]
            v = judge.judge(str(s["d"] / "raw.mp4"), s["j"])
            s["tries"].append(v)
            log(f"STEP clip {name} try {k + 1}: {'PASS' if v['pass'] else 'FAIL ' + ','.join(v['problems'])}")
            if v["pass"]:
                s["passed"] = True
                upscale(s["d"] / "raw.mp4", s["d"] / "clip.mp4")
            else:
                s["avoid"] += ", " + ", ".join(PROBLEM_WORDS.get(p, "") for p in v["problems"] if p in PROBLEM_WORDS)
            (s["d"] / "raw.mp4").unlink(missing_ok=True)
        del judge; free()
        pending = [n for n in pending if not state[n]["passed"]]
    for name, s in state.items():
        if not s["passed"]:
            fallback(s["d"] / "still.png", s["j"].get("seconds", 5), s["d"] / "clip.mp4", fps)
            log(f"STEP clip {name}: no passing try, using the safe still push-in")
        rep = {"frames": s["frames"], "fps": fps, "image_seconds": s["j"].get("_image_s"), "video_seconds": round(s["t"], 1),
               "attempts": len(s["tries"]), "passed": s["passed"], "fallback": not s["passed"], "verdicts": s["tries"],
               "image_model": IMAGE_MODEL, "video_model": model}
        (s["d"] / "report.json").write_text(json.dumps(rep))
        log(f"REPORT {name} " + json.dumps({k: rep[k] for k in ("video_seconds", "attempts", "passed", "fallback")}))


START = time.time()


def main(jobs_dir, out_dir):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    jobs = [(p.stem, json.loads(p.read_text())) for p in sorted(Path(jobs_dir).glob("*.json"))]
    log("DEVICE", torch.cuda.get_device_name(0), f"{torch.cuda.get_device_properties(0).total_memory / 2**30:.0f} GB")
    budget = Path(jobs_dir).parent / "budget.json"   # seconds this run may take, from channelkit.genvideo
    deadline = START + json.loads(budget.read_text())["seconds"] if budget.exists() else None
    stills(jobs, out)
    free()
    log(f"STEP GPU memory free {torch.cuda.mem_get_info()[0] / 2**30:.0f} GB")
    clips(jobs, out, deadline=deadline)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
