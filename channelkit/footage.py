"""footage_edit: edit a brand's own raw footage into Shorts and long videos (production.mode: footage_edit).

The owner drops clips into videos/<brand>/<id>/footage/. The edit is a plan in edit.json, written by the editor
agent or made automatically with plan() (jump cuts: the pauses taken out):

    {"cuts": [{"src": "footage/a.mp4", "start": 1.2, "end": 4.8, "text": "optional caption for this cut"}, ...],
     "music": true}

make() renders the plan: each cut trimmed and framed for the format (a landscape clip in a Short sits over a
blurred copy of itself), the cuts joined, captions burned in, a licence-free music bed ducked under the voice, and
the loudness set to -14 LUFS. It needs only FFmpeg, so it runs on GitHub's Ubuntu runner or a laptop, never the Mac.

check() is the QA rule: the footage exists, every cut lies inside its clip, and the edit's length fits the brand's
production limits.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any

from . import config, render
from .video import Video

NAME = "footage edit"
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}


def _probe(path: Path) -> dict[str, Any]:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def duration(path: Path) -> float:
    return float(_probe(path)["format"]["duration"])


def has_audio(path: Path) -> bool:
    return any(s.get("codec_type") == "audio" for s in _probe(path).get("streams", []))


def silences(path: Path, noise_db: float = -35, min_gap: float = 0.45) -> list[tuple[float, float]]:
    """Pauses longer than min_gap seconds, from FFmpeg's silencedetect."""
    if not has_audio(path):
        return []
    err = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", f"silencedetect=n={noise_db}dB:d={min_gap}",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    total = duration(path)
    return [(max(0.0, s), ends[i] if i < len(ends) else total) for i, s in enumerate(starts)]


def clips(v: Video) -> list[Path]:
    d = v.dir / "footage"
    return sorted(p for p in d.iterdir() if p.suffix.lower() in VIDEO_EXT) if d.exists() else []


def plan(v: Video, pad: float = 0.12, min_cut: float = 0.6) -> dict[str, Any]:
    """Jump cuts: every clip in footage/, in name order, with its pauses taken out. Writes edit.json."""
    cuts = []
    for c in clips(v):
        total, t = duration(c), 0.0
        for s, e in silences(c) + [(total, total)]:
            a, b = max(0.0, t - pad if t else 0.0), min(total, s + pad)
            if b - a >= min_cut:
                cuts.append({"src": str(c.relative_to(v.dir)), "start": round(a, 3), "end": round(b, 3)})
            t = e
    edit = {"cuts": cuts, "music": True}
    v.write("edit.json", edit)
    return edit


def _limits(kind: str) -> tuple[float, float]:
    prod = config.load().get("production") or {}
    if kind == "short":
        lo, hi = prod.get("short_seconds") or [15, 60]
        return float(lo), float(hi)
    lo, hi = prod.get("long_minutes") or [4, 20]
    return lo * 60.0, hi * 60.0


def check(v: Video) -> dict[str, Any]:
    edit = v.read("edit.json")
    if not edit or not edit.get("cuts"):
        return {"name": NAME, "ok": False, "detail": "no edit.json with cuts (python -m channelkit footage-plan <id>)"}
    problems, total = [], 0.0
    for i, c in enumerate(edit["cuts"]):
        src = v.dir / c.get("src", "")
        if not src.is_file():
            problems.append(f"cut {i}: {c.get('src')!r} is missing")
            continue
        a, b = float(c.get("start", 0)), float(c.get("end", 0))
        if not 0 <= a < b <= duration(src) + 0.05:
            problems.append(f"cut {i}: {a}-{b} s is outside {c['src']} ({duration(src):.1f} s)")
        total += max(0.0, b - a)
    lo, hi = _limits(v.kind)
    if not problems and not lo <= total <= hi:
        problems.append(f"the edit runs {total:.1f} s (need {lo:.0f}-{hi:.0f} s for a {v.kind})")
    return {"name": NAME, "ok": not problems,
            "detail": "; ".join(problems) or f"{len(edit['cuts'])} cuts, {total:.1f} s"}


def _cut(src: Path, a: float, b: float, kind: str, out: Path) -> None:
    w, h = render.SIZES[kind]
    vf = (f"split[x][y];[x]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},gblur=sigma=30[bg];"
          f"[y]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,"
          f"fps={render.FPS},format=yuv420p[v]")
    cmd = ["ffmpeg", "-y", "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", str(src)]
    if has_audio(src):
        amap = ["-map", "0:a:0"]
    else:
        cmd += ["-f", "lavfi", "-t", f"{b - a:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        amap = ["-map", "1:a"]
    render._run(cmd + ["-filter_complex", f"[0:v]{vf}", "-map", "[v]", *amap, "-ar", "48000", "-ac", "2",
                       "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
                       "-shortest", str(out)])


def _music(seconds: float, out: Path) -> Path:
    import numpy as np

    from . import mascot_ar
    bed = mascot_ar.music_bed(seconds)
    bed = (bed / max(1e-9, float(np.abs(bed).max())) * 0.8 * 32767).astype("<i2")
    with wave.open(str(out), "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(mascot_ar.SR); w.writeframes(bed.tobytes())
    return out


def make(v: Video, kind: str | None = None, out_name: str | None = None) -> Path:
    """Render edit.json to videos/<id>/render/<kind>.mp4."""
    kind = kind or v.kind
    res = check(v)
    if not res["ok"]:
        raise ValueError(f"{v.id}: {res['detail']}")
    edit = v.read("edit.json")
    out_dir = v.dir / "render"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / (out_name or f"{kind}.mp4")
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        segs, beats, durs = [], [], []
        for i, c in enumerate(edit["cuts"]):
            seg = t / f"cut{i:03d}.mp4"
            _cut(v.dir / c["src"], float(c["start"]), float(c["end"]), kind, seg)
            segs.append(seg); beats.append({"text": c.get("text", "")}); durs.append(duration(seg))
        (t / "list.txt").write_text("".join(f"file '{s}'\n" for s in segs), encoding="utf-8")
        joined = t / "joined.mp4"
        render._run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(t / "list.txt"), "-c", "copy", str(joined)])
        ass = render.captions_ass(beats, durs, kind, t / "captions.ass")
        vf = f"subtitles={ass}:fontsdir={Path(render.FONT_CANDIDATES[0]).parent}"
        loud = "loudnorm=I=-14:TP=-1.5:LRA=11"
        cmd = ["ffmpeg", "-y", "-i", str(joined)]
        if edit.get("music", True):
            cmd += ["-i", str(_music(sum(durs) + 0.5, t / "music.wav")), "-filter_complex",
                    "[1:a]volume=0.25,aformat=channel_layouts=stereo[m];[m][0:a]sidechaincompress=threshold=0.03:ratio=8[d];"
                    f"[0:a][d]amix=inputs=2:duration=first:normalize=0,{loud}[a];[0:v]{vf}[v]",
                    "-map", "[v]", "-map", "[a]"]
        else:
            cmd += ["-vf", vf, "-af", loud]
        render._run(cmd + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
                           "-ar", "48000", "-movflags", "+faststart", str(out)])
    return out
