"""Brand selection and paths.

The engine is brand-agnostic. Everything brand-specific lives in brands/<slug>/:
config.yaml, brand.md, voice.md, roles.json, mascot/. Pick the brand with --brand on the CLI,
the BRAND environment variable, or the slug in brands/DEFAULT. Outputs go to videos/<slug>/ and
data/<slug>/, so several brands can share one repo without touching each other.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
BRANDS = ROOT / "brands"
_selected: str | None = None


def select(slug: str | None) -> None:
    """Choose the brand for this process (the CLI's --brand)."""
    global _selected
    _selected = slug
    load.cache_clear()


def brand() -> str:
    slug = _selected or os.environ.get("BRAND")
    if not slug and (BRANDS / "DEFAULT").exists():
        slug = (BRANDS / "DEFAULT").read_text(encoding="utf-8").strip()
    if not slug:
        real = brands()
        if len(real) != 1:
            raise RuntimeError("several brands: pass --brand, set BRAND, or write a slug to brands/DEFAULT")
        slug = real[0]
    if not (BRANDS / slug / "config.yaml").exists():
        raise RuntimeError(f"no brand {slug!r}: brands/{slug}/config.yaml is missing")
    return slug


def brands() -> list[str]:
    """Every brand folder with a config (folders starting with _ are templates)."""
    return sorted(p.parent.name for p in BRANDS.glob("*/config.yaml") if not p.parent.name.startswith("_"))


def brand_dir(slug: str | None = None) -> Path:
    return BRANDS / (slug or brand())


@lru_cache(maxsize=8)
def load(path: str | None = None) -> dict[str, Any]:
    p = Path(path) if path else brand_dir() / "config.yaml"
    with p.open(encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if not path:
        apply_slot_override(cfg, ROOT / "data" / brand() / "slots.json")
    return cfg


SLOT_KEYS = ("short_slots_local", "short_slots_weekend_local")


def _valid_slots(v: Any) -> bool:
    return (isinstance(v, list) and 1 <= len(v) <= 4
            and all(isinstance(x, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", x) for x in v))


def apply_slot_override(cfg: dict[str, Any], slots_file: Path) -> None:
    """Founder 2026-12-19: the analytics agent moves the Short posting times itself from the numbers. It writes
    data/<brand>/slots.json ({"short_slots_local": [...], "short_slots_weekend_local": [...], "why": ...}), which
    is merged automatically like its other data files, and it replaces the London slots in config.yaml. Only the
    slot lists can be set this way, 1 to 4 "HH:MM" times each; a bad file is ignored and config.yaml stands."""
    try:
        over = json.loads(slots_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    pub = cfg.get("publishing")
    if not isinstance(over, dict) or not isinstance(pub, dict) or not pub.get("short_slots_local"):
        return
    for k in SLOT_KEYS:
        if k in over and _valid_slots(over[k]):
            pub[k] = list(over[k])


def load_brand(slug: str) -> dict[str, Any]:
    with (BRANDS / slug / "config.yaml").open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def owner() -> str:
    """Who approves long-form videos for this brand (shown in messages, never used for auth)."""
    return (load().get("channel") or {}).get("owner") or "the owner"


DEFAULT_PALETTE = {"bg": "#111111", "panel": "#333333", "highlight": "#FFFFFF", "accent": "#FF7A1A", "text": "#F4F4F4"}


def palette() -> dict[str, str]:
    return {**DEFAULT_PALETTE, **((load().get("style") or {}).get("palette") or {})}


def videos_dir() -> Path:
    return ROOT / "videos" / brand()


def data_dir() -> Path:
    d = ROOT / "data" / brand()
    d.mkdir(parents=True, exist_ok=True)
    return d


def kill_switch_file() -> Path:
    """Per brand, plus a global one: data/KILL_SWITCH stops every brand."""
    return data_dir() / "KILL_SWITCH"


def secret(name: str) -> str | None:
    """A credential from the environment: <BRAND>_<NAME> first (MY_BRAND_YT_REFRESH_TOKEN), then <NAME>."""
    key = re.sub(r"[^A-Z0-9]", "_", brand().upper()) + "_" + name
    return os.environ.get(key) or os.environ.get(name)
