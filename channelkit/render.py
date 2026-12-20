"""Render videos with FFmpeg from a script's beats.

Each beat in script.json: {"text": spoken words, "on_screen": note, "image": "assets/x.png" or "",
"clip": optional "assets/x.mp4" (stock footage or an AI clip; wins over image), "card": optional big text for
a text card}. Beats without an image get a branded text card.
Durations come from the narration length, shared out by word count, so captions stay in sync.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from . import config
from .video import Video

SIZES = {"long": (1920, 1080), "short": (1080, 1920)}
FPS = 30
FONT_CANDIDATES = ["/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf",
                   "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def _run(cmd: list[str]) -> None:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg failed ({' '.join(cmd[:6])} ...):\n{p.stderr[-2000:]}")


def probe_seconds(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


def _ass_colour(hex_rgb: str, alpha: int = 0) -> str:
    """#RRGGBB to ASS &HAABBGGRR."""
    h = hex_rgb.lstrip("#")
    return f"&H{alpha:02X}{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def _font(size: int) -> ImageFont.FreeTypeFont:
    brand_font = (config.load().get("style") or {}).get("font_file")
    for f in ([str(config.brand_dir() / brand_font)] if brand_font else []) + FONT_CANDIDATES:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def text_card(text: str, out: Path, kind: str = "long", accent_word: str | None = None) -> Path:
    """A branded card in the brand's palette: bg colour, big text, one word in the accent colour."""
    pal = config.palette()
    w, h = SIZES[kind]
    img = Image.new("RGB", (w, h), pal["bg"])
    d = ImageDraw.Draw(img)
    d.rectangle([0, h - 18, w, h], fill=pal["panel"])
    font = _font(int(h * (0.09 if kind == "long" else 0.055)))
    lines = _wrap(d, text, font, int(w * 0.82))
    lh = font.size * 1.25
    y = (h - lh * len(lines)) / 2
    for ln in lines:
        x = (w - d.textlength(ln, font=font)) / 2
        for word in ln.split(" "):
            colour = pal["accent"] if accent_word and word.strip(".,!?").lower() == accent_word.strip(".,!?").lower() else pal["text"]
            d.text((x, y), word, font=font, fill=colour)
            x += d.textlength(word + " ", font=font)
        y += lh
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out


def _words(text: str) -> list[str]:
    return re.findall(r"\S+", text)


def beat_durations(beats: list[dict[str, Any]], total: float | None) -> list[float]:
    counts = [max(1, len(_words(b.get("text", "")))) for b in beats]
    if total is None:
        wpm = config.load()["production"]["words_per_minute"]
        return [c / wpm * 60 for c in counts]
    s = sum(counts)
    return [total * c / s for c in counts]


def _ass_time(t: float) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def captions_ass(beats: list[dict[str, Any]], durations: list[float], kind: str, out: Path) -> Path:
    """Chunked captions (about 5 words each), timed evenly inside each beat."""
    pal = config.palette()
    w, h = SIZES[kind]
    size = 58 if kind == "long" else 74
    margin = 70 if kind == "long" else 420
    header = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Cap,Inter,%d,%s,%s,%s,%s,-1,0,0,0,100,100,0,0,3,10,0,2,80,80,%d,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    ) % (w, h, size, _ass_colour(pal["text"]), _ass_colour(pal["text"]), _ass_colour(pal["bg"]),
         _ass_colour(pal["bg"], 0x66), margin)
    lines, t = [], 0.0
    for beat, dur in zip(beats, durations):
        words = _words(beat.get("text", ""))
        chunks = [words[i:i + 5] for i in range(0, len(words), 5)] or [[]]
        step = dur / len(chunks)
        for i, ch in enumerate(chunks):
            if ch:
                txt = " ".join(ch).replace("{", "(").replace("}", ")")
                lines.append(f"Dialogue: 0,{_ass_time(t + i * step)},{_ass_time(t + (i + 1) * step)},Cap,,0,0,0,,{txt}")
        t += dur
    out.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    return out


def _fit_vertical(img: Path, out: Path) -> Path:
    """A landscape still in a 9:16 frame: the whole picture, a little enlarged, over a blurred copy of itself."""
    from PIL import ImageFilter
    w, h = SIZES["short"]
    src = Image.open(img).convert("RGB")
    bg = src.resize((int(src.width * h / src.height), h)).crop(((int(src.width * h / src.height) - w) // 2, 0,
                                                              (int(src.width * h / src.height) + w) // 2, h))
    bg = bg.filter(ImageFilter.GaussianBlur(40))
    fw = int(w * 1.25)  # slightly wider than the frame: the subject stays big, the edges are lost
    fg = src.resize((fw, int(src.height * fw / src.width)))
    bg.paste(fg, ((w - fw) // 2, int(h * 0.36 - fg.height / 2)))
    bg.save(out)
    return out


def _segment(img: Path, seconds: float, kind: str, out: Path, idx: int) -> None:
    w, h = SIZES[kind]
    if kind == "short":
        with Image.open(img) as im:
            landscape = im.width > im.height
        if landscape:
            img = _fit_vertical(img, out.with_suffix(".png"))
    frames = max(1, int(round(seconds * FPS)))
    zoom_in = idx % 2 == 0
    z = "min(zoom+0.0006,1.12)" if zoom_in else "if(eq(on,0),1.12,max(zoom-0.0006,1.0))"
    vf = (f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
          f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={FPS},format=yuv420p")
    _run(["ffmpeg", "-y", "-loop", "1", "-i", str(img), "-vf", vf, "-frames:v", str(frames),
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out)])


def _clip_segment(clip: Path, seconds: float, kind: str, out: Path) -> None:
    """A video beat (stock footage or an AI clip): looped or trimmed to the beat, cropped to fill the frame."""
    w, h = SIZES[kind]
    vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={FPS},format=yuv420p"
    _run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(clip), "-t", f"{seconds:.3f}", "-an", "-vf", vf,
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out)])


def render(v: Video, kind: str | None = None, out_name: str | None = None, beats: list[dict[str, Any]] | None = None,
           narration: Path | None = None) -> Path:
    """Render v (or a subset of beats, for a standalone Short) to videos/<id>/render/<name>.mp4."""
    kind = kind or v.kind
    script = v.read("script.json", {}) or {}
    beats = beats if beats is not None else script.get("beats", [])
    if not beats:
        raise ValueError(f"{v.id}: script.json has no beats")
    if narration is None:
        for name in ("narration.wav", "narration.mp3"):
            if (v.dir / name).exists():
                narration = v.dir / name
    total = probe_seconds(narration) if narration else None
    durs = beat_durations(beats, total)
    render_dir = v.dir / "render"
    render_dir.mkdir(parents=True, exist_ok=True)
    out = render_dir / (out_name or f"{kind}.mp4")
    with tempfile.TemporaryDirectory() as tmp:
        tmpd = Path(tmp)
        segs = []
        for i, (beat, dur) in enumerate(zip(beats, durs)):
            clip = v.dir / beat["clip"] if beat.get("clip") else None
            if clip and clip.exists():
                seg = tmpd / f"seg{i:03d}.mp4"
                _clip_segment(clip, dur, kind, seg)
                segs.append(seg)
                continue
            img = v.dir / beat["image"] if beat.get("image") else None
            if not img or not img.exists():
                img = text_card(beat.get("card") or beat.get("on_screen") or beat.get("text", "")[:80],
                                tmpd / f"card{i}.png", kind, beat.get("accent"))
            seg = tmpd / f"seg{i:03d}.mp4"
            _segment(img, dur, kind, seg, i)
            segs.append(seg)
        listfile = tmpd / "list.txt"
        listfile.write_text("".join(f"file '{s}'\n" for s in segs), encoding="utf-8")
        silent = tmpd / "silent.mp4"
        _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile), "-c", "copy", str(silent)])
        ass = captions_ass(beats, durs, kind, tmpd / "captions.ass")
        fonts = str(Path(FONT_CANDIDATES[0]).parent)
        vf = f"subtitles={ass}:fontsdir={fonts}"
        cmd = ["ffmpeg", "-y", "-i", str(silent)]
        if narration:
            cmd += ["-i", str(narration), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k", "-shortest"]
        cmd += ["-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-movflags", "+faststart", str(out)]
        _run(cmd)
    return out


def vertical_cut(src: Path, start: float, end: float, out: Path) -> Path:
    """Cut a 16:9 segment into a 9:16 Short: blurred fill behind, the original centred."""
    vf = ("split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,gblur=sigma=30[bg];"
          "[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p")
    _run(["ffmpeg", "-y", "-ss", f"{start:.2f}", "-to", f"{end:.2f}", "-i", str(src), "-filter_complex", vf,
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-movflags", "+faststart", str(out)])
    return out


def have_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
