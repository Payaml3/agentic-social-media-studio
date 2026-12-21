"""Render a still of MPFB people in the films' house look, to see them before a film uses them (the founder 2026-12-21).

    Blender -b --python-exit-code 1 -P renderers/blender/mpfb_preview.py -- out.png

Two people (a woman in her 20s, a man in his 40s) in a dark room, a warm key light, a cool rim light behind
them and a soft fill: how people.py looks under the brief's lighting, not a polished portrait.
"""
import math
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import people  # noqa: E402

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "/tmp/mpfb-preview.png"
if not people.available():
    print("mpfb_preview: MPFB or its assets are not installed")
    sys.exit(1)

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = 128
sc.cycles.use_denoising = True
try:  # the Mac's GPU
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = True
    sc.cycles.device = "GPU"
except Exception as err:  # noqa: BLE001
    print("mpfb_preview: CPU render:", err)
sc.render.resolution_x, sc.render.resolution_y = 1080, 1350
sc.view_settings.view_transform = "AgX"
try:
    sc.view_settings.look = "AgX - Medium High Contrast"
except Exception:  # noqa: BLE001
    pass

a = people.build(sex="female", age=24, skin="young_african_female", hair="bob02",
                 clothes=["female_casualsuit01"], location=(-0.42, 0, 0), facing=12, name="ana")
b = people.build(sex="male", age=45, skin="middleage_caucasian_male", hair="short02",
                 clothes=["male_casualsuit01"], location=(0.42, 0.15, 0), facing=-12, name="sam")

# A dim room: dark floor and back wall
bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
floor = bpy.context.object
mat = bpy.data.materials.new("floor"); mat.use_nodes = True
mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.05, 0.05, 0.06, 1)
mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.35
floor.data.materials.append(mat)
bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 3, 5), rotation=(math.radians(90), 0, 0))
bpy.context.object.data.materials.append(mat)
world = bpy.data.worlds.new("w"); sc.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.01, 0.015, 0.03, 1)


def area(name, loc, energy, color, size, aim=(0, 0, 1.3)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    lamp = bpy.context.object
    lamp.name, lamp.data.energy, lamp.data.color, lamp.data.size = name, energy, color, size
    direction = Vector(aim) - Vector(loc)
    lamp.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


area("key", (-2.2, -2.4, 2.4), 420, (1.0, 0.72, 0.45), 1.2)       # warm key, house orange
area("rim", (1.6, 2.2, 2.6), 650, (0.45, 0.65, 1.0), 0.8)         # cool rim from behind: hair and shoulders
area("fill", (2.5, -2.5, 1.2), 60, (0.6, 0.7, 1.0), 2.5)          # soft fill, keeps the dark side readable

bpy.ops.object.camera_add(location=(0, -3.6, 1.35))
cam = bpy.context.object
cam.rotation_euler = (Vector((0, 0, 1.15)) - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 50
cam.data.dof.use_dof = True
cam.data.dof.focus_distance = 3.6
cam.data.dof.aperture_fstop = 2.8
sc.camera = cam

sc.render.filepath = out
bpy.ops.render.render(write_still=True)
print(f"mpfb_preview: wrote {out}")
