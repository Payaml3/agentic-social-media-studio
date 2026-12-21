"""Realistic generic people for the 3D films, made with MPFB (MakeHuman for Blender, founder 2026-12-20).

The library people and hand-built figures read as toys next to our real props. MPFB builds a person with real
proportions, a skin that lets light through (subsurface scattering), eyes with a clear cornea, eyebrows,
lashes, hair and clothes, all from code. The Mac installs MPFB and its CC0 "makehuman system assets" once
(the `explainer3d` workflow); the people it makes are CC0, so no credit line is needed.

    import sys; sys.path.insert(0, "<repo>/renderers/blender")
    import people
    if people.available():
        p = people.build(sex="female", age=24, skin="young_african_female", hair="bob02",
                         clothes=["female_casualsuit01"], location=(0, 0, 0), facing=20)
        people.pose_bone(p, "upperarm01.L", (0, 0, 60), frame=1)   # degrees, XYZ Euler, keyed
    else:
        ...  # the old way: a library model, or the person seen through a hand or what they touch

`build` returns the basemesh; its rig (MPFB's "default" skeleton) is `p.parent`. Sizes are metres, feet on the
ground at `location`, about 1.6 to 1.8 tall. Everything not found is skipped with a printed note, never raised,
so a missing asset costs one hair style, not the film.
"""
from __future__ import annotations

import importlib
import math
import sys

import bpy

# Names in the "makehuman system assets" pack (CC0). Skins: young|middleage|old _ caucasian|african|asian _ male|female.
HAIR = ["afro01", "bob01", "bob02", "braid01", "long01", "ponytail01", "short01", "short02", "short03", "short04"]


def _mpfb(module: str, symbol: str):
    """MPFB's own import quirk: an extension's package name is not known in advance (bl_ext.<repo>.mpfb)."""
    for name in list(sys.modules):
        if name.endswith(module):
            return getattr(importlib.import_module(name), symbol)
    raise ImportError(f"MPFB is not loaded ({module})")


def _enable() -> bool:
    if any(n.endswith("mpfb.services.humanservice") for n in sys.modules):
        return True
    for name in ("bl_ext.user_default.mpfb", "bl_ext.blender_org.mpfb", "mpfb"):
        try:
            bpy.ops.preferences.addon_enable(module=name)
            importlib.import_module(name + ".services.humanservice")
            return True
        except Exception:  # noqa: BLE001 - try the next place the extension can live
            continue
    return False


def available() -> bool:
    """True when MPFB and its system assets are installed on this machine."""
    if not _enable():
        return False
    try:
        assets = _mpfb("mpfb.services.assetservice", "AssetService")
        return assets.find_asset_absolute_path("young_caucasian_female.mhmat", asset_subdir="skins") is not None
    except Exception:  # noqa: BLE001
        return False


def _find(name: str, subdir: str, ext: str) -> str | None:
    assets = _mpfb("mpfb.services.assetservice", "AssetService")
    path = assets.find_asset_absolute_path(name if name.endswith(ext) else name + ext, asset_subdir=subdir)
    if path is None:
        print(f"people: {subdir}/{name} not found, skipped")
    return path


def build(*, sex: str = "female", age: float = 25, weight: float = 0.5, muscle: float = 0.5, height: float = 0.5,
          skin: str | None = None, hair: str | None = "short02",
          clothes: list[str] | tuple[str, ...] = (), location=(0, 0, 0), facing: float = 0.0,
          name: str = "person", subdiv: int = 1) -> bpy.types.Object:
    """One person. age in years (1 to 90); weight, muscle, height 0 to 1 (0.5 average); facing in degrees round Z."""
    humans = _mpfb("mpfb.services.humanservice", "HumanService")
    targets = _mpfb("mpfb.services.targetservice", "TargetService")

    macro = targets.get_default_macro_info_dict()
    macro["gender"] = 1.0 if sex == "male" else 0.0
    # MPFB's age slider: 0 = 1 year, 0.1875 = 11, 0.5 = 25, 1 = 90 (piecewise linear, as in MakeHuman).
    a = max(1.0, min(90.0, float(age)))
    macro["age"] = (a - 1) / 10 * 0.1875 if a < 11 else 0.1875 + (a - 11) / 14 * 0.3125 if a < 25 \
        else 0.5 + (a - 25) / 65 * 0.5
    macro["weight"], macro["muscle"], macro["height"] = weight, muscle, height

    body = humans.create_human(macro_detail_dict=macro)
    body.name = name
    humans.add_builtin_rig(body, "default")

    group = "old" if a >= 60 else "middleage" if a >= 40 else "young"
    skin_file = _find(skin or f"{group}_caucasian_{'male' if sex == 'male' else 'female'}", "skins", ".mhmat")
    if skin_file:
        humans.set_character_skin(skin_file, body, skin_type="ENHANCED_SSS")

    parts = [("eyes", "high-poly", "Eyes"), ("eyebrows", "eyebrow001", "Eyebrows"),
             ("eyelashes", "eyelashes01", "Eyelashes"), ("teeth", "teeth_base", "Teeth"),
             ("tongue", "tongue01", "Tongue")]
    if hair:
        parts.append(("hair", hair, "Hair"))
    parts += [("clothes", c, "Clothes") for c in clothes]
    for subdir, asset, kind in parts:
        path = _find(asset, subdir, ".mhclo")
        if path:
            humans.add_mhclo_asset(path, body, asset_type=kind, subdiv_levels=subdiv)

    rig = body.parent or body
    rig.location = location
    rig.rotation_euler[2] = math.radians(facing)
    return body


def pose_bone(body: bpy.types.Object, bone: str, degrees, frame: int | None = None) -> None:
    """Rotate one bone of the person's rig (XYZ Euler, degrees) and key it on `frame` if given."""
    rig = body.parent
    if rig is None or bone not in rig.pose.bones:
        print(f"people: no bone {bone}, skipped")
        return
    pb = rig.pose.bones[bone]
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = [math.radians(d) for d in degrees]
    if frame is not None:
        pb.keyframe_insert("rotation_euler", frame=frame)
