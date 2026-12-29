"""Radial maps of the front and rear fenders of the reference scan.

Same idea as sample_scan.py with another fan: the half-planes turn around the wheel axle (alpha = 0 forwards,
90 deg up, 180 deg rearwards) and psi sweeps inside each plane from inboard (negative) over the crown to the
outer lip (about +90 deg). Centre of the rays: X_C outboard of the car centre, S_C above the axle.

    blender -b reference.blend --python model/fit/sample_fenders.py -- out.npz
"""
import math
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

out = sys.argv[sys.argv.index("--") + 1:][0]
X_C, S_C = 0.52, 0.34
AXLES = {"front": (-1.2, 0.3215), "rear": (1.2, 0.3215)}
A0, A1, NA = math.radians(-14.0), math.radians(196.0), 700
P0, P1, NP = math.radians(-80.0), math.radians(128.0), 440

scene = bpy.context.scene
objs = sorted([o for o in scene.objects if o.type == "MESH"], key=lambda o: o.name)
names = [o.name for o in objs]
for i, o in enumerate(objs):
    o.data.attributes.new("owner", "INT", "FACE").data.foreach_set("value", [i] * len(o.data.polygons))
bpy.ops.object.select_all(action="DESELECT")
for o in objs:
    o.select_set(True)
bpy.context.view_layer.objects.active = objs[0]
bpy.ops.object.join()
joined = bpy.context.view_layer.objects.active
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
owner = np.empty(len(joined.data.polygons), dtype=np.int32)
joined.data.attributes["owner"].data.foreach_get("value", owner)
bvh = BVHTree.FromObject(joined, bpy.context.evaluated_depsgraph_get())
alpha = np.linspace(A0, A1, NA)
psi = np.linspace(P0, P1, NP)
FAR = 2.0
result = {}
for which, (yw, zw) in AXLES.items():
    rho = np.full((2, NA, NP), np.nan, dtype=np.float32)
    label = np.full((2, NA, NP), -1, dtype=np.int16)
    facing = np.zeros((2, NA, NP), dtype=np.float32)
    for side, sx in enumerate((1.0, -1.0)):
        for i, a in enumerate(alpha):
            es = (0.0, -math.cos(a), math.sin(a))
            c = Vector((sx * X_C, yw + S_C * es[1], zw + S_C * es[2]))
            for j, p in enumerate(psi):
                d = Vector((sx * math.sin(p), es[1] * math.cos(p), es[2] * math.cos(p)))
                hit = bvh.ray_cast(c + d * FAR, -d, FAR)
                if hit[0] is None:
                    continue
                rho[side, i, j] = FAR - hit[3]
                label[side, i, j] = owner[hit[2]]
                facing[side, i, j] = hit[1].dot(d)
    result[which + "_rho"], result[which + "_label"], result[which + "_facing"] = rho, label, facing
    print("FENDER", which, "hits", int(np.isfinite(rho).sum()), flush=True)
np.savez_compressed(out, alpha=alpha, psi=psi, names=np.array(names), x_c=X_C, s_c=S_C,
                    axle_front=np.array(AXLES["front"]), axle_rear=np.array(AXLES["rear"]), **result)
print("SAMPLED", out, flush=True)
