"""Production modes: how a brand turns a checked script into a video, and on which machines it may render.

A brand picks one in its config, `production.mode`. When the key is missing the mode comes from the older
`style.format` ("ar" or "cards"), so a brand set up before modes existed behaves exactly as it did.

    film3d        3D film in Blender, narrated by the brand's 3D mascot if it has one
    ar            the brand's 2D mascot over realistic shots, with tracked labels and captions (renderers/mascot-ar)
    cards         stills with motion and text cards (channelkit render); also the fallback for long videos
    motion2d      2D motion graphics: kinetic text, flows, screenshots (channelkit/motion2d.py)
    footage_edit  edit the owner's own raw footage: cuts, captions, music (channelkit/footage.py)

Machines: the Mac render box serves only the brands listed in brands/MAC, one slug a line (founder 2026-12-16:
the first brand only, at full capacity). Every other brand renders on GitHub's Ubuntu runner, a laptop or a
rented GPU, so it never takes time from the Mac. Adding a slug there is a founder decision.
"""
from __future__ import annotations

from typing import Any

from . import config

MODES: dict[str, dict[str, Any]] = {
    "film3d": {"ready": True, "needs": ["blender", "ffmpeg"], "machines": ["runpod", "mac", "local"],
               "what": "3D film in Blender, narrated by the brand's 3D mascot if it has one"},
    "ar": {"ready": True, "needs": ["node", "ffmpeg"], "machines": ["ubuntu", "local"],
           "what": "the brand's 2D mascot over realistic shots, rendered by renderers/mascot-ar (Remotion)"},
    "cards": {"ready": True, "needs": ["ffmpeg"], "machines": ["ubuntu", "local"],
              "what": "stills with motion and text cards (channelkit render)"},
    "motion2d": {"ready": True, "needs": ["ffmpeg"], "machines": ["ubuntu", "local"],
                 "what": "2D motion graphics: kinetic text cards, flows, screenshots (channelkit/motion2d.py)"},
    "footage_edit": {"ready": True, "needs": ["ffmpeg"], "machines": ["ubuntu", "local"],
                     "what": "edit the owner's own raw footage: jump cuts, captions, music (channelkit/footage.py)"},
}


def mac_brands() -> set[str]:
    """Brands allowed on the Mac render box (brands/MAC); none when the file is missing."""
    f = config.BRANDS / "MAC"
    return {ln.strip() for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip()} if f.exists() else set()


def current(cfg: dict[str, Any] | None = None) -> str:
    """The brand's production mode: production.mode, else the legacy style.format, else cards."""
    cfg = cfg if cfg is not None else config.load()
    mode = (cfg.get("production") or {}).get("mode") or (cfg.get("style") or {}).get("format") or "cards"
    if mode not in MODES:
        raise ValueError(f"unknown production mode {mode!r}; one of {', '.join(MODES)}")
    return mode


def machines(slug: str, mode: str) -> list[str]:
    """Where this brand may render in this mode. The Mac only ever appears for brands in brands/MAC."""
    return [m for m in MODES[mode]["machines"] if m != "mac" or slug in mac_brands()]


def check(slug: str, cfg: dict[str, Any]) -> list[str]:
    """Problems with a brand's mode settings (empty = fine)."""
    try:
        mode = current(cfg)
    except ValueError as e:
        return [str(e)]
    out = []
    if not MODES[mode]["ready"]:
        out.append(f"production mode {mode!r} is planned but not built yet; pick one of "
                   + ", ".join(m for m, d in MODES.items() if d["ready"]))
    asked = ((cfg.get("production") or {}).get("render") or {}).get("machine")
    if asked and asked not in machines(slug, mode):
        why = " (the Mac serves only the brands in brands/MAC)" if asked == "mac" else ""
        out.append(f"render.machine {asked!r} is not allowed for {slug} in mode {mode}{why}; "
                   f"allowed: {', '.join(machines(slug, mode))}")
    return out
