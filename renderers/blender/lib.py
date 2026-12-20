"""Shared Blender helpers for the 3D scene kits: materials, primitives, CC0 models, lights, camera moves, look.

Runs inside Blender's Python (bpy). Units are metres; +Z is up. Every kit builds a world and returns named
anchors (points the script's shots can point the camera at), so the scriptwriter picks a place, not coordinates.
"""
from __future__ import annotations

import math
import os
from pathlib import Path

import bpy
from mathutils import Vector

ASSETS = Path(os.environ.get("ODD_3D_ASSETS", Path(__file__).resolve().parents[2] / "data" / "cache" / "3d"))


def reset(width: int, height: int, scale: int, fps: int, frames: int, samples: int, device: str) -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces, sc.cycles.glossy_bounces, sc.cycles.volume_bounces = 6, 3, 0
    sc.cycles.caustics_reflective = sc.cycles.caustics_refractive = False
    sc.cycles.device = "CPU"
    if device in ("OPTIX", "CUDA"):
        prefs = bpy.context.preferences.addons["cycles"].preferences
        try:
            prefs.compute_device_type = device
            prefs.get_devices()
            found = [d for d in prefs.devices if d.type == device]
            for d in prefs.devices:
                d.use = d.type == device
            if not found:
                raise RuntimeError(f"no {device} device")
            sc.cycles.device = "GPU"
            # keep the GPU busy: denoise on it too
            try:
                sc.cycles.denoiser = "OPTIX" if device == "OPTIX" else "OPENIMAGEDENOISE"
                sc.cycles.denoising_use_gpu = True
            except Exception:
                pass
        except Exception as e:  # no GPU: fall back to CPU, say so in the log
            print("GPU unavailable, using CPU:", e)
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = width, height, scale
    sc.render.fps = fps
    sc.frame_start, sc.frame_end = 1, frames
    sc.render.use_persistent_data = True  # don't rebuild the scene every frame
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.5
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    return sc


def img(path: Path, data: bool = False):
    i = bpy.data.images.load(str(path), check_existing=True)
    if data:
        i.colorspace_settings.name = "Non-Color"
    return i


def flat(name, color, rough=0.5, metal=0.0, emit=None, strength=0.0, transmission=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if transmission:
        b.inputs["Transmission Weight"].default_value = transmission
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


def pbr(name, tex, scale=1.0, rough_mul=1.0, wet=False, tint=(1, 1, 1)):
    """Poly Haven or ambientCG texture set (diff/rough/nor). wet=True adds mirror-like puddles from a noise mask."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    b = N["Principled BSDF"]
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    L.new(tc.outputs["UV"], mp.inputs["Vector"])

    def tex_node(kind, data=False):
        t = N.new("ShaderNodeTexImage")
        t.image = img(ASSETS / "tex" / f"{tex}_{kind}.jpg", data)
        L.new(mp.outputs[0], t.inputs[0])
        return t
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1
    L.new(tex_node("diff").outputs[0], mix.inputs[6]); mix.inputs[7].default_value = (*tint, 1)
    L.new(mix.outputs[2], b.inputs["Base Color"])
    mul = N.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = rough_mul
    L.new(tex_node("rough", True).outputs[0], mul.inputs[0])
    rough = mul.outputs[0]
    if wet:
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.35; nz.inputs["Detail"].default_value = 6
        L.new(tc.outputs["Object"], nz.inputs["Vector"])
        ramp = N.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.48, 0.55
        L.new(nz.outputs[0], ramp.inputs[0])
        mr = N.new("ShaderNodeMix"); mr.data_type = "FLOAT"
        L.new(ramp.outputs[0], mr.inputs["Factor"]); L.new(rough, mr.inputs[2]); mr.inputs[3].default_value = 0.02
        rough = mr.outputs[0]
    L.new(rough, b.inputs["Roughness"])
    nm = N.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.6
    L.new(tex_node("nor", True).outputs[0], nm.inputs["Color"]); L.new(nm.outputs[0], b.inputs["Normal"])
    return m


def cube(name, loc, size, m, uv=None):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = bpy.context.object; o.name = name
    o.scale = (size[0] / 2, size[1] / 2, size[2] / 2)
    bpy.ops.object.transform_apply(scale=True)
    if uv:  # world-scale UVs so textures keep their size on any box
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.uv.cube_project(cube_size=uv); bpy.ops.object.mode_set(mode="OBJECT")
    o.data.materials.append(m)
    return o


def plane(name, loc, size, m, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_plane_add(location=loc, rotation=rot)
    o = bpy.context.object; o.name = name
    o.scale = (size[0] / 2, size[1] / 2, 1)
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(m)
    return o


def model(name, loc, rot_z=0.0, scale=1.0):
    """Import a Poly Haven glTF model (fetched by assets.py) under one empty, placed and turned."""
    sc = bpy.context.scene
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(ASSETS / "models" / name / f"{name}.gltf"))
    root = bpy.data.objects.new(name + "_root", None); sc.collection.objects.link(root)
    for o in bpy.data.objects:
        if o not in before and o.parent is None and o is not root:
            o.parent = root
    root.location, root.rotation_euler, root.scale = loc, (0, 0, math.radians(rot_z)), (scale,) * 3
    return root


def kenney(pack, name, loc, rot_z=0.0, scale=1.0):
    """Import a Kenney CC0 model (fetched by assets.py) under one empty, placed and turned."""
    return _glb(ASSETS / "kenney" / pack / f"{name}.glb", name, loc, rot_z, scale)


def pack_model(pack, name, loc, rot_z=0.0, scale=1.0):
    """Import a model from a CC0 zip pack in packs.json (Quaternius, KayKit, ...), e.g. ("quaternius/ultimate-nature", "Tree_1")."""
    d = ASSETS / "packs" / pack
    path = d / f"{name}.glb" if (d / f"{name}.glb").exists() else d / f"{name}.gltf"
    return _glb(path, name, loc, rot_z, scale)


def _glb(path, name, loc, rot_z, scale):
    sc = bpy.context.scene
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    root = bpy.data.objects.new(f"{name}_root", None); sc.collection.objects.link(root)
    for o in bpy.data.objects:
        if o not in before and o.parent is None and o is not root:
            o.parent = root
    root.location, root.rotation_euler, root.scale = loc, (0, 0, math.radians(rot_z)), (scale,) * 3
    return root


def light(kind, loc, energy, color, size=0.3, aim=None, cone=None):
    d = bpy.data.lights.new(f"{kind}{len(bpy.data.lights)}", kind)
    d.energy, d.color = energy, color
    if kind in ("POINT", "SPOT"):
        d.shadow_soft_size = size
    if kind == "AREA":
        d.size = size
    if cone:
        d.spot_size, d.spot_blend = math.radians(cone), 0.6
    o = bpy.data.objects.new(d.name, d); o.location = loc
    bpy.context.scene.collection.objects.link(o)
    o.visible_camera = False
    o.visible_glossy = False
    if aim:
        o.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def night_sky(hdri: str, strength=0.45, seen=(0.012, 0.02, 0.05)):
    """HDRI lights the scene; the camera sees a plain dark sky so the HDRI's own buildings never show."""
    w = bpy.data.worlds.new("w"); bpy.context.scene.world = w; w.use_nodes = True
    N, L = w.node_tree.nodes, w.node_tree.links
    env = N.new("ShaderNodeTexEnvironment"); env.image = img(ASSETS / "hdri" / f"{hdri}.hdr")
    L.new(env.outputs[0], N["Background"].inputs["Color"]); N["Background"].inputs["Strength"].default_value = strength
    lp = N.new("ShaderNodeLightPath"); bg = N.new("ShaderNodeBackground"); bg.inputs["Color"].default_value = (*seen, 1)
    mx = N.new("ShaderNodeMixShader")
    L.new(lp.outputs["Is Camera Ray"], mx.inputs[0]); L.new(N["Background"].outputs[0], mx.inputs[1])
    L.new(bg.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], N["World Output"].inputs["Surface"])


def fog(center, size, density=0.012, color=(0.6, 0.7, 0.9)):
    bpy.ops.mesh.primitive_cube_add(location=center)
    o = bpy.context.object; o.name = "fog"; o.scale = (size[0] / 2, size[1] / 2, size[2] / 2)
    m = bpy.data.materials.new("fog"); m.use_nodes = True; N = m.node_tree.nodes
    N.remove(N["Principled BSDF"]); v = N.new("ShaderNodeVolumePrincipled")
    v.inputs["Density"].default_value = density; v.inputs["Color"].default_value = (*color, 1)
    m.node_tree.links.new(v.outputs[0], N["Material Output"].inputs["Volume"]); o.data.materials.append(m)


def rain(area_min, area_max, frames, count=700, seed=4, band=9.0, speed=0.32):
    """All drops in one mesh that falls as one object: cheap to update per frame.
    The column is tall enough that the band from the ground to `band` metres stays full."""
    import random
    import bmesh
    rnd = random.Random(seed)
    m = flat("rain", (0.7, 0.8, 1.0), 0.1, emit=(0.6, 0.75, 1.0), strength=0.35)
    fall = speed * (frames - 1)
    n = min(int(count * (band + fall) / band), 4000)
    bm = bmesh.new()
    tilt = math.radians(8)
    for _ in range(n):
        x, y = rnd.uniform(area_min[0], area_max[0]), rnd.uniform(area_min[1], area_max[1])
        z = rnd.uniform(0, band + fall)
        res = bmesh.ops.create_cone(bm, cap_ends=False, segments=4, radius1=0.003, radius2=0.003, depth=0.35)
        bmesh.ops.rotate(bm, verts=res["verts"], cent=(0, 0, 0), matrix=__import__("mathutils").Matrix.Rotation(tilt, 3, "X"))
        bmesh.ops.translate(bm, verts=res["verts"], vec=(x, y, z))
    me = bpy.data.meshes.new("rain"); bm.to_mesh(me); bm.free()
    me.materials.append(m)
    ob = bpy.data.objects.new("rain", me); bpy.context.scene.collection.objects.link(ob)
    for f, z in ((1, 0.0), (frames, -fall)):
        ob.location = (0, 0, z); ob.keyframe_insert("location", frame=f)
    linear(ob)


def linear(obj):
    ad = obj.animation_data
    if not (ad and ad.action):
        return
    curves = getattr(ad.action, "fcurves", None)
    if curves is None:  # Blender 5 layered actions
        curves = [fc for layer in ad.action.layers for strip in layer.strips for bag in strip.channelbags for fc in bag.fcurves]
    for fc in curves:
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"


def camera(path, fstop=2.0):
    """path: [{f, pos, look, lens}] keyframes. A tracked camera with depth of field focused on what it looks at."""
    sc = bpy.context.scene
    cd = bpy.data.cameras.new("cam"); cd.dof.use_dof = True; cd.dof.aperture_fstop = fstop
    cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
    tgt = bpy.data.objects.new("look", None); sc.collection.objects.link(tgt); cd.dof.focus_object = tgt
    tc = cam.constraints.new("TRACK_TO"); tc.target = tgt; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
    for k in path:
        cam.location = k["pos"]; cam.keyframe_insert("location", frame=k["f"])
        tgt.location = k["look"]; tgt.keyframe_insert("location", frame=k["f"])
        cd.lens = k.get("lens", 28); cd.keyframe_insert("lens", frame=k["f"])
    return cam


def bloom(threshold=0.9, strength=0.6, size=0.7, grade=True):
    sc = bpy.context.scene
    tree = bpy.data.node_groups.new("comp", "CompositorNodeTree")
    sc.compositing_node_group = tree
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = tree.nodes.new("CompositorNodeRLayers"); out = tree.nodes.new("NodeGroupOutput")
    gl = tree.nodes.new("CompositorNodeGlare"); gl.inputs["Type"].default_value = "Bloom"
    for k, v in (("Threshold", threshold), ("Strength", strength), ("Size", size)):
        gl.inputs[k].default_value = v
    tree.links.new(rl.outputs["Image"], gl.inputs["Image"])
    last = gl.outputs[0]
    if grade:  # night look: blue-teal shadows, warm orange highlights
        cb = tree.nodes.new("CompositorNodeColorBalance")
        rgba = [i for i in cb.inputs if i.type == "RGBA"]  # Image, Lift, Gamma, Gain, ...
        rgba[1].default_value = (0.95, 0.98, 1.06, 1)
        rgba[2].default_value = (0.97, 1.0, 1.05, 1)
        rgba[3].default_value = (1.1, 1.0, 0.9, 1)
        tree.links.new(last, cb.inputs[0]); last = cb.outputs[0]
    tree.links.new(last, out.inputs[0])


def key(socket, frames_values):
    for f, v in frames_values:
        socket.default_value = v
        socket.keyframe_insert("default_value", frame=f)
