"""Step 1 of the body fit: read the outer skin of the reference scan as radial maps.

The body is described in a fan of half-planes that turn around a transverse axis below the car (the side
silhouette of a Beetle is close to a circle, so these planes cut the body at right angles to its centre line).
In every plane rays leave an inner centre point C(theta) at an angle phi (0 = up the centre line, 90 deg = sideways);
the first surface they meet, coming from outside, gives rho(theta, phi). Left and right sides are both sampled.

    blender -b reference.blend --python model/fit/sample_scan.py -- out.npz

Needs the reference scan (not in the repository); the fitted result lives in model/data/.
"""
import math
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

out = sys.argv[sys.argv.index("--") + 1:][0]
BODY = ("body_shell", "hood_front", "door_left", "door_right")
PIVOT_Y, PIVOT_Z = 0.07, -0.84
TH0, TH1, NTH = math.radians(30.0), math.radians(152.0), 1220
PH0, PH1, NPH = 0.0, math.radians(168.0), 560

scene = bpy.context.scene
objs = sorted([o for o in scene.objects if o.type == "MESH"], key=lambda o: o.name)
names = [o.name for o in objs]
for i, o in enumerate(objs):
    attr = o.data.attributes.new("owner", "INT", "FACE")
    attr.data.foreach_set("value", [i] * len(o.data.polygons))
bpy.ops.object.select_all(action="DESELECT")
for o in objs:
    o.select_set(True)
bpy.context.view_layer.objects.active = objs[0]
bpy.ops.object.join()
joined = bpy.context.view_layer.objects.active
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
owner = np.empty(len(joined.data.polygons), dtype=np.int32)
joined.data.attributes["owner"].data.foreach_get("value", owner)
print("JOINED", len(joined.data.polygons), "faces", flush=True)
bvh = BVHTree.FromObject(joined, bpy.context.evaluated_depsgraph_get())
is_body = np.array([n in BODY for n in names])

theta = np.linspace(TH0, TH1, NTH)
phi = np.linspace(PH0, PH1, NPH)
er = np.stack([np.zeros(NTH), -np.cos(theta), np.sin(theta)], axis=1)      # radial direction of each plane
pivot = np.array([0.0, PIVOT_Y, PIVOT_Z])

# centre line: outermost crossing of the BODY SKIN along the radial ray at x = 0 (window openings give no value)
r_out = np.full(NTH, np.nan)
for i in range(NTH):
    d = Vector(er[i])
    far = Vector(pivot) + d * 6.0
    best = np.nan
    for dx in (-0.004, 0.0, 0.004):            # three rays: a single one can slip through a seam of the mesh
        hit = bvh.ray_cast(far + Vector((dx, 0.0, 0.0)), -d, 6.0)
        if hit[0] is not None and is_body[owner[hit[2]]] and hit[1].dot(d) > 0.3:
            best = np.nanmax([best, 6.0 - hit[3]])
    r_out[i] = best
valid_skin = ~np.isnan(r_out)
th_a, th_b = theta[valid_skin][0], theta[valid_skin][-1]
print("CENTRE LINE theta range with body skin:", math.degrees(th_a), math.degrees(th_b), flush=True)
# smooth silhouette radius (bridges the windshield and rear window), fitted robustly
t_n = (theta - th_a) / (th_b - th_a) * 2 - 1
w = valid_skin.astype(float)
for _ in range(6):
    coef = np.polynomial.chebyshev.chebfit(t_n[valid_skin], r_out[valid_skin], 10, w=w[valid_skin])
    r_sil = np.polynomial.chebyshev.chebval(t_n, coef)
    res = np.where(valid_skin, r_out - r_sil, 0.0)
    w = np.where(valid_skin, 1.0 / (1.0 + (res / 0.02) ** 2), 0.0)
valid = (theta >= th_a) & (theta <= th_b)
u = np.clip((theta - th_a) / (th_b - th_a), 0.0, 1.0)
depth = 0.10 + 0.60 * np.sin(math.pi * u) ** 1.2          # centre: 10 cm under the skin at the ends, 70 cm amidships
r_c = r_sil - depth
centre = pivot[None] + r_c[:, None] * er
r_in = np.full(NTH, np.nan)

rho = np.full((2, NTH, NPH), np.nan, dtype=np.float32)
label = np.full((2, NTH, NPH), -1, dtype=np.int16)
facing = np.zeros((2, NTH, NPH), dtype=np.float32)
cphi, sphi = np.cos(phi), np.sin(phi)
FAR = 3.5
for side, sx in enumerate((1.0, -1.0)):
    for i in range(NTH):
        if not valid[i]:
            continue
        c = centre[i]
        for j in range(NPH):
            d = Vector((sx * sphi[j], er[i, 1] * cphi[j], er[i, 2] * cphi[j]))
            hit = bvh.ray_cast(Vector(c) + d * FAR, -d, FAR)
            if hit[0] is None:
                continue
            rho[side, i, j] = FAR - hit[3]
            label[side, i, j] = owner[hit[2]]
            facing[side, i, j] = hit[1].dot(d)
    print("SIDE", side, "done", flush=True)

np.savez_compressed(out, rho=rho, label=label, facing=facing, theta=theta, phi=phi, r_c=r_c, r_out=r_out, r_in=r_in,
                    pivot=np.array([PIVOT_Y, PIVOT_Z]), names=np.array(names), is_body=is_body)
print("SAMPLED", out, "hits", int(np.isfinite(rho).sum()), flush=True)
