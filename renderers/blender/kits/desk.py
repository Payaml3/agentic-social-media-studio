"""Night desk under a warm lamp: wooden top, a cardboard box, a phone, a mug. For objects you hold or look at
up close (QR codes, gadgets, batteries, small experiments)."""
import math

import lib

ASSETS = {"models": ["cardboard_box_01", "desk_lamp_arm_01"], "textures": ["brushed_concrete", "concrete_wall_008"],
          "hdri": ["modern_buildings_night"]}
ANCHORS = {
    "desk": {"pos": (0.0, 0.0, 0.8), "face": (0, -1, 0.6), "surface": "floor"},
    "box_top": {"pos": (0.0, 0.0, 1.06), "face": (0, -0.6, 1), "surface": "floor"},
}


def build(frames: int):
    lib.night_sky("modern_buildings_night", strength=0.25)
    wood = lib.flat("wood", (0.25, 0.12, 0.06), 0.45)
    lib.cube("desk", (0, 0, 0.75), (2.4, 1.4, 0.06), wood)
    wall = lib.pbr("wall", "concrete_wall_008", 0.5, 1.0, tint=(0.35, 0.37, 0.42))
    lib.cube("wall", (0, 1.2, 1.5), (6, 0.2, 3), wall, uv=2)
    lib.cube("floor", (0, 0, 0), (6, 6, 0.02), lib.pbr("floor", "brushed_concrete", 0.5, 0.9, tint=(0.4, 0.4, 0.42)), uv=2)
    lib.cube("box", (0, 0, 0.92), (0.55, 0.42, 0.28), lib.flat("card", (0.55, 0.38, 0.22), 0.8))
    lib.cube("phone", (0.62, -0.25, 0.785), (0.16, 0.32, 0.012), lib.flat("ph", (0.03, 0.03, 0.04), 0.2, 0.6))
    lib.cube("screen", (0.62, -0.25, 0.792), (0.145, 0.3, 0.002), lib.flat("scr", (0.02, 0.05, 0.1), 0.1, emit=(0.3, 0.6, 1), strength=4))
    lib.model("desk_lamp_arm_01", (-0.8, 0.35, 0.78), rot_z=-30)
    lib.light("SPOT", (-0.55, 0.2, 1.35), 60, (1.0, 0.72, 0.45), 0.08, aim=(0, 0, 0.9), cone=70)
    lib.light("AREA", (1.5, -1.5, 2.0), 40, (0.35, 0.5, 1.0), 2.0, aim=(0, 0, 0.9))
    lib.fog((0, 0, 1.5), (6, 6, 3), density=0.02, color=(0.8, 0.75, 0.7))
