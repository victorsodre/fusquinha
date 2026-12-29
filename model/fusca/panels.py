"""Sheet-metal panels cut out of the fitted body surfaces.

A panel is a region of a FanSurface bounded by outlines given in the chart of that surface. It is meshed in the
chart (regular lines, denser where the surface bends, constrained Delaunay along the outlines), every vertex gets
the exact normal of the spline, and the sheet is closed with a rolled edge, a wall and an inner skin.
"""
from __future__ import annotations

import json
import math
import os

import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

from . import core
from .surface import FanSurface

DATA = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))


def load():
    surfaces = {k: FanSurface(v) for k, v in json.load(open(os.path.join(DATA, "body_surface.json"))).items()}
    outlines = json.load(open(os.path.join(DATA, "outlines.json")))
    return surfaces, outlines


# ----------------------------------------------------------------------------------------------------------------------
# curves in a chart
# ----------------------------------------------------------------------------------------------------------------------
def signed_area(tp):
    x, y = tp[:, 0], tp[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def outside_ccw(tp):
    """Closed loop oriented counter-clockwise as seen from outside the car (the panel is on the left of the travel)."""
    tp = np.asarray(tp, dtype=float)
    return tp if signed_area(tp) < 0 else tp[::-1].copy()


def unknot(tp, max_passes=60):
    """Make a closed chart loop simple: wherever it crosses itself (a swallowtail left by an offset, a spline that
    overshoots in a corner) the small loop is cut away and replaced by the crossing point."""
    tp = np.asarray(tp, dtype=float)
    for _ in range(max_passes):
        n = len(tp)
        a, b = tp, np.roll(tp, -1, axis=0)
        r = b - a
        found = None
        for i in range(n):
            qp = a - a[i]
            rxs = r[i, 0] * r[:, 1] - r[i, 1] * r[:, 0]
            safe = np.where(np.abs(rxs) > 1e-18, rxs, np.nan)
            t = (qp[:, 0] * r[:, 1] - qp[:, 1] * r[:, 0]) / safe
            u = (qp[:, 0] * r[i, 1] - qp[:, 1] * r[i, 0]) / safe
            hit = (t > 1e-9) & (t < 1 - 1e-9) & (u > 1e-9) & (u < 1 - 1e-9)
            hit[[i, (i - 1) % n, (i + 1) % n]] = False
            js = np.where(hit)[0]
            js = js[js > i]
            if len(js):
                j = int(js[0])
                found = (i, j, a[i] + t[j] * r[i])
                break
        if found is None:
            return tp
        i, j, x = found
        inner = j - i                      # points i+1 .. j form one loop, the rest the other
        if inner <= n - inner:
            tp = np.concatenate([tp[:i + 1], [x], tp[j + 1:]])
        else:
            tp = np.concatenate([[x], tp[i + 1:j + 1]])
    return tp


def frames(surface, tp, closed=True, side=1.0):
    """Points, normals and outward binormals (to the right of the travel, in the surface) along a chart curve."""
    P, N = surface.evaluate(tp[:, 0], tp[:, 1], side)
    T = (np.roll(P, -1, axis=0) - np.roll(P, 1, axis=0)) if closed else np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-15
    B = np.cross(T, N)
    B /= np.linalg.norm(B, axis=1, keepdims=True) + 1e-15
    return P, N, B, T


def offset(surface, tp, distance, closed=True):
    """Move a chart curve sideways on the surface: positive = to the right of the travel direction seen from outside
    (outwards for an outside_ccw loop)."""
    if abs(distance) < 1e-9:
        return np.asarray(tp, dtype=float).copy()
    out = np.asarray(tp, dtype=float)
    steps = max(1, int(math.ceil(abs(distance) / 0.006)))
    for _ in range(steps):
        P, N, B, _ = frames(surface, out, closed)
        th, ph = surface.locate(P + B * (distance / steps))
        out = np.stack([th, ph], axis=1)
        if closed:
            out = unknot(out)
    return out


def resample(surface, tp, spacing, closed=True):
    """Points at a constant 3D spacing along a chart curve."""
    P, _ = surface.evaluate(tp[:, 0], tp[:, 1])
    Q = np.concatenate([P, P[:1]]) if closed else P
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))])
    n = max(int(round(s[-1] / spacing)), 8)
    u = np.linspace(0.0, s[-1], n, endpoint=not closed)
    src = np.concatenate([tp, tp[:1]]) if closed else tp
    return np.stack([np.interp(u, s, src[:, 0]), np.interp(u, s, src[:, 1])], axis=1)


def simplify(surface, tp, tolerance=0.00025, max_step=0.030, closed=True):
    """Drop points of a dense chart curve while it stays within `tolerance` metres of the original (in 3D) and no
    segment gets longer than `max_step`. Corners keep their points, straight runs lose most of them."""
    P, _ = surface.evaluate(tp[:, 0], tp[:, 1])
    n = len(P)
    keep = [0]
    i = 0
    limit = n if closed else n - 1
    while i < limit:
        j = i + 1
        best = j
        while j <= limit and j - i < 400:
            a, b = P[i], P[j % n]
            seg = b - a
            length = np.linalg.norm(seg)
            if length > max_step:
                break
            mid = P[i + 1:j] if j <= n else np.concatenate([P[i + 1:], P[:j % n]])
            if len(mid):
                d = np.linalg.norm(np.cross(mid - a, seg), axis=1) / (length + 1e-15)
                if d.max() > tolerance:
                    break
            best = j
            j += 1
        i = best
        if i < limit:
            keep.append(i)
    if not closed:
        keep.append(n - 1)
    return tp[np.array(sorted(set(k % n for k in keep)))]


def inside(points, polygon):
    """Even-odd test for (N, 2) points against a closed polygon (M, 2)."""
    x, y = points[:, 0], points[:, 1]
    res = np.zeros(len(points), dtype=bool)
    xi, yi = polygon[:, 0], polygon[:, 1]
    xj, yj = np.roll(xi, 1), np.roll(yi, 1)
    for k in range(len(polygon)):
        crosses = ((yi[k] > y) != (yj[k] > y)) & (x < (xj[k] - xi[k]) * (y - yi[k]) / (yj[k] - yi[k] + 1e-300) + xi[k])
        res ^= crosses
    return res


# ----------------------------------------------------------------------------------------------------------------------
# meshing a region of a surface
# ----------------------------------------------------------------------------------------------------------------------
def _grid_lines(surface, lo, hi, chord=0.00035, s_min=0.010, s_max=0.050, side=1.0):
    """Chart lines for a region, spaced so that the facets stay within `chord` metres of the true surface."""
    nt, npn = 90, 70
    th = np.linspace(lo[0], hi[0], nt)
    ph = np.linspace(lo[1], hi[1], npn)
    TH, PH = np.meshgrid(th, ph, indexing="ij")
    P, N = surface.evaluate(TH, PH, side)
    lines = []
    for axis, values in ((0, th), (1, ph)):
        dP = np.gradient(P, axis=axis)
        dN = np.gradient(N, axis=axis)
        ds = np.linalg.norm(dP, axis=2) + 1e-12                          # metres per sample
        kappa = np.linalg.norm(dN, axis=2) / ds                          # curvature along this direction
        other = 1 - axis
        k_line = np.percentile(kappa, 92, axis=other)
        metric = np.median(ds, axis=other) / (values[1] - values[0])     # metres per radian
        step_m = np.clip(np.sqrt(8.0 * chord / np.maximum(k_line, 1e-6)), s_min, s_max)
        step = step_m / np.maximum(metric, 1e-6)                         # radians
        out = [values[0]]
        while out[-1] < values[-1]:
            out.append(out[-1] + float(np.interp(out[-1], values, step)))
        out = np.array(out)
        out = values[0] + (out - values[0]) * (values[-1] - values[0]) / (out[-1] - values[0])
        lines.append(out)
    return lines


def mesh_region(surface, outer, holes=(), chord=0.00035, s_min=0.010, s_max=0.050, side=1.0):
    """Triangulate the chart region inside `outer` and outside every loop of `holes`.

    Returns (tp, tris, loops): chart coordinates of the vertices (N, 2), triangles (M, 3) wound counter-clockwise
    seen from outside, and for every boundary loop the vertex indices in order."""
    loops = [np.asarray(outer, dtype=float)] + [np.asarray(h, dtype=float) for h in holes]
    lo = loops[0].min(axis=0)
    hi = loops[0].max(axis=0)
    g_th, g_ph = _grid_lines(surface, lo, hi, chord, s_min, s_max, side)
    # an isotropic working plane: scale each chart axis by its typical metres per radian
    mid = (lo + hi) / 2
    eps = 1e-4
    p0, _ = surface.evaluate(np.array([mid[0], mid[0] + eps, mid[0]]), np.array([mid[1], mid[1], mid[1] + eps]), side)
    scale = np.array([np.linalg.norm(p0[1] - p0[0]) / eps, np.linalg.norm(p0[2] - p0[0]) / eps])
    G = np.stack(np.meshgrid(g_th, g_ph, indexing="ij"), axis=-1).reshape(-1, 2)
    keep = inside(G, loops[0])
    for h in loops[1:]:
        keep &= ~inside(G, h)
    G = G[keep]
    border = np.concatenate(loops)
    # drop grid points that sit almost on an outline (they would make sliver triangles)
    step_th = np.interp(G[:, 0], g_th[:-1], np.diff(g_th)) * scale[0]
    step_ph = np.interp(G[:, 1], g_ph[:-1], np.diff(g_ph)) * scale[1]
    clear = 0.42 * np.minimum(step_th, step_ph)
    Gs, Bs = G * scale, border * scale
    near = np.zeros(len(G), dtype=bool)
    for start in range(0, len(G), 2000):
        chunk = Gs[start:start + 2000]
        dist = np.sqrt(((chunk[:, None, :] - Bs[None, :, :]) ** 2).sum(axis=2)).min(axis=1)
        near[start:start + 2000] = dist < clear[start:start + 2000]
    G = G[~near]
    verts = [border, G]
    all_tp = np.concatenate(verts)
    edges = []
    base = 0
    loop_index = []
    for lp in loops:
        n = len(lp)
        edges += [(base + i, base + (i + 1) % n) for i in range(n)]
        loop_index.append(np.arange(base, base + n))
        base += n
    vs = [Vector((float(p[0] * scale[0]), float(p[1] * scale[1]))) for p in all_tp]
    out_v, _, out_f, orig_v, _, _ = delaunay_2d_cdt(vs, edges, [], 0, 1e-7)
    out_v = np.array([(v.x, v.y) for v in out_v])
    tp = out_v / scale
    tris = np.array([f for f in out_f if len(f) == 3], dtype=int)
    cen = tp[tris].mean(axis=1)
    ok = inside(cen, loops[0])
    for h in loops[1:]:
        ok &= ~inside(cen, h)
    tris = tris[ok]
    # wind every triangle counter-clockwise seen from outside
    P, N = surface.evaluate(tp[:, 0], tp[:, 1], side)
    fn = np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]])
    flip = (fn * N[tris[:, 0]]).sum(axis=1) < 0
    tris[flip] = tris[flip][:, ::-1]
    # the output of the triangulator keeps the input order for the first vertices, but be safe: map by position
    remap = {}
    for new, olds in enumerate(orig_v):
        for o in olds:
            remap[o] = new
    loop_index = [np.array([remap[i] for i in li]) for li in loop_index]
    used = np.zeros(len(tp), dtype=bool)
    used[tris.ravel()] = True
    renum = np.cumsum(used) - 1
    return tp[used], renum[tris], [renum[li[used[li]]] for li in loop_index]


def boundary_edges(tris):
    """Directed boundary edges (as they run in their triangle) grouped into closed loops of vertex indices."""
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    key = {(int(a), int(b)) for a, b in e}
    nxt = {}
    for a, b in key:
        if (b, a) not in key:
            nxt[a] = b
    loops = []
    seen = set()
    for start in list(nxt):
        if start in seen:
            continue
        loop = [start]
        seen.add(start)
        cur = nxt[start]
        while cur != start and cur in nxt and cur not in seen:
            loop.append(cur)
            seen.add(cur)
            cur = nxt[cur]
        loops.append(np.array(loop))
    return loops


def sheet(name, surface, outer, holes=(), thickness=0.012, hem=0.0025, side=1.0, material=None, inner_material=None,
          depth=0.0, chord=0.00035, s_min=0.010, s_max=0.050, inner=True, hem_holes=None):
    """A panel of sheet metal: the outer skin on the surface (or `depth` metres under it), a rolled edge of radius
    `hem` all around and around every hole, a wall and, when `inner` is set, the inner skin `thickness` below.

    side = +1 builds it where the chart is defined (left half or across the centre plane), -1 its mirror image.
    Returns the mesh object."""
    tp, tris, _ = mesh_region(surface, outer, holes, chord, s_min, s_max)
    P, N = surface.evaluate(tp[:, 0], tp[:, 1], 1.0, -depth)
    n0 = len(P)
    V = [P]
    NR = [N]
    faces = [tris]
    mats = [np.zeros(len(tris), dtype=int)]
    # rolled edge: for every boundary vertex, two arc steps, the wall bottom and the inner-skin vertex
    loops = boundary_edges(tris)
    off = n0
    inner_edge = {}
    for loop in loops:
        m = len(loop)
        Pb, Nb = P[loop], N[loop]
        T = np.roll(Pb, -1, axis=0) - np.roll(Pb, 1, axis=0)
        T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-15
        B = np.cross(T, Nb)
        B /= np.linalg.norm(B, axis=1, keepdims=True) + 1e-15
        c45 = math.sqrt(0.5)
        ring1 = Pb + B * hem * c45 - Nb * hem * (1 - c45)
        ring2 = Pb + B * hem - Nb * hem
        ring3 = Pb + B * hem - Nb * thickness
        ring4 = Pb - Nb * thickness
        n1 = (Nb + B) / math.sqrt(2.0)
        nb3 = (B - Nb) / math.sqrt(2.0)
        V += [ring1, ring2, ring3, ring4]
        NR += [n1, B, nb3, -Nb]
        idx = [loop, off + np.arange(m), off + m + np.arange(m), off + 2 * m + np.arange(m), off + 3 * m + np.arange(m)]
        for a, b in zip(idx[:-1], idx[1:]):
            a2, b2 = np.roll(a, -1), np.roll(b, -1)
            # boundary runs with the panel on its left: the strip hangs on the right, so (a, b, b2), (a, b2, a2)
            faces.append(np.concatenate([np.stack([a, b, b2], axis=1), np.stack([a, b2, a2], axis=1)]))
            mats.append(np.zeros(2 * m, dtype=int))
        for k, v in enumerate(loop):
            inner_edge[int(v)] = off + 3 * m + k
        off += 4 * m
    if inner:
        Pi, _ = surface.evaluate(tp[:, 0], tp[:, 1], 1.0, -depth - thickness)
        remap = np.arange(off, off + n0)
        for v, e in inner_edge.items():
            remap[v] = e
        V.append(Pi)
        NR.append(-N)
        faces.append(remap[tris][:, ::-1])
        mats.append(np.ones(len(tris), dtype=int))
    V = np.concatenate(V)
    NR = np.concatenate(NR)
    F = np.concatenate(faces)
    M = np.concatenate(mats)
    if side < 0:
        V = V * [-1.0, 1.0, 1.0]
        NR = NR * [-1.0, 1.0, 1.0]
        F = F[:, ::-1]
    used = np.zeros(len(V), dtype=bool)
    used[F.ravel()] = True
    renum = np.cumsum(used) - 1
    obj = core.mesh_object(name, V[used], renum[F].tolist(), material, True, None, NR[used])
    if inner_material is not None and inner:
        obj.data.materials.append(inner_material)
        obj.data.polygons.foreach_set("material_index", M.astype(np.int32))
        obj.data.update()
    return obj


def skin(name, surface, outer, holes=(), side=1.0, material=None, depth=0.0, chord=0.00035, s_min=0.010, s_max=0.050, flip=False):
    """A single-sided skin on the surface (liners, glass faces): no edge, no thickness."""
    tp, tris, _ = mesh_region(surface, outer, holes, chord, s_min, s_max)
    P, N = surface.evaluate(tp[:, 0], tp[:, 1], 1.0, -depth)
    if flip:
        tris, N = tris[:, ::-1], -N
    if side < 0:
        P, N, tris = P * [-1.0, 1.0, 1.0], N * [-1.0, 1.0, 1.0], tris[:, ::-1]
    return core.mesh_object(name, P, tris.tolist(), material, True, None, N)


def ribbon(name, surface, tp, profile, closed=True, side=1.0, material=None, depth=0.0, cap=True, sharp_angle=40.0):
    """Sweep a 2D profile along a chart curve, riding on the surface.

    profile: (M, 2) closed outline in the local frame (across, up): `across` grows to the right of the travel seen
    from outside, `up` along the surface normal. Used for rubber seals, bright mouldings, welting and gutters."""
    P, N, B, _ = frames(surface, np.asarray(tp, dtype=float), closed)
    P = P - N * depth
    profile = np.asarray(profile, dtype=float)
    m = len(profile)
    V = (P[:, None, :] + B[:, None, :] * profile[None, :, 0, None] + N[:, None, :] * profile[None, :, 1, None]).reshape(-1, 3)
    n = len(P)
    faces = []
    for i in range(n if closed else n - 1):
        i2 = (i + 1) % n
        for j in range(m):
            j2 = (j + 1) % m
            faces.append((i * m + j, i * m + j2, i2 * m + j2, i2 * m + j))
    if cap and not closed:
        faces.append(tuple(range(m)))
        faces.append(tuple((n - 1) * m + j for j in range(m - 1, -1, -1)))
    if side < 0:
        V = V * [-1.0, 1.0, 1.0]
        faces = [f[::-1] for f in faces]
    obj = core.mesh_object(name, V, faces, material, True, sharp_angle)
    core.recalc_outside(obj)
    core.shade(obj, True, sharp_angle)
    return obj


def chart_from_side_view(surface, yz, phi_guess=math.radians(80.0)):
    """Chart coordinates of the surface points that project onto the given (y, z) positions in the side view."""
    yz = np.asarray(yz, dtype=float)
    rel = yz - surface.pivot[1:]
    theta = np.arctan2(rel[:, 1], -rel[:, 0])
    radius = np.hypot(rel[:, 0], rel[:, 1])
    rc = surface._rc(theta)
    phi = np.full(len(yz), phi_guess) if np.isscalar(phi_guess) else np.asarray(phi_guess, dtype=float).copy()
    for _ in range(40):
        rho, _, rho_p = surface.rho(theta, phi, derivs=True)
        f = rc + rho * np.cos(phi) - radius
        df = rho_p * np.cos(phi) - rho * np.sin(phi)
        phi = np.clip(phi - f / np.where(np.abs(df) > 1e-9, df, 1e-9), math.radians(5.0), surface.phi_max - 1e-3)
    return np.stack([theta, phi], axis=1)
