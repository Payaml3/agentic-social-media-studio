"""Stories on Instagram and the Facebook Page (founder 2026-12-18): when a Short's slot comes and its Reel is up, the
first STORY_S seconds of the Instagram cut go out as a Story on each, to remind followers that a new video is up.

Stories reach mostly people who already follow us, so they cost nothing to add but are not a growth channel.
TikTok gets none: its Content Posting API cannot post Stories.

The clip carries "NEW VIDEO / full video on our page", and "Made with AI" when the Short needs the AI label: neither
Story API has an AI-label field, so the disclosure (founder 2026-12-11, every platform) is burned into the picture.
The APIs cannot add stickers (links, polls), so the clip is all there is.

Only fresh Shorts get a Story (slot in the last publish.IG_FRESH_H hours): a Story about an old video says "new"
when it is not. stories.json records each platform once; publishing.stories: false turns it off.

  Instagram: POST /{ig-user}/media media_type=STORIES upload_type=resumable, upload, wait, media_publish
  Facebook:  POST /{page}/video_stories upload_phase=start, upload, POST upload_phase=finish video_id=...
"""
from __future__ import annotations

import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from . import config, policy

STORY_S = 15          # the hook; Stories take 3 to 60 seconds of video
W, H = 1080, 1920


def enabled() -> bool:
    return bool((config.load().get("publishing", {}) or {}).get("stories", False))


def _font(px: int):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=px)
    except TypeError:   # Pillow before 10.1 has only the small bitmap font
        return ImageFont.load_default()


def label_layer(size: tuple[int, int], ai: bool):
    """A transparent layer: NEW VIDEO near the top (below the Story's own header), Made with AI near the bottom
    (above the reply bar), both clear of the safe-zone edges."""
    from PIL import Image, ImageDraw

    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def line(text: str, y: int, px: int) -> int:
        f = _font(px)
        box = d.textbbox((0, 0), text, font=f, stroke_width=max(2, px // 14))
        tw, th = box[2] - box[0], box[3] - box[1]
        pad = px // 3
        x = (w - tw) // 2
        d.rounded_rectangle((x - pad, y - pad, x + tw + pad, y + th + pad), radius=pad, fill=(0, 0, 0, 170))
        d.text((x - box[0], y - box[1]), text, font=f, fill=(255, 255, 255, 255))
        return y + th + 2 * pad

    y = line("NEW VIDEO", int(h * 0.15), int(w * 0.09))
    line("full video on our page", y + int(h * 0.01), int(w * 0.045))
    if ai:
        line("Made with AI", int(h * 0.855), int(w * 0.04))
    return img


def _size(video: Path) -> tuple[int, int]:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                              "-of", "csv=p=0", str(video)], check=True, capture_output=True, text=True).stdout
        w, h = out.strip().split(",")[:2]
        return int(w), int(h)
    except (OSError, subprocess.CalledProcessError, ValueError):
        return W, H   # the social cuts are 1080x1920; a runner with ffmpeg but no ffprobe still works


def make_clip(src: Path, out: Path, ai: bool) -> Path:
    """The first STORY_S seconds of `src` with the label layer on top, as an H.264/AAC MP4."""
    size = _size(src)
    with tempfile.TemporaryDirectory() as tmp:
        layer = Path(tmp) / "label.png"
        label_layer(size, ai).save(layer)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-i", str(layer), "-t", str(STORY_S),
                        "-filter_complex", f"[1:v]scale={size[0]}:{size[1]}[l];[0:v][l]overlay=0:0[o]",
                        "-map", "[o]", "-map", "0:a?", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)],
                       check=True)
    return out


def _reel_up(v, platform: str) -> bool:
    """The platform's Reel of this Short exists (posted by us or found on the account), so the Story points at it."""
    rec = v.read(f"{platform}.json", None) or {}
    return bool(rec.get("media_id") if platform == "instagram" else rec.get("video_id"))


def story_publish(v, live: bool = False, now: datetime | None = None,
                  make: Callable[[Path, Path, bool], Path] = make_clip) -> dict[str, Any]:
    """Post the Short's Story to each platform whose Reel is up and that has no Story yet."""
    from . import facebook, instagram
    from .publish import _publish_at, facebook_media

    now = now or datetime.now(timezone.utc)
    ok, why = policy.publish_decision(v)
    if not ok:
        return {"posted": [], "reason": why}
    at = _publish_at(v)
    if at is None or at > now:
        return {"posted": [], "waiting": True, "reason": "waiting for the slot"}
    done = v.read("stories.json", None) or {}
    todo = [p for p in ("instagram", "facebook") if p not in done and _reel_up(v, p)]
    if not todo:
        return {"posted": [], "reason": "nothing to do (Stories posted, or no Reel up yet)"}
    media = facebook_media(v)
    if media is None:
        return {"posted": [], "reason": "missing the Instagram cut (render/short-instagram.mp4)"}
    ai = policy.disclosure_needed(v)
    if not live:
        return {"posted": [], "dry_run": True, "would_post": todo, "seconds": STORY_S, "ai_label_burned_in": ai}
    clip = make(media, v.dir / "render" / "story.mp4", ai)
    posted, errors = [], {}
    for p in todo:
        try:
            if p == "instagram":
                if not instagram.connected():
                    raise facebook.FacebookError("Instagram is not connected")
                res = instagram.post_story(clip)
            else:
                if not facebook.connected():
                    raise facebook.FacebookError("Facebook is not connected")
                res = facebook.post_story(clip)
        except facebook.FacebookError as exc:
            errors[p] = str(exc)[:300]
            continue
        done[p] = {**res, "seconds": STORY_S, "ai_label": "burned in" if ai else "", "posted_at": now.isoformat()}
        posted.append(p)
    if posted:
        v.write("stories.json", done)
    out: dict[str, Any] = {"posted": posted}
    if errors:
        out["errors"] = errors
    return out


def queue(now: datetime) -> list:
    """Shorts whose slot came in the last IG_FRESH_H hours, oldest slot first."""
    from .publish import IG_FRESH_H, _publish_at
    from .video import all_videos

    edge = now - timedelta(hours=IG_FRESH_H)
    out = [v for v in all_videos() if v.kind == "short" and v.read("publish.json", None)
           and (at := _publish_at(v)) is not None and edge < at <= now]
    return sorted(out, key=lambda v: _publish_at(v) or now)


def run(live: bool = False, now: datetime | None = None, restore=None) -> list[dict[str, Any]]:
    from .publish import facebook_media, film_from_history

    now = now or datetime.now(timezone.utc)
    if not enabled():
        return [{"video": "", "posted": [], "reason": "publishing.stories is off"}]
    restore = restore or film_from_history
    results = []
    for v in queue(now):
        if facebook_media(v) is None and restore(v) is None:
            results.append({"video": v.id, "posted": [], "reason": "no copy of the film in git"})
            continue
        results.append({"video": v.id, **story_publish(v, live=live, now=now)})
    return results
