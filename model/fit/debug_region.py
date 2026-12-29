"""Diagnostic of the panel meshing: self-crossing outlines and broken boundary loops."""
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from fusca import core, panels, body
core.reset_scene()
shape = body.Shape()
main = shape.main


def crossings(tp):
    """Number of pairs of non-neighbouring segments of a closed polyline that cross."""
    a = tp; b = np.roll(tp, -1, axis=0); n = len(tp); count = 0
    for i in range(n):
        p, r = a[i], b[i] - a[i]
        q, s2 = a, b - a
        rxs = r[0] * s2[:, 1] - r[1] * s2[:, 0]
        qp = q - p
        t = (qp[:, 0] * s2[:, 1] - qp[:, 1] * s2[:, 0]) / np.where(np.abs(rxs) > 1e-18, rxs, np.nan)
        u = (qp[:, 0] * r[1] - qp[:, 1] * r[0]) / np.where(np.abs(rxs) > 1e-18, rxs, np.nan)
        hit = (t > 1e-9) & (t < 1 - 1e-9) & (u > 1e-9) & (u < 1 - 1e-9)
        hit[[i, (i - 1) % n, (i + 1) % n]] = False
        count += int(np.nansum(hit))
    return count // 2


loops = {
    "door_glass": shape.door_glass, "door": shape.door, "door_skin": shape.off(shape.door, -body.GAP),
    "door_window": shape.off(shape.door_glass, 0.010), "windshield": shape.windshield, "windshield_opening": shape.off(shape.windshield, 0.009),
    "quarter_opening": shape.off(shape.quarter_glass, 0.016), "hood_opening": shape.off(shape.hood, -0.022),
}
for name, tp in loops.items():
    P, _ = main.evaluate(tp[:, 0], tp[:, 1])
    seg = np.linalg.norm(np.diff(np.concatenate([P, P[:1]]), axis=0), axis=1)
    print(f"{name:20s} {len(tp):4d} pts, area sign {np.sign(panels.signed_area(tp)):+.0f}, crossings {crossings(tp)}, segment {seg.min()*1000:.2f}..{seg.max()*1000:.1f} mm")
tp, tris, li = panels.mesh_region(main, loops["door_skin"], [loops["door_window"]])
b = panels.boundary_edges(tris)
e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
key = {(int(x), int(y)) for x, y in e}
out_deg = {}
for x, y in key:
    if (y, x) not in key:
        out_deg[x] = out_deg.get(x, 0) + 1
print("door mesh:", len(tp), "verts", len(tris), "tris; boundary loops", [len(x) for x in b], "; vertices with 2+ boundary edges:", sum(1 for v in out_deg.values() if v > 1))
P, _ = main.evaluate(tp[:, 0], tp[:, 1])
el = np.linalg.norm(P[tris[:, [1, 2, 0]]] - P[tris], axis=2)
print("longest triangle edges (m):", np.sort(el.max(axis=1))[-8:].round(3))
