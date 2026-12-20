"""Topic covers for Shorts: every Short says what it is about on its cover (founder 2026-12-15).

The channel grid showed the mascot and bubbles, or half a caption, instead of the question. So each Short gets:
  cover.png        1080x1920: a frame of the film, darkened, with the topic in big type ("WHY DO FARTS SMELL?")
  the same title   burned onto the film's first COVER_SECONDS, so the first frame (TikTok's default cover,
                   Instagram's thumb_offset 0, YouTube's grid when it picks an early frame) shows the topic too.
  a cover frame    with --cover-frame: cover.png on the first COVER_FRAMES frames of the TikTok and Instagram
                   cuts only. Since the film opens on the moment with no title (founder 2026-12-16), those apps
                   took the bare first frame as the cover (the mascot mid-word, a one-word caption). Two frames are
                   too short to see while watching, but both apps open their cover picker on frame 0.

  python -m channelkit cover <id>            # make cover.png and burn the title into render/short*.mp4
  python -m channelkit cover <id> --png-only # only cover.png (e.g. for a Short already uploaded)
  python -m channelkit cover <id> --png-only --cover-frame   # cover.png, and it as frame 0 of the social cuts

The title comes from package.json `cover_title` when the packager wrote one, else from the video title cut
to its question ("Why do farts smell when most of the gas doesn't?" -> "WHY DO FARTS SMELL?").
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path

from . import config

W, H = 1080, 1920
COVER_SECONDS = 1.2
COVER_FRAMES = 2        # cover.png as the first frames of the TikTok and Instagram cuts
SOCIAL_CUTS = ("short-tiktok", "short-instagram")
MAX_CHARS = 30          # past this the title is cut at a clause word
CUTS = (" when ", " if ", " even though ", " but ", " while ", " although ", ", ")
FONT_NAME = "InterDisplay-Black.otf"
FALLBACK_FONTS = ("/System/Library/Fonts/Supplemental/Arial Black.ttf",
                  "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")


def title_for(title: str, override: str = "") -> str:
    """The cover's words, upper case, ending in '?' for a question."""
    t = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]", "", override or title).strip()  # no emoji on the cover font
    if not override and len(t) > MAX_CHARS:
        low = t.lower()
        cut = min((low.find(c) for c in CUTS if len(t[:max(low.find(c), 0)].split()) >= 4), default=-1)
        if cut > 0:
            t = t[:cut].rstrip(" ,")
    question = t.endswith("?") or re.match(r"(?i)^(why|what|how|who|when|where|which|can|do|does|is|are)\b", t)
    t = t.rstrip("?.! ")
    return (t + ("?" if question else "")).upper()


def lines_of(text: str, width: int = 11) -> list[str]:
    return textwrap.wrap(text, width=width, break_long_words=False) or [text]


def font_path(brand: str | None = None) -> str:
    here = config.ROOT / "brands" / (brand or config.brand()) / "fonts" / FONT_NAME
    for p in (str(here), *FALLBACK_FONTS):
        if Path(p).exists():
            return p
    raise FileNotFoundError("no bold font for the cover title")


def _palette() -> dict[str, str]:
    return {"bg": "#0B1B2B", "accent": "#FF7A1A", "text": "#F4F1EA", **config.palette()}


def title_layer(text: str, font: str, size: tuple[int, int] = (W, H), palette: dict[str, str] | None = None):
    """A transparent layer with the title: big cream type, the last line in the accent colour, a dark band."""
    from PIL import Image, ImageDraw, ImageFont

    pal = palette or _palette()
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    wide = w > h   # a long video's 16:9 thumbnail: longer lines, the title in the middle
    rows = lines_of(text, 16 if wide else 11)
    px = int(w * 0.15) if not wide else min(int(w * 0.11), int(h * 0.62 / len(rows)))
    f = ImageFont.truetype(font, px)
    while max(d.textlength(r, font=f) for r in rows) > w * 0.9 and px > 40:
        px -= 4
        f = ImageFont.truetype(font, px)
    gap = int(px * 0.12)
    block = len(rows) * px + (len(rows) - 1) * gap
    top = int(h * (0.5 if wide else 0.30)) - block // 2
    band = Image.new("RGBA", (w, block + 2 * int(px * 0.45)), _rgb(pal["bg"]) + (150,))   # see-through: the moving film shows under the title
    img.alpha_composite(band, (0, top - int(px * 0.45)))
    for i, r in enumerate(rows):
        y = top + i * (px + gap)
        x = (w - d.textlength(r, font=f)) / 2
        colour = pal["accent"] if i == len(rows) - 1 and len(rows) > 1 else pal["text"]
        d.text((x, y), r, font=f, fill=colour, stroke_width=max(3, px // 18), stroke_fill=pal["bg"])
    return img


def _rgb(hexcode: str) -> tuple[int, int, int]:
    h = hexcode.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def frame_at(video: Path, out: Path, t: float = 2.5) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(video), "-frames:v", "1", str(out)],
                   check=True)
    return out


def make_png(text: str, background: Path | None, out: Path, font: str, size: tuple[int, int] = (W, H)) -> Path:
    from PIL import Image, ImageEnhance

    if background and background.exists():
        bg = Image.open(background).convert("RGB").resize(size)
        bg = ImageEnhance.Brightness(bg).enhance(0.55)
    else:
        bg = Image.new("RGB", size, _rgb(_palette()["bg"]))
    canvas = bg.convert("RGBA")
    canvas.alpha_composite(title_layer(text, font, size))
    canvas.convert("RGB").save(out)
    return out


def size_of(video: Path) -> tuple[int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", str(video)], check=True, capture_output=True, text=True).stdout
    w, h = out.strip().split(",")[:2]
    return int(w), int(h)


def burn(video: Path, text: str, font: str, seconds: float = COVER_SECONDS) -> None:
    """Overlay the title on the first `seconds` of `video`, in place; the sound is copied untouched."""
    with tempfile.TemporaryDirectory() as tmp:
        layer = Path(tmp) / "layer.png"
        title_layer(text, font, size_of(video)).save(layer)
        out = Path(tmp) / video.name
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(layer), "-filter_complex",
                        f"[0:v][1:v]overlay=0:0:enable='lt(t,{seconds})'[o]",
                        "-map", "[o]", "-map", "0:a?", "-c:v", "libx264", "-crf", "16", "-preset", "medium",
                        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(out)], check=True)
        shutil.move(str(out), video)


def cover_frame(video: Path, png: Path, frames: int = COVER_FRAMES) -> None:
    """Put `png` over the first `frames` frames of `video`, in place; length and sound are untouched."""
    w, h = size_of(video)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / video.name
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(png), "-filter_complex",
                        f"[1:v]scale={w}:{h},format=yuv420p[c];[0:v][c]overlay=0:0:enable='lt(n,{frames})'[o]",
                        "-map", "[o]", "-map", "0:a?", "-c:v", "libx264", "-crf", "16", "-preset", "medium",
                        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(out)], check=True)
        shutil.move(str(out), video)


def social_cuts(v) -> list[Path]:
    """The TikTok and Instagram cuts: the apps whose default cover is the film's first frame."""
    return [f for f in renders(v) if f.stem in SOCIAL_CUTS]


def renders(v) -> list[Path]:
    return sorted((v.dir / "render").glob("short*.mp4"))


LONG_SIZE = (1280, 720)   # YouTube's thumbnail size for a 16:9 video


def long_thumbnail(v, t: float = 20.0) -> dict:
    """The weekly long video's 16:9 thumbnail: a frame from its first chapter, darkened, with the question.
    Nothing is burned into the long film itself: YouTube shows the thumbnail, not frame 0."""
    pkg = v.read("package.json", {}) or {}
    text = title_for(v.title, pkg.get("cover_title", ""))
    film = v.dir / "render" / "long.mp4"
    with tempfile.TemporaryDirectory() as tmp:
        bg = frame_at(film, Path(tmp) / "bg.png", t) if film.exists() else None
        make_png(text, bg, v.dir / "cover.png", font_path(), LONG_SIZE)
    return {"title": text, "cover": str(v.dir / "cover.png"), "burned": [], "cover_frame": []}


def run(v, png_only: bool = False, with_cover_frame: bool = False) -> dict:
    if getattr(v, "kind", "short") == "long":
        return long_thumbnail(v)
    pkg = v.read("package.json", {}) or {}
    text = title_for(v.title, pkg.get("cover_title", ""))
    font = font_path()
    films = renders(v)
    # The background frame: the film, or for a Short already sent on, its TikTok cut in the repo.
    source = films[0] if films else config.ROOT / "publish" / "tiktok" / v.dir.parent.name / f"{v.id}.mp4"
    with tempfile.TemporaryDirectory() as tmp:
        bg = frame_at(source, Path(tmp) / "bg.png") if source.exists() else None
        cover = v.dir / "cover.png"
        if bg is not None or not cover.exists():   # with no film here, keep a cover made earlier from one
            make_png(text, bg, cover, font)
        burned = []
        if not png_only and not (v.dir / "render" / ".cover-burned").exists():
            for f in films:
                burn(f, text, font)
                burned.append(f.name)
            if films:
                (v.dir / "render" / ".cover-burned").write_text(text + "\n")
        framed = []
        mark = v.dir / "render" / ".cover-frame"
        if with_cover_frame and cover.exists() and not mark.exists():
            for f in social_cuts(v):
                cover_frame(f, cover)
                framed.append(f.name)
            if framed:
                mark.write_text(text + "\n")
    return {"title": text, "cover": str(cover), "burned": burned, "cover_frame": framed}
