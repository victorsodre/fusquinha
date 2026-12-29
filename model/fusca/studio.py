"""Studio renders used to check the model while it is being built (Cycles, GPU when there is one)."""
from __future__ import annotations

import math
import os

import bpy
import numpy as np
from mathutils import Vector

from . import core

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_HDR = os.environ.get("FUSCA_HDR") or os.path.normpath(os.path.join(HERE, "..", "..", "public", "lighting", "studio_small_09_2k.hdr"))

# camera directions (from the subject towards the camera), Blender axes: +X left, -Y front, +Z up
VIEWS = {
    "fl": (0.62, -0.74, 0.30),      # front three-quarter, driver side
    "fr": (-0.62, -0.74, 0.30),
    "rl": (0.62, 0.74, 0.32),       # rear three-quarter, driver side
    "rr": (-0.62, 0.74, 0.32),
    "left": (1.0, 0.0, 0.06),
    "right": (-1.0, 0.0, 0.06),
    "front": (0.0, -1.0, 0.08),
    "rear": (0.0, 1.0, 0.08),
    "top": (0.0, -0.02, 1.0),
    "under": (0.45, -0.55, -0.70),
    "high": (0.55, -0.65, 0.75),
}


def setup(samples=64, width=1600, height=1000):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    chosen = "CPU"
    for kind in ("OPTIX", "CUDA", "METAL"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            if any(d.type == kind for d in prefs.devices):
                for d in prefs.devices:
                    d.use = d.type == kind
                chosen = kind
                break
        except Exception:
            continue
    scene.cycles.device = "GPU" if chosen != "CPU" else "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 10
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.transmission_bounces = 10
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"       # close to what the web viewer shows
    scene.view_settings.exposure = -0.35
    return chosen


def world(hdr=None, strength=1.0, rotation=math.radians(20.0), backdrop=(0.80, 0.81, 0.80)):
    """HDR lighting; the camera sees a plain backdrop colour instead of the HDR room."""
    hdr = hdr or DEFAULT_HDR
    w = bpy.data.worlds.new("studio")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    light = nt.nodes.new("ShaderNodeBackground")
    light.inputs["Strength"].default_value = strength
    if hdr and os.path.exists(hdr):
        coord = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Rotation"].default_value[2] = rotation
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(hdr, check_existing=True)
        nt.links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], env.inputs["Vector"])
        nt.links.new(env.outputs["Color"], light.inputs["Color"])
    else:
        light.inputs["Color"].default_value = (0.9, 0.9, 0.9, 1.0)
    back = nt.nodes.new("ShaderNodeBackground")
    back.inputs["Color"].default_value = (*backdrop, 1.0)
    path = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(path.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(light.outputs["Background"], mix.inputs[1])
    nt.links.new(back.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return w


def floor(z=0.0, color=(0.74, 0.75, 0.74), roughness=0.55, size=60.0):
    mat = bpy.data.materials.new("studio_floor")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    h = size / 2
    obj = core.mesh_object("studio_floor", [(-h, -h, z), (h, -h, z), (h, h, z), (-h, h, z)], [(0, 1, 2, 3)], mat, False)
    obj["studio"] = True
    return obj


def key_light(energy=500.0, size=5.0, location=(3.5, -4.5, 5.5)):
    """Large soft box that gives the paint one clean long highlight."""
    data = bpy.data.lights.new("studio_key", "AREA")
    data.energy = energy
    data.size = size
    obj = bpy.data.objects.new("studio_key", data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector((0.0, 0.0, 0.6)) - Vector(location)).to_track_quat("-Z", "Y").to_euler()
    obj["studio"] = True
    return obj


def camera():
    scene = bpy.context.scene
    if scene.camera is None:
        cam = bpy.data.objects.new("studio_cam", bpy.data.cameras.new("studio_cam"))
        scene.collection.objects.link(cam)
        scene.camera = cam
        cam["studio"] = True
    return scene.camera


def look(position, target, lens=70.0):
    cam = camera()
    cam.data.type = "PERSP"
    cam.data.lens = lens
    cam.data.clip_start, cam.data.clip_end = 0.01, 500.0
    cam.location = Vector(position)
    cam.rotation_euler = (Vector(target) - Vector(position)).to_track_quat("-Z", "Y").to_euler()
    return cam


def subject_bounds(objects=None):
    objects = objects or [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.get("studio") and not o.hide_render]
    lo = np.full(3, np.inf)
    hi = np.full(3, -np.inf)
    for o in objects:
        a, b = core.bounds(o)
        lo, hi = np.minimum(lo, a), np.maximum(hi, b)
    return lo, hi


def frame(view="fl", objects=None, lens=70.0, margin=1.12, bounds=None):
    """Point the camera at the objects from a named view (or a direction tuple), fitting them in the picture."""
    lo, hi = bounds if bounds is not None else subject_bounds(objects)
    center = (lo + hi) / 2
    direction = np.asarray(VIEWS[view] if isinstance(view, str) else view, dtype=float)
    direction /= np.linalg.norm(direction)
    scene = bpy.context.scene
    aspect = scene.render.resolution_x / scene.render.resolution_y
    sensor = 36.0
    half_h = math.atan(sensor / 2 / lens)
    half_v = math.atan(sensor / 2 / lens / aspect) if aspect >= 1 else math.atan(sensor / 2 / lens)
    if aspect < 1:
        half_h = math.atan(sensor / 2 / lens * aspect)
    # fit the 8 corners of the box
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) - center
    up = np.array([0.0, 0.0, 1.0]) if abs(direction[2]) < 0.98 else np.array([0.0, 1.0, 0.0])
    right = np.cross(up, direction)
    right /= np.linalg.norm(right)
    cam_up = np.cross(direction, right)
    need = 0.0
    for c in corners:
        depth = c @ direction
        need = max(need, abs(c @ right) / math.tan(half_h) + depth, abs(c @ cam_up) / math.tan(half_v) + depth)
    distance = need * margin
    return look(center + direction * distance, center, lens)


def render(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("RENDER", path, flush=True)
    return path


def shots(out_dir, prefix, views=("fl", "rr", "left", "top"), objects=None, lens=70.0, margin=1.12, bounds=None):
    paths = []
    for view in views:
        frame(view, objects, lens, margin, bounds)
        paths.append(render(os.path.join(out_dir, f"{prefix}-{view}.png")))
    return paths


def ghost(blend_path, alpha=0.18):
    """Bring the reference body shape in as a faint glass shell, to check that parts fit inside it."""
    if not blend_path or not os.path.exists(blend_path):
        print("ghost: reference file not found", blend_path)
        return []
    with bpy.data.libraries.load(blend_path, link=False) as (src, dst):
        dst.objects = list(src.objects)
    mat = bpy.data.materials.new("ghost")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    transparent = nt.nodes.new("ShaderNodeBsdfTransparent")
    diffuse = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (0.35, 0.55, 0.85, 1.0)
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs["Fac"].default_value = alpha
    nt.links.new(transparent.outputs["BSDF"], mix.inputs[1])
    nt.links.new(diffuse.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    objs = []
    for o in dst.objects:
        if o is None or o.type != "MESH":
            continue
        bpy.context.scene.collection.objects.link(o)
        o.data.materials.clear()
        o.data.materials.append(mat)
        o["studio"] = True
        o.visible_shadow = False
        objs.append(o)
    return objs
