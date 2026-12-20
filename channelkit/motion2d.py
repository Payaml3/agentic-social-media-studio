"""motion2d: 2D motion-graphics videos for any brand, with no mascot, no 3D and no Mac (production.mode: motion2d).

Each beat in script.json is one spoken line with exactly one visual, in "scene":

    {"kind": "card",   "text": "Payouts can time out", "accent": ["time", "out"]}   big kinetic text, accent words coloured
    {"kind": "flow",   "steps": ["Request", "Bank", "Timeout", "Retry"], "active": 2}  2 to 5 steps, one lit
    {"kind": "screen", "img": "assets/console.png", "caption": "The retry queue"}  a screenshot on a panel

The scenes are drawn with Pillow in the brand's palette and font (style.palette, style.font_file), then the shared
renderer (channelkit.render) adds the slow push-in, the narration, the burned-in captions and the encode. It runs
anywhere with Python and FFmpeg: GitHub's Ubuntu runner or a laptop.

check() is the QA rule: every beat has one valid scene, a flow has 2 to 5 steps with a real active index, a screen's
image exists, and a card is short enough to read in one glance.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from . import config, render
from .video import Video

KINDS = ("card", "flow", "screen")
CARD_MAX_WORDS = 8


def _palette() -> dict[str, str]:
    return config.palette()


def _clean(word: str) -> str:
    return word.strip(".,!?:;\"'").lower()


def draw_card(scene: dict[str, Any], out: Path, kind: str) -> Path:
    pal = _palette()
    w, h = render.SIZES[kind]
    img = Image.new("RGB", (w, h), pal["bg"])
    d = ImageDraw.Draw(img)
    accent = {_clean(a) for a in (scene.get("accent") or [])}
    font = render._font(int(h * (0.1 if kind == "long" else 0.065)))
    lines = render._wrap(d, scene.get("text", ""), font, int(w * 0.84))
    lh = font.size * 1.2
    y = (h - lh * len(lines)) / 2
    for ln in lines:
        x = (w - d.textlength(ln, font=font)) / 2
        for word in ln.split(" "):
            d.text((x, y), word, font=font, fill=pal["accent"] if _clean(word) in accent else pal["text"])
            x += d.textlength(word + " ", font=font)
        y += lh
    d.rectangle([int(w * 0.08), int(h * 0.9), int(w * 0.2), int(h * 0.9) + 10], fill=pal["highlight"])
    img.save(out)
    return out


def draw_flow(scene: dict[str, Any], out: Path, kind: str) -> Path:
    pal = _palette()
    w, h = render.SIZES[kind]
    steps, active = scene.get("steps", []), scene.get("active")
    img = Image.new("RGB", (w, h), pal["bg"])
    d = ImageDraw.Draw(img)
    font = render._font(int(h * (0.05 if kind == "long" else 0.032)))
    n = max(1, len(steps))
    vertical = kind == "short"
    gap = 0.04
    if vertical:   # boxes stacked top to bottom, arrows between
        bw, bh = int(w * 0.7), int(h * (0.62 / n - gap))
        boxes = [((w - bw) // 2, int(h * 0.19 + i * h * 0.62 / n)) for i in range(n)]
    else:          # boxes left to right
        bw, bh = int(w * (0.86 / n - gap)), int(h * 0.3)
        boxes = [(int(w * 0.07 + i * w * 0.86 / n), (h - bh) // 2) for i in range(n)]
    for i, (step, (x, y)) in enumerate(zip(steps, boxes)):
        lit = i == active
        d.rounded_rectangle([x, y, x + bw, y + bh], radius=24, fill=pal["accent"] if lit else pal["panel"],
                            outline=pal["highlight"] if lit else None, width=6)
        lines = render._wrap(d, str(step), font, int(bw * 0.86))
        ty = y + (bh - font.size * 1.2 * len(lines)) / 2
        for ln in lines:
            d.text((x + (bw - d.textlength(ln, font=font)) / 2, ty), ln, font=font, fill=pal["bg"] if lit else pal["text"])
            ty += font.size * 1.2
        if i < n - 1:   # arrow to the next box
            if vertical:
                ax, ay = w // 2, y + bh + int(h * gap * 0.15)
                d.polygon([(ax - 18, ay), (ax + 18, ay), (ax, ay + int(h * gap * 0.6))], fill=pal["highlight"])
            else:
                ax, ay = x + bw + int(w * gap * 0.15), y + bh // 2
                d.polygon([(ax, ay - 18), (ax, ay + 18), (ax + int(w * gap * 0.6), ay)], fill=pal["highlight"])
    img.save(out)
    return out


def draw_screen(scene: dict[str, Any], out: Path, kind: str, base: Path) -> Path:
    pal = _palette()
    w, h = render.SIZES[kind]
    img = Image.new("RGB", (w, h), pal["bg"])
    d = ImageDraw.Draw(img)
    shot = Image.open(base / scene["img"]).convert("RGB")
    maxw, maxh = int(w * 0.86), int(h * (0.62 if kind == "short" else 0.7))
    k = min(maxw / shot.width, maxh / shot.height)
    shot = shot.resize((max(1, int(shot.width * k)), max(1, int(shot.height * k))))
    x, y = (w - shot.width) // 2, int(h * 0.42 - shot.height / 2) if kind == "short" else (h - shot.height) // 2
    pad = 16
    d.rounded_rectangle([x - pad, y - pad, x + shot.width + pad, y + shot.height + pad], radius=20, fill=pal["panel"])
    img.paste(shot, (x, y))
    if scene.get("caption"):
        font = render._font(int(h * (0.05 if kind == "long" else 0.035)))
        cy = y + shot.height + pad + int(h * 0.03)
        for ln in render._wrap(d, scene["caption"], font, int(w * 0.84)):
            d.text(((w - d.textlength(ln, font=font)) / 2, cy), ln, font=font, fill=pal["highlight"])
            cy += font.size * 1.2
    img.save(out)
    return out


def scene_problems(scene: dict[str, Any] | None, base: Path) -> list[str]:
    if not isinstance(scene, dict) or scene.get("kind") not in KINDS:
        return [f"scene kind must be one of {', '.join(KINDS)}"]
    k = scene["kind"]
    if k == "card":
        words = len(str(scene.get("text", "")).split())
        if not words:
            return ["card has no text"]
        if words > CARD_MAX_WORDS:
            return [f"card has {words} words (max {CARD_MAX_WORDS})"]
    if k == "flow":
        steps = scene.get("steps") or []
        if not 2 <= len(steps) <= 5:
            return [f"flow has {len(steps)} steps (need 2 to 5)"]
        a = scene.get("active")
        if a is not None and not (isinstance(a, int) and 0 <= a < len(steps)):
            return [f"flow active={a!r} is not a step index"]
    if k == "screen" and not (scene.get("img") and (base / scene["img"]).exists()):
        return [f"screen image {scene.get('img')!r} is missing"]
    return []


def check(v: Video) -> dict[str, Any]:
    """QA for motion2d videos: every beat has one valid scene."""
    beats = (v.read("script.json", {}) or {}).get("beats", [])
    problems = [] if beats else ["script has no beats"]
    for i, b in enumerate(beats):
        problems += [f"beat {i}: {p}" for p in scene_problems(b.get("scene"), v.dir)]
    return {"name": "2D scenes (motion2d)", "ok": not problems,
            "detail": "; ".join(problems) or f"{len(beats)} scenes: " + ", ".join(b["scene"]["kind"] for b in beats)}


def draw(v: Video, kind: str | None = None) -> list[Path]:
    """Draw every beat's scene to videos/<id>/assets/motion2d/bNN.png."""
    kind = kind or v.kind
    res = check(v)
    if not res["ok"]:
        raise ValueError(f"{v.id}: {res['detail']}")
    out_dir = v.dir / "assets" / "motion2d"
    out_dir.mkdir(parents=True, exist_ok=True)
    outs = []
    for i, b in enumerate((v.read("script.json", {}) or {})["beats"]):
        sc, out = b["scene"], out_dir / f"b{i:02d}.png"
        if sc["kind"] == "card":
            draw_card(sc, out, kind)
        elif sc["kind"] == "flow":
            draw_flow(sc, out, kind)
        else:
            draw_screen(sc, out, kind, v.dir)
        outs.append(out)
    return outs


def make(v: Video, kind: str | None = None, out_name: str | None = None) -> Path:
    """Draw the scenes, then hand them to the shared renderer (motion, narration, captions, encode)."""
    kind = kind or v.kind
    pngs = draw(v, kind)
    beats = [{**b, "image": str(p.relative_to(v.dir)), "clip": ""}
             for b, p in zip((v.read("script.json", {}) or {})["beats"], pngs)]
    return render.render(v, kind=kind, out_name=out_name, beats=beats)
