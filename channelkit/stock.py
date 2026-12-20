"""Free real photos and footage from Pixabay and Pexels, used before any paid AI still or clip.

Both licences allow free commercial use on YouTube without attribution (we credit them in the description
anyway). Keys: PEXELS_API_KEY and PIXABAY_API_KEY (free accounts), from the environment only.
Every download is recorded in the video's assets.json with source, licence page and credit,
and realistic=False, because it is real footage, not synthetic media.

Rules the visuals agent follows (brand.md): stock footage is B-roll for real objects and places only.
Never use it to show a real event the clip isn't of, or a person as if they said something.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import requests

from . import config
from .video import Video

LICENCES = {"pexels": "https://www.pexels.com/license/", "pixabay": "https://pixabay.com/service/license-summary/"}


def _pick(files: list[dict[str, Any]], want_w: int) -> dict[str, Any] | None:
    mp4 = [f for f in files if (f.get("file_type") or "video/mp4") == "video/mp4" and f.get("width")]
    if not mp4:
        return None
    return min(mp4, key=lambda f: abs(int(f["width"]) - want_w))


def search_pexels(query: str, orientation: str = "landscape", n: int = 5) -> list[dict[str, Any]]:
    key = config.secret("PEXELS_API_KEY")
    if not key:
        return []
    r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": key}, timeout=30,
                     params={"query": query, "orientation": orientation, "per_page": n, "size": "medium"})
    r.raise_for_status()
    out = []
    for v in r.json().get("videos", []):
        f = _pick(v.get("video_files", []), 1920 if orientation == "landscape" else 1080)
        if f:
            out.append({"source": "pexels", "id": v["id"], "url": f["link"], "page": v.get("url", ""),
                        "seconds": v.get("duration"), "credit": (v.get("user") or {}).get("name", "")})
    return out


def search_pixabay(query: str, n: int = 5) -> list[dict[str, Any]]:
    key = config.secret("PIXABAY_API_KEY")
    if not key:
        return []
    r = requests.get("https://pixabay.com/api/videos/", timeout=30,
                     params={"key": key, "q": query, "per_page": max(3, n), "safesearch": "true"})
    r.raise_for_status()
    out = []
    for v in r.json().get("hits", []):
        f = (v.get("videos") or {}).get("large") or (v.get("videos") or {}).get("medium")
        if f and f.get("url"):
            out.append({"source": "pixabay", "id": v["id"], "url": f["url"], "page": v.get("pageURL", ""),
                        "seconds": v.get("duration"), "credit": v.get("user", "")})
    return out


def fetch(v: Video, query: str, name: str, orientation: str = "landscape") -> dict[str, Any] | None:
    """Download the first match into videos/<brand>/<id>/assets/<name>.mp4 and record it. Free: 0 credits."""
    hits = search_pexels(query, orientation) or search_pixabay(query)
    if not hits:
        return None
    hit = hits[0]
    dest = v.dir / "assets" / f"{name}.mp4"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(hit["url"], stream=True, timeout=120) as r:
        r.raise_for_status()
        with dest.open("wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    assets = v.read("assets.json", []) or []
    entry = {"file": f"assets/{name}.mp4", "kind": "stock_video", "source": hit["source"], "page": hit["page"],
             "licence": LICENCES[hit["source"]], "credit": hit["credit"], "query": query, "realistic": False,
             "credits": 0}
    assets.append(entry)
    v.write("assets.json", assets)
    return entry


# ---------- photos (AR-style backgrounds) ----------
def search_photos(query: str, orientation: str = "portrait", n: int = 8) -> list[dict[str, Any]]:
    """Free real photos: Pixabay first (keys are instant), then Pexels. Each hit: source, url, page, credit, w, h."""
    out: list[dict[str, Any]] = []
    key = config.secret("PIXABAY_API_KEY")
    if key:
        r = requests.get("https://pixabay.com/api/", timeout=30, params={
            "key": key, "q": query, "image_type": "photo", "orientation": "vertical" if orientation == "portrait" else "horizontal",
            "per_page": max(3, n), "safesearch": "true"})
        r.raise_for_status()
        for h in r.json().get("hits", []):
            url = h.get("largeImageURL") or h.get("webformatURL")
            if url:
                out.append({"source": "pixabay", "id": h["id"], "url": url, "page": h.get("pageURL", ""),
                            "credit": h.get("user", ""), "w": h.get("imageWidth"), "h": h.get("imageHeight"), "tags": h.get("tags", "")})
    key = config.secret("PEXELS_API_KEY")
    if key and len(out) < n:
        r = requests.get("https://api.pexels.com/v1/search", headers={"Authorization": key}, timeout=30,
                         params={"query": query, "orientation": orientation, "per_page": n})
        r.raise_for_status()
        for p in r.json().get("photos", []):
            out.append({"source": "pexels", "id": p["id"], "url": (p.get("src") or {}).get("portrait") or (p.get("src") or {}).get("large2x"),
                        "page": p.get("url", ""), "credit": p.get("photographer", ""), "w": p.get("width"), "h": p.get("height"),
                        "tags": p.get("alt", "")})
    return out[:n]


def fetch_photo(v: Video, hit: dict[str, Any], name: str, query: str = "") -> dict[str, Any]:
    """Download a chosen photo hit as a 9:16 crop into assets/<name>.jpg and record it (0 credits, not synthetic).
    The visuals agent looks at the search hits and picks the one that really shows the subject."""
    from io import BytesIO
    from PIL import Image
    r = requests.get(hit["url"], timeout=60)
    r.raise_for_status()
    im = Image.open(BytesIO(r.content)).convert("RGB")
    w, h = im.size
    if w / h > 9 / 16:
        tw = int(h * 9 / 16); im = im.crop(((w - tw) // 2, 0, (w - tw) // 2 + tw, h))
    else:
        th = int(w * 16 / 9); im = im.crop((0, (h - th) // 2, w, (h - th) // 2 + th))
    dest = v.dir / "assets" / f"{name}.jpg"
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest, quality=90)
    assets = v.read("assets.json", []) or []
    entry = {"file": f"assets/{name}.jpg", "kind": "stock_photo", "source": hit["source"], "page": hit["page"],
             "licence": LICENCES[hit["source"]], "credit": hit.get("credit", ""), "query": query, "realistic": False, "credits": 0}
    assets.append(entry)
    v.write("assets.json", assets)
    return entry
