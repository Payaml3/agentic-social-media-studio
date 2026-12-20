"""Rainy night street: wet asphalt, brick and concrete blocks with lit windows and neon-named shopfronts, parked
cars (Kenney CC0), traffic lights, street lamps, a shop window
with neon, fog and rain. For anything that happens outdoors in a city (traffic, signals, shops, phones)."""
import math
import random

import lib

ASSETS = {
    "models": ["street_lamp_01", "fire_hydrant", "metal_trash_can", "rollershutter_door", "power_box_01",
               "cardboard_box_01", "trashbag", "planter_box_01", "utility_box_01", "covered_car"],
    "textures": ["asphalt_02", "brick_wall_02", "brushed_concrete", "concrete_wall_008"],
    "hdri": ["modern_buildings_night"],
    "kenney": {"city-kit-roads": ["traffic-light", "road-sign-street", "dumpster", "construction-cone"]},
}
SHOPS = [("CAFE", (1.0, 0.55, 0.2)), ("24/7", (0.2, 0.9, 1.0)), ("PHONE FIX", (0.3, 1.0, 0.45)),
         ("NOODLES", (1.0, 0.25, 0.2)), ("PHARMACY", (0.2, 1.0, 0.6)), ("BOOKS", (1.0, 0.75, 0.3)),
         ("ARCADE", (0.8, 0.3, 1.0)), ("LAUNDRY", (0.4, 0.7, 1.0)), ("PIZZA", (1.0, 0.4, 0.15)),
         ("REPAIR", (1.0, 0.85, 0.3)), ("KEBAB", (1.0, 0.5, 0.2)), ("BAR", (1.0, 0.2, 0.5))]
# pos: the point of interest; face: unit vector from it toward where a viewer stands; up: surface height for props
ANCHORS = {
    "shop_window": {"pos": (5.62, 6.2, 1.6), "face": (-1, 0, 0), "surface": "wall"},
    "street": {"pos": (0.0, 18.0, 2.5), "face": (0, -1, 0), "surface": "none"},
    "lamp": {"pos": (3.9, 2.0, 3.6), "face": (-1, 0, 0), "surface": "none"},
    "pavement": {"pos": (4.0, 0.4, 0.4), "face": (-1, -0.3, 0), "surface": "floor"},
}


def build(frames: int):
    rnd = random.Random(4)
    lib.night_sky("modern_buildings_night")
    asphalt = lib.pbr("asphalt", "asphalt_02", 0.25, 0.8, wet=True, tint=(0.55, 0.55, 0.6))
    side = lib.pbr("sidewalk", "brushed_concrete", 0.4, 0.9, wet=True, tint=(0.6, 0.6, 0.62))
    brick = lib.pbr("brick", "brick_wall_02", 0.35, 1.0, tint=(0.75, 0.6, 0.55))
    conc = lib.pbr("conc", "concrete_wall_008", 0.3, 1.0, tint=(0.5, 0.52, 0.58))
    lib.plane("road", (0, 4, 0), (7, 60), asphalt)
    for s in (-1, 1):
        lib.cube(f"curb{s}", (s * 4.25, 4, 0.08), (1.5, 60, 0.16), side, uv=2)
    paint = lib.flat("paint", (0.85, 0.7, 0.2), 0.35)
    for i in range(14):
        lib.plane(f"lane{i}", (0, -16 + i * 4, 0.005), (0.14, 2.0), paint)
    warm = lib.flat("winwarm", (0.1, 0.07, 0.04), 0.3, emit=(1.0, 0.62, 0.3), strength=2.2)
    cool = lib.flat("wincool", (0.05, 0.07, 0.1), 0.3, emit=(0.45, 0.6, 1.0), strength=1.6)
    dark = lib.flat("windark", (0.02, 0.025, 0.035), 0.08, metal=0.3)

    def block(x, y, depth, height, facade, side_sign):
        lib.cube(f"bld{x}_{y}", (x + side_sign * depth / 2, y, height / 2), (depth, 5.6, height), facade, uv=1.0)
        if not (side_sign < 0 and y in (6, 12)):  # keep the hero window free of reflected neon
            storefront(x, y, side_sign)
        for row in range(1, int(height / 3)):
            for col in (-1.6, 0, 1.6):
                m = rnd.choices([warm, cool, dark], [0.45, 0.15, 0.4])[0]
                lib.plane(f"w{x}{y}{row}{col}", (x - 0.02 * side_sign, y + col, row * 3 + 1.2), (1.0, 1.4), m,
                          rot=(math.radians(90), 0, math.radians(90)))
    shop_i = iter(SHOPS * 3)

    def storefront(x, y, side_sign):
        """Ground floor: a lit window with a coloured interior, a striped awning and a neon name."""
        name, c = next(shop_i)
        f = x - 0.03 * side_sign
        rz = math.radians(90)
        interior = lib.flat(f"in{x}{y}", (0.1, 0.08, 0.06), 0.4, emit=tuple(0.35 + 0.65 * v for v in c), strength=1.1)
        lib.plane(f"sf{x}{y}", (f, y, 1.25), (4.2, 2.1), interior, rot=(math.radians(90), 0, rz))
        lib.cube(f"sfr{x}{y}", (x - 0.06 * side_sign, y, 2.38), (0.12, 4.6, 0.16), dark)
        aw = lib.flat(f"aw{x}{y}", tuple(0.35 * v + 0.05 for v in c), 0.6)
        a = lib.cube(f"awn{x}{y}", (x - 0.55 * side_sign, y, 2.75), (1.1, 4.4, 0.08), aw)
        a.rotation_euler = (0, math.radians(-14) * side_sign, 0)
        neon_m = lib.flat(f"ne{x}{y}", c, 0.3, emit=c, strength=18)
        bpy.ops.object.text_add(location=(x - 0.08 * side_sign, y, 3.35),
                                rotation=(math.radians(90), 0, math.radians(-90 if side_sign > 0 else 90)))
        t = bpy.context.object; t.data.body = name; t.data.size = 0.7; t.data.extrude = 0.02
        t.data.align_x = "CENTER"; t.data.align_y = "CENTER"; t.data.materials.append(neon_m)
        t.visible_glossy = False  # no mirrored shop names in glass and puddles
        lib.light("POINT", (x - 0.9 * side_sign, y, 1.5), 40, tuple(0.6 + 0.4 * v for v in c), 0.6)

    import bpy
    for y in range(-18, 34, 6):
        if y != 6:
            block(5.0, y, 6, rnd.choice([12, 15, 18, 21]), rnd.choice([brick, conc]), 1)
        block(-5.0, y, 6, rnd.choice([12, 15, 18, 24]), rnd.choice([brick, conc]), -1)

    # the shop: brick body, a framed window opening, glass, a lit interior
    lib.cube("shop", (8.6, 6, 3.2), (4.8, 5.6, 6.4), brick, uv=1.0)
    for nm, loc, size in (("top", (5.6, 6, 4.6), (1.2, 5.6, 3.6)), ("sill", (5.6, 6, 0.2), (1.2, 5.6, 0.4)),
                          ("pl", (5.6, 3.6, 1.6), (1.2, 0.8, 2.4)), ("pr", (5.6, 8.4, 1.6), (1.2, 0.8, 2.4))):
        lib.cube("shop_" + nm, loc, size, brick, uv=1.0)
    lib.cube("shop_floor", (5.6, 6, 0.41), (1.2, 4.0, 0.02), lib.flat("floor", (0.3, 0.25, 0.2), 0.4))
    lib.plane("shop_back", (6.18, 6.0, 1.6), (4.0, 2.4), lib.flat("backwall", (0.35, 0.33, 0.32), 0.7),
              rot=(math.radians(90), 0, math.radians(90)))
    lib.plane("glass", (5.02, 6.0, 1.6), (4.0, 2.4), lib.flat("glass", (0.8, 0.9, 1.0), 0.02, transmission=1.0),
              rot=(math.radians(90), 0, math.radians(90)))
    neon = lib.flat("neon", (0.9, 0.1, 0.3), 0.3, emit=(1.0, 0.08, 0.35), strength=25)
    bpy.ops.curve.primitive_bezier_circle_add(radius=0.32, location=(4.95, 4.55, 2.45), rotation=(0, math.radians(90), 0))
    ring = bpy.context.object; ring.data.bevel_depth = 0.025; ring.data.materials.append(neon)
    lib.light("POINT", (4.4, 4.55, 2.4), 25, (1.0, 0.15, 0.4), 0.2)
    lib.light("AREA", (5.2, 6.2, 2.65), 35, (0.95, 0.92, 1.0), 0.8, aim=(5.62, 6.2, 1.5))
    lib.light("POINT", (4.3, 6.2, 0.6), 20, (1.0, 0.2, 0.4), 0.3)
    lib.model("rollershutter_door", (5.02, 1.3, 0), rot_z=90)

    for y in (-10, 2, 14):
        for s in (-1, 1):
            yy = y + (2 if s < 0 else 0)
            lib.model("street_lamp_01", (s * 3.9, yy, 0.16), rot_z=90 if s > 0 else -90)
            lib.light("SPOT", (s * 3.3, yy, 3.7), 500, (1.0, 0.68, 0.38), 0.15, aim=(s * 2.2, yy, 0), cone=80)
    lib.model("fire_hydrant", (3.9, 0.4, 0.16), rot_z=40)
    lib.model("metal_trash_can", (4.1, 9.2, 0.16))
    lib.model("power_box_01", (4.6, -3.5, 0.16), rot_z=90)
    lib.model("cardboard_box_01", (4.4, 8.4, 0.16), rot_z=20)
    lib.model("trashbag", (4.2, 8.9, 0.16))
    lib.model("utility_box_01", (-4.5, 4.0, 0.16), rot_z=-90)
    lib.model("planter_box_01", (-4.2, 10.0, 0.16))
    for x, y, c in ((-2.6, 26, (1, 0.1, 0.05)), (2.8, 30, (0.1, 1, 0.3)), (0.0, 40, (1, 0.7, 0.2))):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.18, location=(x, y, 4.6))
        bpy.context.object.data.materials.append(lib.flat(f"sig{x}", c, 0.3, emit=c, strength=40))
    # parked cars under covers (realistic), moving traffic only as distant head and tail lights
    for x, y, r in ((3.0, -12, 2), (-3.0, -5, 178), (-3.0, 16, 181), (3.0, 27, -1)):
        lib.model("covered_car", (x, y, 0.0), rot_z=r)
    head = lib.flat("head", (1, 0.95, 0.85), 0.2, emit=(1.0, 0.93, 0.8), strength=60)
    tail = lib.flat("tail", (1, 0.05, 0.02), 0.2, emit=(1.0, 0.05, 0.02), strength=40)
    for i, (lane, y0, y1, m) in enumerate(((1.6, 60, 34, head), (-1.6, 32, 58, tail), (1.6, 90, 52, head))):
        for dx in (-0.6, 0.6):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.09, location=(lane + dx, y0, 0.75))
            o = bpy.context.object; o.data.materials.append(m)
            for f, y in ((1, y0), (frames, y1)):
                o.location.y = y; o.keyframe_insert("location", frame=f)
            lib.linear(o)
    for y, s_ in ((22, 1), (22, -1)):
        lib.kenney("city-kit-roads", "traffic-light", (s_ * 3.9, y, 0.16), rot_z=90 if s_ > 0 else -90, scale=8)
    lib.light("POINT", (3.9, 22, 3.9), 30, (1.0, 0.12, 0.05), 0.1)
    lib.light("POINT", (-3.9, 22, 3.9), 30, (1.0, 0.12, 0.05), 0.1)
    lib.kenney("city-kit-roads", "road-sign-street", (-4.0, -2.0, 0.16), rot_z=90, scale=7)
    lib.kenney("city-kit-roads", "dumpster", (-4.4, 8.0, 0.16), rot_z=90, scale=8)
    lib.kenney("city-kit-roads", "construction-cone", (2.6, -8.0, 0.0), scale=6)
    lib.rain((-4, -6), (6, 12), frames)
    lib.fog((0, 8, 6), (28, 80, 12))
