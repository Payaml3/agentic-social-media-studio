"""The default 3D host for Blender scenes: a friendly robot any brand can use as it is. A brand with its own 3D
character puts it in brands/<slug>/mascot/mascot3d.py with the same functions, and this module hands every call to it.

Every 3D film puts the mascot on screen: it talks with the narration, changes pose and never covers the subject.
Plain bpy, no add-ons, works in any scene (the explainer-3d scenes included):

    import sys; sys.path.insert(0, "<repo>/renderers/blender")
    import mascot3d
    mascot = mascot3d.build(location=(1.2, 0, 0), scale=0.6, facing=-20)   # facing: degrees round Z, 0 = looks at -Y
    mascot3d.talk(mascot, words, fps=30)              # words: [{"start": s, "end": s}, ...] from channelkit words
    mascot3d.blink(mascot, fps=30, seconds=40)
    mascot3d.bob(mascot, fps=30, seconds=40)
    mascot3d.pose(mascot, frame=1, name="wave"); mascot3d.pose(mascot, frame=120, name="point_right")
    mascot3d.expression(mascot, frame=300, name="wow")
    mascot3d.show(mascot, frame=1); mascot3d.hide(mascot, frame=600)   # pop in and out (scale, 8 frames)

Poses: idle, wave, point_left, point_right, shrug, think, cheer, present. Expressions: smile, wow, happy,
squint. Sizes are for scale 1: about 1.1 units tall, feet at the location.
"""
from __future__ import annotations

import math

import bpy

CREAM = (0.93, 0.89, 0.80, 1)
TEAL = (0.05, 0.33, 0.38, 1)
DARK = (0.02, 0.025, 0.03, 1)
SCREEN = (0.008, 0.012, 0.016, 1)
CYAN = (0.0, 0.78, 1.0, 1)
ORANGE = (1.0, 0.42, 0.06, 1)

POSES = {  # (left arm, right arm) as (forward, out) degrees; head (tilt, turn); body lean
    "idle": ((0, 12), (0, 12), (0, 0), 0),
    "wave": ((0, 12), (15, 125), (-6, 6), 0),
    "point_left": ((75, 80), (0, 12), (0, 14), 0),
    "point_right": ((0, 12), (75, 80), (0, -14), 0),
    "shrug": ((20, 55), (20, 55), (8, 0), 0),
    "think": ((0, 12), (125, -20), (-10, 8), 0),
    "cheer": ((0, 160), (0, 160), (0, 0), 0),
    "present": ((40, 35), (10, 20), (0, 10), -4),
}


def _mat(name, color, emit=0.0, rough=0.38, metal=0.0, coat=0.25):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = color
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if "Coat Weight" in p.inputs:
        p.inputs["Coat Weight"].default_value = coat
    if emit:
        p.inputs["Emission Color"].default_value = color
        p.inputs["Emission Strength"].default_value = emit
    return m


def _obj(name, mat, parent, loc, scale=(1, 1, 1), rot=(0, 0, 0), bevel=0.0, smooth=True, mesh_op=None):
    mesh_op()
    o = bpy.context.active_object
    o.name = name
    o.location, o.scale, o.rotation_euler = loc, scale, [math.radians(a) for a in rot]
    if bevel:
        b = o.modifiers.new("bevel", "BEVEL")
        b.width, b.segments, b.limit_method = bevel, 4, "NONE"
        b.affect = "EDGES"
    if smooth:
        for poly in o.data.polygons:
            poly.use_smooth = True
    o.data.materials.append(mat)
    o.parent = parent
    return o


def _cube(*a, **k):
    return _obj(*a, mesh_op=lambda: bpy.ops.mesh.primitive_cube_add(size=1), **k)


def _cyl(*a, verts=24, **k):
    return _obj(*a, mesh_op=lambda: bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=0.5, depth=1), **k)


def _ball(*a, **k):
    return _obj(*a, mesh_op=lambda: bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=0.5), **k)


def _empty(name, parent, loc):
    e = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(e)
    e.empty_display_size = 0.05
    e.parent, e.location = parent, loc
    return e


def _arc(name, parent, loc, width, depth, mat, thick=0.012, segments=12):
    """A smile: a curve dipping by `depth` across `width`, drawn as a glowing tube."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", thick, 3
    sp = cu.splines.new("POLY")
    sp.points.add(segments)
    for i in range(segments + 1):
        u = i / segments * 2 - 1
        sp.points[i].co = (u * width / 2, 0, -depth * (1 - u * u), 1)
    o = bpy.data.objects.new(name, cu)
    bpy.context.scene.collection.objects.link(o)
    o.data.materials.append(mat)
    o.parent, o.location = parent, loc
    return o


def _key(o, frame, path, interp="BEZIER"):
    o.keyframe_insert(data_path=path, frame=frame)
    ad = o.animation_data
    if ad and ad.action:
        for fc in _fcurves(ad.action):
            if fc.data_path == path:
                for kp in fc.keyframe_points:
                    if int(round(kp.co[0])) == int(frame):
                        kp.interpolation = interp


def _fcurves(action):
    if hasattr(action, "fcurves"):
        return action.fcurves
    out = []  # Blender 5 layered actions
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                out.extend(bag.fcurves)
    return out


def build(name="the mascot", location=(0, 0, 0), scale=1.0, facing=0.0, light=True):
    """Make the mascot and return his parts (a dict) for talk(), pose(), blink() and the rest."""
    cream, teal, dark = _mat("sig_cream", CREAM), _mat("sig_teal", TEAL, rough=0.45), _mat("sig_dark", DARK, rough=0.6)
    screen = _mat("sig_screen", SCREEN, rough=0.08, coat=1.0)
    cyan, orange = _mat("sig_face", CYAN, emit=1.6), _mat("sig_bulb", ORANGE, emit=8.0)

    root = _empty(name, None, location)
    root.rotation_euler = (0, 0, math.radians(facing))
    root.scale = (scale,) * 3
    body = _empty(f"{name}_body", root, (0, 0, 0.30))
    neck = _empty(f"{name}_neck", body, (0, 0, 0.27))

    # Legs and sneakers
    for side, x in (("L", -0.075), ("R", 0.075)):
        for i in range(3):
            _cyl(f"{name}_leg{side}{i}", teal, root, (x, 0, 0.11 + i * 0.055), (0.07, 0.07, 0.05), bevel=0.008)
        _cube(f"{name}_shoe{side}", teal, root, (x, -0.025, 0.045), (0.11, 0.16, 0.07), bevel=0.03)
        _cube(f"{name}_sole{side}", cream, root, (x, -0.025, 0.012), (0.115, 0.165, 0.025), bevel=0.01)

    # Torso: cream body, teal belly, orange core
    _cube(f"{name}_torso", cream, body, (0, 0, 0.11), (0.26, 0.19, 0.24), bevel=0.07)
    _ball(f"{name}_belly", teal, body, (0, -0.075, 0.04), (0.17, 0.06, 0.09))
    _cyl(f"{name}_core_ring", teal, body, (0, -0.096, 0.15), (0.075, 0.075, 0.02), rot=(90, 0, 0), bevel=0.006)
    _cyl(f"{name}_core", orange, body, (0, -0.105, 0.15), (0.045, 0.045, 0.02), rot=(90, 0, 0))

    # Arms: shoulder pivots so poses only turn two numbers
    arms = {}
    for side, x, sgn in (("L", -0.15, -1), ("R", 0.15, 1)):
        piv = _empty(f"{name}_shoulder{side}", body, (x, 0, 0.19))
        for i in range(3):
            _cyl(f"{name}_arm{side}{i}", teal, piv, (sgn * 0.01, 0, -0.03 - i * 0.05), (0.07, 0.07, 0.05), bevel=0.008)
        _ball(f"{name}_hand{side}", cream, piv, (sgn * 0.012, 0, -0.19), (0.1, 0.09, 0.095))
        arms[side] = (piv, sgn)

    # Head: cream front shell, teal back, ear pods, vents, screen and face
    head = _empty(f"{name}_head", neck, (0, 0, 0.0))
    _cube(f"{name}_shell", cream, head, (0, -0.02, 0.2), (0.48, 0.22, 0.36), bevel=0.09)
    _cube(f"{name}_back", teal, head, (0, 0.09, 0.2), (0.44, 0.2, 0.33), bevel=0.09)
    for side, x in (("L", -0.25), ("R", 0.25)):
        _cyl(f"{name}_ear{side}", teal, head, (x, 0.0, 0.2), (0.08, 0.08, 0.05), rot=(0, 90, 0), bevel=0.012)
    for i in range(3):
        _cube(f"{name}_vent{i}", teal, head, (0.238, -0.04, 0.17 + i * 0.03), (0.01, 0.08, 0.012), bevel=0.004)
    _cube(f"{name}_screen", screen, head, (0, -0.128, 0.2), (0.38, 0.02, 0.27), bevel=0.05)
    face_y = -0.142
    eyes = [_cube(f"{name}_eye{s}", cyan, head, (x, face_y, 0.235), (0.045, 0.01, 0.085), bevel=0.018)
            for s, x in (("L", -0.07), ("R", 0.07))]
    mouths = {
        "smile": _arc(f"{name}_mouth_smile", head, (0, face_y, 0.15), 0.12, 0.035, cyan),
        "small": _cube(f"{name}_mouth_small", cyan, head, (0, face_y, 0.145), (0.06, 0.01, 0.03), bevel=0.012),
        "open": _cube(f"{name}_mouth_open", cyan, head, (0, face_y, 0.14), (0.075, 0.01, 0.06), bevel=0.022),
        "wow": _obj(f"{name}_mouth_wow", cyan, head, (0, face_y, 0.14), rot=(90, 0, 0),
                    mesh_op=lambda: bpy.ops.mesh.primitive_torus_add(major_radius=0.03, minor_radius=0.009)),
    }

    # Antenna: a zigzag wire and a glowing bulb
    cu = bpy.data.curves.new(f"{name}_antenna", "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", 0.007, 2
    sp = cu.splines.new("POLY")
    pts = [(0, 0, 0.37), (0.0, 0, 0.42), (0.03, 0, 0.45), (-0.02, 0, 0.49), (0.04, 0, 0.53), (0.06, 0, 0.56)]
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (*p, 1)
    ant = bpy.data.objects.new(f"{name}_antenna", cu)
    bpy.context.scene.collection.objects.link(ant)
    ant.data.materials.append(dark)
    ant.parent = head
    _cyl(f"{name}_antenna_base", teal, head, (0, 0, 0.375), (0.05, 0.05, 0.025), bevel=0.008)
    bulb = _ball(f"{name}_bulb", orange, head, (0.065, 0, 0.58), (0.05, 0.05, 0.05))
    if light:
        ld = bpy.data.lights.new(f"{name}_bulb_light", "POINT")
        ld.energy, ld.color, ld.shadow_soft_size = 4.0, ORANGE[:3], 0.03
        lo = bpy.data.objects.new(f"{name}_bulb_light", ld)
        bpy.context.scene.collection.objects.link(lo)
        lo.parent, lo.location = head, (0.065, -0.02, 0.58)

    base = {o.name: tuple(o.scale) for o in eyes + list(mouths.values())}
    mascot = {"base": base, "name": name, "root": root, "body": body, "neck": neck, "head": head, "arms": arms,
           "eyes": eyes, "mouths": mouths, "bulb": bulb, "scale": scale}
    _mouth(mascot, 1, "smile", interp="CONSTANT")
    pose(mascot, 1, "idle", ease=0)
    return mascot


def _sized(mascot, o, factor):
    b = mascot["base"][o.name]
    return tuple(b[i] * factor[i] for i in range(3))


def _mouth(mascot, frame, which, interp="CONSTANT"):
    for k, o in mascot["mouths"].items():
        o.scale = _sized(mascot, o, (1, 1, 1) if k == which else (0, 0, 0))
        _key(o, frame, "scale", interp)


def talk(mascot, words, fps=30, offset_s=0.0):
    """Move the mouth with the narration: open on each word, a smile in the pauses (> 0.25 s)."""
    words = sorted(words, key=lambda w: w["start"])
    for i, w in enumerate(words):
        a = int(round((w["start"] + offset_s) * fps)) + 1
        b = max(a + 2, int(round((w["end"] + offset_s) * fps)) + 1)
        shape = "open" if (b - a) >= 7 or i % 3 == 1 else "small"
        _mouth(mascot, a, shape)
        if b - a >= 8:  # a long word: close briefly in the middle so it reads as syllables
            mid = (a + b) // 2
            _mouth(mascot, mid, "small")
            _mouth(mascot, mid + 2, "open")
        nxt = words[i + 1]["start"] + offset_s if i + 1 < len(words) else None
        if nxt is None or nxt - (w["end"] + offset_s) > 0.25:
            _mouth(mascot, b, "smile")
        else:
            _mouth(mascot, b, "small")


def blink(mascot, fps=30, seconds=60, every=3.2):
    t = 1.3
    while t < seconds:
        f = int(t * fps)
        for e in mascot["eyes"]:
            for df, z in ((0, 1), (2, 0.1), (5, 1)):
                e.scale = _sized(mascot, e, (1, 1, z))
                _key(e, f + df, "scale")
        t += every + (0.9 if int(t) % 2 else -0.6)


def bob(mascot, fps=30, seconds=60, height=0.012):
    """A gentle idle sway so the mascot never freezes, even when the camera holds."""
    body = mascot["body"]
    base = body.location.z
    f, up = 1, True
    while f < seconds * fps + fps:
        body.location.z = base + (height if up else 0)
        body.rotation_euler.y = math.radians(1.5 if up else -1.5)
        _key(body, f, "location"); _key(body, f, "rotation_euler")
        f += int(fps * 0.75); up = not up


def pose(mascot, frame, name="idle", ease=8):
    """Blend into a pose over `ease` frames ending at `frame`."""
    (lf, lo), (rf, ro), (tilt, turn), lean = POSES[name]
    for side, (fwd, out) in (("L", (lf, lo)), ("R", (rf, ro))):
        piv, sgn = mascot["arms"][side]
        if ease:
            _key(piv, max(1, frame - ease), "rotation_euler")
        piv.rotation_euler = (math.radians(-fwd), -sgn * math.radians(out), 0)
        _key(piv, frame, "rotation_euler")
    neck = mascot["neck"]
    if ease:
        _key(neck, max(1, frame - ease), "rotation_euler")
    neck.rotation_euler = (math.radians(tilt), 0, math.radians(turn))
    _key(neck, frame, "rotation_euler")
    if name == "wave":  # wag the raised hand
        piv, sgn = mascot["arms"]["R"]
        for i, d in enumerate((20, -10, 20, 0)):
            piv.rotation_euler = (math.radians(-15), -sgn * math.radians(125 + d), 0)
            _key(piv, frame + 5 * (i + 1), "rotation_euler")


def expression(mascot, frame, name="smile", hold=20):
    """A face for a beat: smile, wow (round mouth), happy (^ ^ eyes, open mouth) or squint."""
    eyes = mascot["eyes"]
    shapes = {"smile": ((1, 1, 1), "smile"), "wow": ((1.25, 1, 1.15), "wow"),
              "happy": ((1.2, 1, 0.35), "open"), "squint": ((1.3, 1, 0.25), "small")}
    eye_scale, mouth = shapes[name]
    for e in eyes:
        e.scale = _sized(mascot, e, eye_scale)
        _key(e, frame, "scale", "CONSTANT")
    _mouth(mascot, frame, mouth)
    if hold:
        for e in eyes:
            e.scale = _sized(mascot, e, (1, 1, 1))
            _key(e, frame + hold, "scale", "CONSTANT")


def show(mascot, frame, length=8):
    r = mascot["root"]; s = mascot["scale"]
    r.scale = (0.001,) * 3; _key(r, frame, "scale")
    r.scale = (s * 1.08,) * 3; _key(r, frame + int(length * 0.7), "scale")
    r.scale = (s,) * 3; _key(r, frame + length, "scale")


def hide(mascot, frame, length=8):
    r = mascot["root"]; s = mascot["scale"]
    r.scale = (s,) * 3; _key(r, frame, "scale")
    r.scale = (0.001,) * 3; _key(r, frame + length, "scale")

# A brand's own 3D character replaces this default: brands/<slug>/mascot/mascot3d.py with the same functions
# (build, talk, blink, bob, pose, expression, show, hide). Engine upgrades never touch the brand folder.
def _brand_override() -> None:
    import importlib.util
    import os
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    default = root / "brands" / "DEFAULT"
    slug = os.environ.get("BRAND") or (default.read_text(encoding="utf-8").strip() if default.exists() else "")
    f = root / "brands" / slug / "mascot" / "mascot3d.py"
    if not slug or not f.is_file():
        return
    spec = importlib.util.spec_from_file_location("brand_mascot3d", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for name in ("build", "talk", "blink", "bob", "pose", "expression", "show", "hide", "POSES"):
        if hasattr(mod, name):
            globals()[name] = getattr(mod, name)


_brand_override()


# A brand's own 3D character replaces this default: brands/<slug>/mascot/mascot3d.py with the same functions
# (build, talk, blink, bob, pose, expression, show, hide). Engine upgrades never touch the brand folder.
def _brand_override() -> None:
    import importlib.util
    import os
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    default = root / "brands" / "DEFAULT"
    slug = os.environ.get("BRAND") or (default.read_text(encoding="utf-8").strip() if default.exists() else "")
    f = root / "brands" / slug / "mascot" / "mascot3d.py"
    if not slug or not f.is_file():
        return
    spec = importlib.util.spec_from_file_location("brand_mascot3d", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for name in ("build", "talk", "blink", "bob", "pose", "expression", "show", "hide", "POSES"):
        if hasattr(mod, name):
            globals()[name] = getattr(mod, name)


_brand_override()
