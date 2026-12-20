"""Story props placed at a kit anchor: a QR code with glowing finder squares, and 3D text."""
import math

import bpy
from mathutils import Vector

import lib


def _frame(anchor):
    """Right and up vectors of the surface an anchor sits on, seen from the viewer."""
    face = Vector(anchor["face"]).normalized()
    up = Vector((0, 0, 1)) if abs(face.z) < 0.9 else Vector((0, 1, 0))
    right = up.cross(face).normalized() * -1
    up = face.cross(right).normalized() * -1
    return face, right, up


def qr(anchor, data="ODD SIGNAL", size=1.5, glow=(0.6, 0.75), frames=150):
    """glow: (start, full) as fractions of the shot when the 3 finder squares light up."""
    import qrcode
    q = qrcode.QRCode(version=1, border=0); q.add_data(data); q.make(); mx = q.get_matrix(); n = len(mx)
    face, right, up = _frame(anchor)
    c = Vector(anchor["pos"]) + face * 0.01
    cell = size / n
    paper = lib.flat("qrpaper", (0.95, 0.95, 0.92), 0.6)
    ink = lib.flat("qrink", (0.015, 0.015, 0.02), 0.4)
    glowm = lib.flat("qrglow", (0.015, 0.015, 0.02), 0.4, emit=(0.1, 1.0, 0.5), strength=0.0)
    rot = face.to_track_quat("Z", "Y").to_euler()
    bpy.ops.mesh.primitive_plane_add(location=c - face * 0.005, rotation=rot); p = bpy.context.object
    p.scale = (size * 0.63, size * 0.63, 1); p.data.materials.append(paper)
    finder = lambda r, k: (r < 7 and k < 7) or (r < 7 and k >= n - 7) or (r >= n - 7 and k < 7)
    for r in range(n):
        for k in range(n):
            if mx[r][k]:
                pos = c + right * (-size / 2 + cell * (k + 0.5)) + up * (size / 2 - cell * (r + 0.5))
                bpy.ops.mesh.primitive_cube_add(location=pos, rotation=rot); o = bpy.context.object
                o.scale = (cell * 0.485, cell * 0.485, 0.005)
                o.data.materials.append(glowm if finder(r, k) else ink)
    s = glowm.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    a, b = int(glow[0] * frames), int(glow[1] * frames)
    lib.key(s, [(1, 0), (a, 0), (b, 9), (min(frames, b + 14), 5)])


def text(anchor, body, size=0.4, color=(1.0, 0.85, 0.2), emit=4.0, lift=0.6):
    face, right, up = _frame(anchor)
    bpy.ops.object.text_add(location=Vector(anchor["pos"]) + face * 0.05 + up * lift,
                            rotation=face.to_track_quat("Z", "Y").to_euler())
    t = bpy.context.object; t.data.body = body; t.data.align_x = "CENTER"; t.data.size = size; t.data.extrude = 0.02
    t.data.materials.append(lib.flat("txt", color, 0.3, emit=color, strength=emit))


PROPS = {"qr": qr, "text": text}
