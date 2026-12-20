"""AR style: the brand's mascot over realistic shots, rendered by renderers/mascot-ar (Remotion).

This module does everything before the render, in Python:
  word timing   narration + script beats -> per-word start/end (silence detection, no paid API)
  mouth         narration loudness per frame, which drives the mascot's mouth
  mix           narration + synthesised music and sound effects on scene changes (no licences needed)
  props         one props.json the Remotion template reads; assets copied into its public/ folder

A video's script.json beats carry a "scene" dict; see renderers/mascot-ar/README.md for the schema.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np

from . import config
from .video import Video

FPS = 30
SR = 44100
RENDERER = config.ROOT / "renderers" / "mascot-ar"
END_CARD_SECONDS = 3.5   # long enough to read on a looping player (TikTok, Reels)


# ---------- audio helpers ----------
def load_mono(path: Path, sr: int = SR) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(float) / 32768


def speech_segments(audio: np.ndarray, sr: int = SR, noise_db: float = -32, min_gap: float = 0.18) -> list[tuple[float, float]]:
    """Spans of speech, split at silences longer than min_gap (the same rule as ffmpeg silencedetect)."""
    hop = int(sr * 0.01)
    n = len(audio) // hop
    if n == 0:
        return []
    rms = np.sqrt(np.mean(audio[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    loud = 20 * np.log10(rms) > noise_db
    segs, start, quiet = [], None, 0
    for i, on in enumerate(loud):
        t = i * hop / sr
        if on:
            if start is None:
                start = t
            quiet = 0
        elif start is not None:
            quiet += 1
            if quiet * hop / sr >= min_gap:
                segs.append((start, t - quiet * hop / sr + hop / sr))
                start, quiet = None, 0
    if start is not None:
        segs.append((start, n * hop / sr))
    return [(s, e) for s, e in segs if e - s > 0.05]


def _phrases(text: str) -> list[str]:
    out, cur = [], []
    for w in text.split():
        cur.append(w)
        if re.search(r"[.,!?:;]$", w):
            out.append(" ".join(cur)); cur = []
    if cur:
        out.append(" ".join(cur))
    return out


def word_timing(texts: list[str], audio: np.ndarray, sr: int = SR) -> tuple[list[dict[str, Any]], list[int]]:
    """Per-word timings for the whole narration, and the index of each text's first word.

    Characters are spread evenly over speech time (silences skipped), then every phrase start (after
    . , ? ! : ;) is snapped to the nearest point where speech resumes after a pause, if one is within
    0.7 s. Narrators pause at punctuation, so this lands captions and scene cuts on the right word
    without a paid alignment service."""
    from .align import align
    exact = align(texts, audio, sr)
    if exact:  # forced alignment worked: every script word has its spoken time
        out, first, j = [], [], 0
        for t in texts:
            first.append(j if t.split() else -1)
            for w in t.split():
                item = dict(exact[j])
                if re.search(r"[.!?,]$", w):
                    item["pageBreakAfter"] = True
                out.append(item); j += 1
        return out, first
    segs = speech_segments(audio, sr) or [(0.0, len(audio) / sr)]
    cum = np.concatenate([[0.0], np.cumsum([e - s for s, e in segs])]); S = cum[-1]
    def real(x: float, end: bool = False) -> float:
        for i, (s0, e0) in enumerate(segs):
            if x < cum[i + 1] - 1e-9 or (end and x <= cum[i + 1] + 1e-9) or i == len(segs) - 1:
                return s0 + min(max(x - cum[i], 0.0), e0 - s0)
        return segs[-1][1]
    def speech(t: float) -> float:
        for i, (s0, e0) in enumerate(segs):
            if t <= e0:
                return cum[i] + max(0.0, t - s0)
        return S
    words, owner, phrase_start = [], [], []
    for i, t in enumerate(texts):
        for k, w in enumerate(t.split()):
            prev = words[-1][0] if words else ""
            phrase_start.append(not words or bool(re.search(r"[.,!?:;]$", prev)))
            words.append((w, i))
    lens = [len(w) + 1 for w, _ in words]; pos = np.concatenate([[0], np.cumsum(lens)]); C = pos[-1]
    # two passes: sentence ends first (wide window), then commas (narrow), each from the current alignment
    anchors = {0.0: 0.0, float(C): float(S)}
    resume = [float(cum[i]) for i in range(1, len(segs))]
    pause = {float(cum[i]): segs[i][0] - segs[i - 1][1] for i in range(1, len(segs))}  # longer pauses win ties
    for pattern, tol in ((r"[.!?]$", 1.6), (r"[,:;]$", 0.6)):
        for j in range(1, len(words)):
            if not re.search(pattern, words[j - 1][0]) or float(pos[j]) in anchors:
                continue
            ks = sorted(anchors); est_s = float(np.interp(pos[j], ks, [anchors[k] for k in ks]))
            lo = max((anchors[k] for k in ks if k < pos[j]), default=0.0); hi = min((anchors[k] for k in ks if k > pos[j]), default=S)
            options = [r for r in resume if lo + 1e-6 < r < hi - 1e-6 and r not in anchors.values()]
            if options:
                best = min(options, key=lambda r: abs(real(r) - real(est_s)) - 1.5 * pause[r])
                if abs(real(best) - real(est_s)) < tol:
                    anchors[float(pos[j])] = best
    anchors_c = sorted(anchors); anchors_s = [anchors[k] for k in anchors_c]
    at = lambda c: float(np.interp(c, anchors_c, anchors_s))
    out, first = [], [-1] * len(texts)
    for j, (w, i) in enumerate(words):
        if first[i] < 0:
            first[i] = j
        item = {"word": w, "startMs": round(real(at(pos[j])) * 1000), "endMs": round(real(at(pos[j + 1] - 1), end=True) * 1000)}
        if re.search(r"[.!?,]$", w):
            item["pageBreakAfter"] = True
        out.append(item)
    return out, first


def mouth(audio: np.ndarray, sr: int = SR, fps: int = FPS) -> list[float]:
    hop = sr // fps
    amp = [float(np.sqrt(np.mean(audio[i:i + hop] ** 2))) for i in range(0, len(audio) - hop + 1, hop)]
    mx = np.percentile([a for a in amp if a > 0] or [1], 95) or 1
    return [round(min(1.0, a / mx), 3) for a in amp]


# ---------- music and sound effects (synthesised, licence-free) ----------
def music_bed(duration: float, seed: int = 7) -> np.ndarray:
    """A light 88 bpm bed (four chords, soft kick, hats), synthesised so it needs no licence."""
    n = int(SR * duration)
    rng = np.random.default_rng(seed)
    f = lambda m: 440 * 2 ** ((m - 69) / 12)
    beat = 60 / 88; bar = 4 * beat
    music = np.zeros(n)
    for b in range(int(duration / bar) + 1):
        s = int(b * bar * SR); L = min(int(bar * SR), n - s)
        if L <= 0:
            break
        tt = np.arange(L) / SR
        env = np.minimum(1, np.minimum(tt / 0.3, (L / SR - tt) / 0.4))
        for m in [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]][b % 4]:
            music[s:s + L] += 0.05 * (np.sin(2 * np.pi * f(m) * tt) + 0.3 * np.sin(4 * np.pi * f(m) * tt)) * env
        for k in range(4):
            ks = s + int(k * beat * SR); KL = int(0.18 * SR)
            if ks + KL < n:
                kt = np.arange(KL) / SR
                music[ks:ks + KL] += 0.22 * np.sin(2 * np.pi * (50 + 90 * np.exp(-kt * 30)) * kt) * np.exp(-kt * 18)
            hs = ks + int(beat / 2 * SR); HL = int(0.04 * SR)
            if hs + HL < n:
                music[hs:hs + HL] += 0.03 * rng.standard_normal(HL) * np.exp(-np.arange(HL) / SR * 90)
    fade = min(n, int(1.5 * SR))
    if fade:
        music[-fade:] *= np.linspace(1, 0, fade)
    return music


def mix(voice: np.ndarray, duration: float, cues: list[tuple[float, str]], out: Path, seed: int = 7) -> None:
    n = int(SR * duration)
    rng = np.random.default_rng(seed)
    music = music_bed(duration, seed)
    def whoosh():
        N = int(0.35 * SR); x = np.convolve(rng.standard_normal(N), np.ones(30) / 30, "same")
        return 0.08 * x * np.sin(np.linspace(0, np.pi, N)) ** 2   # founder 2026-12-10: softer scene whoosh (was 0.25)
    def pop():
        tt = np.arange(int(0.12 * SR)) / SR
        return 0.35 * np.sin(2 * np.pi * (900 - 2500 * tt) * tt) * np.exp(-tt * 40)
    def ding():
        tt = np.arange(int(0.6 * SR)) / SR
        return 0.18 * (np.sin(2 * np.pi * 1320 * tt) + 0.5 * np.sin(2 * np.pi * 1980 * tt)) * np.exp(-tt * 6)
    def crack():
        tt = np.arange(int(0.5 * SR)) / SR
        return 0.4 * rng.standard_normal(len(tt)) * np.exp(-tt * 25) * (rng.random(len(tt)) > 0.3)
    def hiss():
        N = int(2.5 * SR); x = rng.standard_normal(N); x = x - np.convolve(x, np.ones(8) / 8, "same")
        return 0.06 * x * np.sin(np.linspace(0, np.pi, N))
    def drill():
        tt = np.arange(int(0.8 * SR)) / SR
        return 0.10 * np.sign(np.sin(2 * np.pi * (140 + 30 * np.sin(tt * 40)) * tt)) * np.sin(np.linspace(0, np.pi, len(tt)))
    kinds = {"whoosh": whoosh, "pop": pop, "ding": ding, "crack": crack, "hiss": hiss, "drill": drill}
    sfx = np.zeros(n)
    for at, kind in cues:
        if kind in kinds:
            sig = kinds[kind](); s = int(max(0, at) * SR); e = min(n, s + len(sig))
            if e > s:
                sfx[s:e] += sig[: e - s]
    v = np.pad(voice, (0, max(0, n - len(voice))))[:n]
    out_sig = 0.55 * music + sfx + v
    out_sig = out_sig / max(1.0, np.abs(out_sig).max() / 0.95)
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((out_sig * 32767).astype(np.int16).tobytes())


# ---------- props ----------
def narration_file(v: Video) -> Path:
    for name in ("narration.wav", "narration.mp3"):
        if (v.dir / name).exists():
            return v.dir / name
    # media stays out of git: a fresh checkout (a render job) fetches the voice from where it was made
    for a in v.read("assets.json", []) or []:
        if a.get("file", "").startswith("narration.") and a.get("url", "").startswith("https://"):
            import urllib.request
            req = urllib.request.Request(a["url"], headers={"User-Agent": "odd-signal-render/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                (v.dir / a["file"]).write_bytes(r.read())
            return v.dir / a["file"]
    raise FileNotFoundError(f"{v.id}: no narration.wav or narration.mp3 (voice stage)")


def puppet_dir() -> Path:
    return config.brand_dir() / "mascot" / "puppet"


def build(v: Video) -> Path:
    """Write renderers/mascot-ar/public/<id>/ (props.json, mix.wav, assets, mascot poses). Returns props.json."""
    script = v.read("script.json", {}) or {}
    beats = script.get("beats", [])
    if not beats or not all("scene" in b for b in beats):
        raise ValueError(f"{v.id}: every script beat needs a 'scene' for the AR style (see renderers/mascot-ar/README.md)")
    voice = load_mono(narration_file(v))
    words, first = word_timing([b["text"] for b in beats], voice)
    starts = [words[i]["startMs"] / 1000 if i >= 0 else 0.0 for i in first]
    starts[0] = 0.0
    talk_end = len(voice) / SR
    duration = round(talk_end + END_CARD_SECONDS, 2)
    pub = RENDERER / "public" / v.id
    if pub.exists():
        shutil.rmtree(pub)
    (pub / "assets").mkdir(parents=True)
    scenes, cues = [], []
    for b, at in zip(beats, starts):
        sc = dict(b["scene"]); sc["at"] = round(at, 3)
        if sc.get("img"):
            src = v.dir / sc["img"]
            shutil.copy(src, pub / "assets" / src.name); sc["img"] = f"{v.id}/assets/{src.name}"
        if sc.get("kind") in ("3d", "gen"):  # a Blender (scene3d) or AI (genvideo) clip plays full-bleed
            from . import genvideo, scene3d
            clip = (genvideo if sc["kind"] == "gen" else scene3d).clip_for(v, len(scenes))
            if clip is None:
                raise FileNotFoundError(f"{v.id}: beat {len(scenes)} is a 3D shot with no clip yet (python -m channelkit render3d {v.id})")
            name = f"b{len(scenes):02d}.mp4"
            shutil.copy(clip, pub / "assets" / name); sc["clip"] = f"{v.id}/assets/{name}"; sc["source"] = str(clip)
            sc.pop("shot", None); sc.pop("gen", None)
            sc["kind"] = "3d"  # the renderer plays any full-bleed clip the same way
        if sc.get("continue") and scenes and scenes[-1].get("clip"):
            # no cut: the previous shot keeps playing under this beat's words (only the text changes)
            prev = scenes[-1]
            sc.update(kind="3d", clip=prev["clip"], clipAt=prev.get("clipAt", prev["at"]), mascot="none", caption=prev.get("caption", "top"))
            if sc.get("slam"):
                sc["slam"] = {"y": 150, "size": 86, **sc["slam"]}
        scenes.append(sc)
        if sc.get("continue"):
            if sc.get("slam"):
                cues.append((at + 0.1, "pop"))
            continue
        cues.append((at - 0.06, "whoosh"))
        if sc.get("slam"):
            cues.append((at + 0.1, "pop"))
        for c in sc.get("sfx", []):
            cues.append((at + float(c.get("offset", 0)), c["kind"]))
    scenes.append({"kind": "end", "at": round(talk_end + 0.1, 3), "mascot": "big", "pose": 1, "expr": "laugh"})
    fit_clips(scenes, pub.parent)
    cues.append((talk_end + 0.15, "ding"))
    mix(voice, duration, cues, pub / "mix.wav")
    pup = puppet_dir()
    poses = json.loads((pup / "poses.json").read_text())
    for name in poses:
        shutil.copy(pup / f"{name}.png", pub / f"{name}.png")
    brand = config.load()
    props = {"id": v.id, "brandName": brand["channel"]["name"], "palette": config.palette(), "fps": FPS,
             "duration": duration, "words": words, "amp": mouth(voice), "scenes": scenes, "poses": poses,
             "mix": f"{v.id}/mix.wav", "posePrefix": f"{v.id}/",
             # a small follow/subscribe badge part-way through, so the ask isn't only at the very end
             "ctaCue": {"at": round(talk_end * 0.6, 2), "seconds": 2.5}}
    path = pub / "props.json"
    path.write_text(json.dumps(props))
    return path


def clip_seconds(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def fit_clips(scenes: list[dict[str, Any]], public: Path) -> None:
    """A clip that has to cover more time than it lasts (because later beats continue it) is slowed down
    to fit, with motion interpolation so it stays smooth, instead of freezing or going black."""
    for i, sc in enumerate(scenes):
        if not sc.get("clip") or sc.get("clipAt") is not None:
            continue
        j = i + 1
        while j < len(scenes) and scenes[j].get("clip") == sc["clip"]:
            j += 1
        span = (scenes[j]["at"] if j < len(scenes) else sc["at"] + 60) - sc["at"]
        path = public / sc["clip"]
        have = clip_seconds(path)
        if have and span > have + 0.05:
            factor = (span + 0.1) / have
            # interpolation is slow, so a fitted clip is kept beside the source and reused
            src = Path(sc.get("source", path))
            cache = src.with_name(f"{src.stem}-fit-{factor:.3f}.mp4")
            if not cache.exists():
                tmp = cache.with_suffix(".tmp.mp4")
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-an", "-vf",
                                f"setpts={factor:.4f}*PTS,minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:vsbmc=1",
                                "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", str(tmp)], check=True)
                tmp.replace(cache)
            shutil.copy(cache, path)
        sc.pop("source", None)


# The end card asks for the action each platform uses, and never names another platform.
CTA = {"youtube": "SUBSCRIBE FOR MORE", "tiktok": "FOLLOW FOR MORE", "instagram": "FOLLOW FOR MORE"}


def platform_file(v: Video, platform: str) -> Path:
    """The Short for one platform: render/short-<platform>.mp4, or the shared short.mp4 if there is none."""
    own = v.dir / "render" / f"short-{platform}.mp4"
    return own if own.exists() else v.dir / "render" / "short.mp4"


def render(v: Video, out_name: str = "short.mp4", browser: str | None = None, platform: str | None = None) -> Path:
    props = build(v)
    if platform:
        data = json.loads(props.read_text()); data["cta"] = CTA[platform]
        props.write_text(json.dumps(data))
        out_name = f"short-{platform}.mp4"
    out = v.dir / "render" / out_name
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["npx", "remotion", "render", "src/index.ts", "MascotAR", str(out), f"--props={props}", "--codec=h264", "--crf=20"]
    if browser:
        cmd.append(f"--browser-executable={browser}")
    subprocess.run(cmd, cwd=RENDERER, check=True)
    return out
