"""The automatic inspector: a vision model watches a clip (8 frames in order) and answers a fixed checklist.

    from inspect_clip import Inspector
    verdict = Inspector().judge("clip.mp4", job)   # {"pass": bool, "problems": [...], "scores": {...}}

Qwen3-VL (open weights) runs on the same rented GPU next to the video model. A clip passes only if every
hard check is clean; the caller retries a failed clip and falls back to a safe camera move over the still.
"""
import json
import re

import imageio.v3 as iio
import torch
from PIL import Image

from motion_flow import independent_motion

MODEL = "Qwen/Qwen3-VL-8B-Instruct"
HARD = ["unwanted_people", "wrong_motion", "garbled_text", "stray_symbols", "deformation", "flicker"]
QUESTION = """You are a strict quality inspector for short animated videos. These are {n} frames of one clip,
in time order (first to last). The clip was meant to show: "{want}".
People allowed in this shot: {people}.
What the script says moves, and how: {moving}. Everything else should stay still apart from rain, light and camera.

Answer ONLY with JSON, no prose:
{{"unwanted_people": true|false,   // a person or figure appears and people are NOT allowed
  "wrong_motion": true|false,      // something moves that should not, or moves backwards/sideways/unnaturally
  "garbled_text": true|false,      // readable-looking but meaningless letters or words are visible
  "stray_symbols": true|false,     // glowing signs, icons or symbols that don't belong (signs allowed: {signs}), or any symbol on a face or eye
  "deformation": true|false,       // warped or melting buildings, cars, faces, hands; objects changing shape
  "flicker": true|false,           // objects appear/disappear or jump between frames
  "matches_prompt": 1-5,           // how well it shows what was meant
  "looks_cinematic": 1-5,          // lighting, composition, 3D animated film quality
  "notes": "one short sentence"}}"""


MOTION_Q = """These are 3 frames of one clip: first, middle and last. The camera may move, so judge every
vehicle and object RELATIVE to the kerb, road markings and buildings next to it, not relative to the frame.
Script says only this moves: {moving}.
For each vehicle or object, did it change position relative to its surroundings? Look closely at parked cars.
Answer ONLY with JSON: {{"moved_against_script": true|false, "what": "short description or empty"}}"""


def frames(path, n=8, size=448):
    vid = iio.imread(path, plugin="pyav")
    idx = [round(i * (len(vid) - 1) / (n - 1)) for i in range(n)]
    out = []
    for i in idx:
        im = Image.fromarray(vid[i]); im.thumbnail((size, size)); out.append(im)
    return out


class Inspector:
    def __init__(self):
        from transformers import AutoModelForImageTextToText, AutoProcessor
        self.proc = AutoProcessor.from_pretrained(MODEL)
        self.model = AutoModelForImageTextToText.from_pretrained(MODEL, torch_dtype=torch.bfloat16, device_map="cuda")

    def ask(self, images, text):
        msgs = [{"role": "user", "content": [*({"type": "image", "image": im} for im in images),
                                             {"type": "text", "text": text}]}]
        inputs = self.proc.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True,
                                               return_dict=True, return_tensors="pt").to(self.model.device)
        out = self.model.generate(**inputs, max_new_tokens=300, do_sample=False)
        return self.proc.batch_decode(out[:, inputs["input_ids"].shape[1]:], skip_special_tokens=True)[0]

    def judge(self, clip, job):
        fr = frames(clip)
        raw = self.ask(fr, QUESTION.format(n=len(fr), want=job.get("image_prompt", "") + " / " + job.get("motion_prompt", ""),
                                          people="yes: " + str(job["people"]) if job.get("people") else "no",
                                          moving=job.get("moving") or "nothing but the camera",
                                          signs="yes" if job.get("signs") else "no"))
        m = re.search(r"\{.*\}", raw, re.S)
        try:
            v = json.loads(re.sub(r"//[^\n]*", "", m.group(0))) if m else {}
        except json.JSONDecodeError:
            v = {}
        if not v:  # an answer we can't read is a failure, never a pass
            return {"pass": False, "problems": ["inspector_unreadable"], "raw": raw[:300]}
        if job.get("people"):
            v["unwanted_people"] = False
        # VLMs miss motion across 8 small frames; a focused check at higher resolution on first/middle/last
        big = frames(clip, n=3, size=896)
        raw2 = self.ask(big, MOTION_Q.format(moving=job.get("moving") or "nothing but the camera"))
        m2 = re.search(r"\{.*\}", raw2, re.S)
        try:
            mv = json.loads(m2.group(0)) if m2 else {"moved_against_script": True, "what": "unreadable"}
        except json.JSONDecodeError:
            mv = {"moved_against_script": True, "what": "unreadable"}
        v["motion_check"] = mv
        if mv.get("moved_against_script"):
            v["wrong_motion"] = True
        # the model alone passed cars driving backwards, so motion is also measured (optical flow);
        # when the script says only the camera moves, anything moving on its own fails the clip
        flow = independent_motion(clip)
        v["flow_check"] = flow
        if flow["moving"] and not job.get("moving_objects", False):
            v["wrong_motion"] = True
        problems = [k for k in HARD if v.get(k)]
        if int(v.get("matches_prompt", 0)) < 3:
            problems.append("off_prompt")
        if int(v.get("looks_cinematic", 0)) < 3:
            problems.append("low_quality")
        return {"pass": not problems, "problems": problems, "scores": v}
