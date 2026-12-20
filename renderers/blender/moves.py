"""Camera moves the scriptwriter names instead of coordinates. Each returns keyframes for lib.camera()."""
from mathutils import Vector


def _pts(anchor):
    p = Vector(anchor["pos"]); f = Vector(anchor["face"]).normalized()
    side = Vector((0, 0, 1)).cross(f)
    side = side.normalized() if side.length > 1e-3 else Vector((1, 0, 0))
    return p, f, side


def glide_in(anchor, frames, far=18.0, near=2.6):
    """Low glide from far away down the scene, curving in to face the subject (the street-to-window move)."""
    p, f, side = _pts(anchor)
    start = p + f * far * 0.35 + side * far * -0.9; start.z = 0.45
    mid = p + f * far * 0.3 + side * far * -0.35; mid.z = 0.9
    end = p + f * near + side * -near * 0.5; end.z = p.z
    look0 = p + side * far * 0.15; look0.z = p.z + 0.6
    return [{"f": 1, "pos": tuple(start), "look": tuple(look0), "lens": 24},
            {"f": int(frames * 0.4), "pos": tuple(mid), "look": tuple(p + Vector((0, 0, 0.2))), "lens": 26},
            {"f": int(frames * 0.75), "pos": tuple(p + f * near * 1.6 + side * -near * 0.6), "look": tuple(p), "lens": 28},
            {"f": frames, "pos": tuple(end), "look": tuple(p), "lens": 30}]


def push_in(anchor, frames, start=5.0, end=1.6):
    p, f, _ = _pts(anchor)
    return [{"f": 1, "pos": tuple(p + f * start), "look": tuple(p), "lens": 28},
            {"f": frames, "pos": tuple(p + f * end), "look": tuple(p), "lens": 32}]


def orbit(anchor, frames, radius=3.0, degrees=50):
    import math
    p, f, side = _pts(anchor)
    keys = []
    for i in range(5):
        a = math.radians(-degrees / 2 + degrees * i / 4)
        pos = p + (f * math.cos(a) + side * math.sin(a)) * radius
        keys.append({"f": 1 + int((frames - 1) * i / 4), "pos": tuple(pos), "look": tuple(p), "lens": 30})
    return keys


def crane_down(anchor, frames, high=6.0, dist=3.0):
    p, f, _ = _pts(anchor)
    top = p + f * 0.6 + Vector((0, 0, high))
    return [{"f": 1, "pos": tuple(top), "look": tuple(p), "lens": 24},
            {"f": frames, "pos": tuple(p + f * dist + Vector((0, 0, 0.3))), "look": tuple(p), "lens": 30}]


def pan_across(anchor, frames, dist=3.0, span=4.0):
    p, f, side = _pts(anchor)
    return [{"f": 1, "pos": tuple(p + f * dist - side * span / 2), "look": tuple(p - side * span / 4), "lens": 30},
            {"f": frames, "pos": tuple(p + f * dist + side * span / 2), "look": tuple(p + side * span / 4), "lens": 30}]


MOVES = {"glide_in": glide_in, "push_in": push_in, "orbit": orbit, "crane_down": crane_down, "pan_across": pan_across}
