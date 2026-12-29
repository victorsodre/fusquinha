"""Build the whole car: every module, one mesh per part, GLB + parts manifest + check pictures.

    blender -b --factory-startup --python-exit-code 1 --python model/build.py -- [options]

    --out DIR        where everything goes (default model/out/build)
    --modules a,b    modules to build (default: body,wheels,trim,chassis,engine,interior)
    --views a,b      named views for the check pictures (default fl,rr,left; "none" skips them)
    --cam LIST       extra cameras px,py,pz,tx,ty,tz,lens separated by "_"
    --samples N      Cycles samples (default 96)
    --size WxH       picture size (default 1800x1100)
    --explode F      also render the car taken apart by this factor
    --no-export      skip the GLB and the manifest (pictures only)
    --hide a,b       parts (ids, or group names) left out of the pictures
"""
import importlib
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from fusca import core, materials, studio  # noqa: E402

DEFAULT_MODULES = "body,wheels,trim,chassis,engine,interior"


# Pieces that move together in the web app: every member turns about the pivot and axis of the piece named by the key.
RIG = {
    "door_left": ["door_left", "door_glass_left", "vent_window_left", "door_window_channel_left", "molding_door_left", "door_handle_left",
                  "door_mirror_left", "door_card_left"],
    "wheel_front_left": ["tyre_front_left", "wheel_front_left", "hubcap_front_left", "brake_drum_front_left"],
    "wheel_front_right": ["tyre_front_right", "wheel_front_right", "hubcap_front_right", "brake_drum_front_right"],
    "wheel_rear_left": ["tyre_rear_left", "wheel_rear_left", "hubcap_rear_left", "brake_drum_rear_left"],
    "wheel_rear_right": ["tyre_rear_right", "wheel_rear_right", "hubcap_rear_right", "brake_drum_rear_right"],
    "steering_knuckle_left": ["steering_knuckle_left", "brake_plate_front_left"],
    "steering_knuckle_right": ["steering_knuckle_right", "brake_plate_front_right"],
}
RIG_OF = {member: key for key, members in RIG.items() for member in members}


def gltf(v):
    """Blender (x left, -y front, z up) -> glTF (x left, y up, z front)."""
    return [round(float(v[0]), 5), round(float(v[2]), 5), round(float(-v[1]), 5)]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    opts = {"out": os.path.join(HERE, "out", "build"), "modules": DEFAULT_MODULES, "views": "fl,rr,left", "cam": "", "samples": "96",
            "size": "1800x1100", "explode": "0", "hide": ""}
    export = True
    i = 0
    while i < len(argv):
        if argv[i] == "--no-export":
            export = False
            i += 1
            continue
        opts[argv[i].lstrip("-")] = argv[i + 1]
        i += 2
    out = os.path.abspath(opts["out"])
    os.makedirs(out, exist_ok=True)

    core.reset_scene()
    materials.reset()
    reg = core.Registry()
    for name in opts["modules"].split(","):
        before = len(reg)
        importlib.import_module(f"fusca.{name}").build(reg)
        print(f"MODULE {name}: {len(reg) - before} parts", flush=True)

    # one object per part, named by its id, with its origin on the pivot
    entries = []
    total = 0
    for part in reg:
        obj = core.join(part.id, part.objects)
        lo, hi = core.bounds(obj)
        center = (lo + hi) / 2
        pivot = np.array(part.pivot if part.pivot is not None else center, dtype=float)
        obj.data.transform(Matrix.Translation(Vector(-pivot)))
        obj.location = Vector(pivot)
        tris = core.triangle_count(obj)
        total += tris
        g_lo, g_hi = gltf(lo), gltf(hi)
        entry = {
            "id": part.id, "group": part.group, "label": part.label_pt, "labelEn": part.label_en,
            "info": part.info_pt, "infoEn": part.info_en, "faces": tris,
            "min": [min(a, b) for a, b in zip(g_lo, g_hi)], "max": [max(a, b) for a, b in zip(g_lo, g_hi)],
            "center": gltf(center), "pivot": gltf(pivot),
            "axis": None if part.axis is None else gltf(np.array(part.axis, dtype=float) / np.linalg.norm(part.axis)),
        }
        if part.id in RIG_OF:
            entry["rig"] = RIG_OF[part.id]
        entries.append(entry)
        part.objects = [obj]
    bpy.context.view_layer.update()
    by_group = {}
    for e in entries:
        by_group.setdefault(e["group"], [0, 0])
        by_group[e["group"]][0] += 1
        by_group[e["group"]][1] += e["faces"]
    for g, (n, t) in by_group.items():
        print(f"GROUP {g:11s} {n:4d} parts {t:8d} triangles")
    print(f"TOTAL {len(entries)} parts, {total} triangles", flush=True)

    if export:
        bpy.ops.object.select_all(action="DESELECT")
        for part in reg:
            part.objects[0].select_set(True)
        glb = os.path.join(out, "fusca-raw.glb")
        bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
                                  export_normals=True, export_tangents=False, export_cameras=False, export_lights=False,
                                  export_extras=False, export_animations=False)
        json.dump({"objects": entries}, open(os.path.join(out, "parts.json"), "w"), ensure_ascii=False, indent=1)
        print("EXPORTED", glb, os.path.getsize(glb), "bytes", flush=True)

    width, height = (int(v) for v in opts["size"].split("x"))
    studio.setup(int(opts["samples"]), width, height)
    studio.world()
    studio.floor()
    studio.key_light()
    hidden = set(h for h in opts["hide"].split(",") if h)
    for part in reg:
        if part.id in hidden or part.group in hidden:
            part.objects[0].hide_render = True
    subject = [p.objects[0] for p in reg if not p.objects[0].hide_render]
    bounds = studio.subject_bounds(subject)
    ground = next(o for o in bpy.context.scene.objects if o.name == "studio_floor")
    studio.shots(out, "fusca", [v for v in opts["views"].split(",") if v and v != "none"], subject, bounds=bounds)
    for k, spec in enumerate(c for c in opts["cam"].split("_") if c):
        v = [float(x) for x in spec.split(",")]
        studio.look(v[0:3], v[3:6], v[6] if len(v) > 6 else 50.0)
        ground.hide_render = v[2] < 0.0                 # a camera under the car looks up through the floor
        studio.render(os.path.join(out, f"fusca-cam{k + 1}.png"))
        ground.hide_render = False
    explode = float(opts["explode"])
    if explode:
        for part in reg:
            o = part.objects[0]
            lo, hi = core.bounds(o)
            c = (lo + hi) / 2
            o.location = o.location + Vector((c[0] * 1.1 * explode, c[1] * 0.7 * explode, max(c[2] - 0.3, 0.0) * 1.1 * explode))
        bpy.context.view_layer.update()
        studio.shots(out, "fusca-aberto", ["fl", "rr"], subject)
    print("BUILD_DONE", flush=True)


main()
