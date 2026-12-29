"""Chassis and running gear of the 1965 VW 1200: platform, fuel tank, battery, torsion-bar front axle with its
steering, transaxle, swing-axle tubes, spring plates and dampers.

Everything is drawn in car coordinates (+X left, -Y front, +Z up, metres) from `datums.py`. Left-hand parts are
built once and mirrored. Sheet metal is drawn 4 mm thick so it reads as a sheet when a part is seen alone, and
the ribs of the floor are really pressed: the rib shows as a ridge on top and as a groove underneath.

Wheels, tyres, drums and brake backing plates live in `wheels.py`; the stub axles and axle tubes here stop at the
backing plates and inside the hollow of the drums.
"""
from __future__ import annotations

import math

import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.geometry import delaunay_2d_cdt

from . import core, datums as D, materials
from .materials import M

materials.PALETTE.setdefault("lead", ("#7B7D81", 0.55, 1.0, {}))        # battery posts and cell links

X, Y, Z = core.X, core.Y, core.Z
SHEET = 0.004                                    # drawn thickness of pressed sheet
FLOOR = D.FLOOR_Z                                # top of the floor sheet
TUNNEL_BOT = D.FLOOR_BOTTOM_Z - 0.002

# ---- front corner, measured from the wheel that wheels.py builds --------------------------------------------------
WX_F, WX_R = D.WHEEL_FRONT_X, D.WHEEL_REAR_X
PLATE_F = WX_F + D.WHEEL_OFFSET - 0.074          # inboard face of the front brake backing plate
PLATE_R = WX_R + D.WHEEL_OFFSET - 0.074          # same at the rear
STUB_TIP = D.WHEEL_OFFSET - 0.016                # how far a shaft may reach past the wheel centre plane (drum web)
KP_X = WX_F - 0.075                              # king pin, at spindle height
TUBE_END = KP_X - 0.1075                         # outer end of the torsion tubes (datum 0.520 is too wide for this wheel)
BEAM_Y = D.AXLE_BEAM_Y
Z_UP, Z_LO = D.AXLE_TUBE_UPPER_Z, D.AXLE_TUBE_LOWER_Z
TUBE_R = D.AXLE_TUBE_DIAMETER / 2
AXLE_Y = D.FRONT_AXLE_Y
KP_AXIS = np.array([-math.tan(D.KINGPIN_INCLINATION), math.tan(D.CASTER), 1.0])
KP_AXIS /= np.linalg.norm(KP_AXIS)               # left side: top leans to the car centre and to the rear
K0 = np.array([KP_X, AXLE_Y, D.WHEEL_Z])         # king pin axis point at spindle height
SHOCK_F_BOT = np.array([KP_X - 0.0125, AXLE_Y - 0.088, Z_LO - 0.013])
SHOCK_F_TOP = np.array([KP_X - 0.0325, AXLE_Y - 0.092, 0.612])
TIE_END = np.array([KP_X - 0.0325, AXLE_Y + 0.125, 0.410])       # steering-arm eye on the knuckle
TIE_Z = 0.436                                    # height of the tie rods

# ---- steering box ---------------------------------------------------------------------------------------------------
BOX = np.array(D.STEERING_BOX)
COLUMN = np.array(D.STEERING_AXIS)               # from the box up towards the steering wheel
SECTOR = np.array([BOX[0] - 0.035, BOX[1], 0.0])  # sector (roller) shaft: vertical, just inboard of the worm
PITMAN_TIP = np.array([SECTOR[0], BOX[1] + 0.092, TIE_Z - 0.018])

# ---- rear ---------------------------------------------------------------------------------------------------------------
TT = np.array(D.REAR_TORSION_TUBE)               # centre of the rear torsion tube
TT_R = 0.0375
PLATE_X = 0.544                                  # middle plane of the spring plates (inboard of the tyre wall)
REAR_Y = D.REAR_AXLE_Y
AXLE_Z = D.AXLE_CENTER_Z
SHOCK_R_X = 0.503
SHOCK_R_BOT = np.array([SHOCK_R_X, REAR_Y + 0.052, 0.290])     # behind the axle tube
SHOCK_R_TOP = np.array([SHOCK_R_X, REAR_Y + 0.030, 0.605])
NOSE_Y = max(D.GEARBOX_NOSE_Y, TT[1] + TT_R + 0.012)   # the nose cone ends behind the torsion tube
FLANGE_Y = D.ENGINE_FLANGE_Y
CRANK_Z = D.CRANK_Z
HORN_X = 0.170                                   # frame fork tips


# ======================================================================================================================
# helpers
# ======================================================================================================================
def _frame(origin, z_dir, x_hint=X):
    z = np.asarray(z_dir, dtype=float)
    z = z / np.linalg.norm(z)
    x = np.asarray(x_hint, dtype=float)
    x = x - z * float(x @ z)
    if np.linalg.norm(x) < 1e-6:
        x = np.array([0.0, 1.0, 0.0])
        x = x - z * float(x @ z)
    x = x / np.linalg.norm(x)
    y = np.cross(z, x)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, z, np.asarray(origin, dtype=float)
    return Matrix(m.tolist())


def _put(obj, origin, z_dir, x_hint=X):
    """An object built along local +Z lands with its origin on `origin` and +Z along `z_dir`."""
    return core.transform(obj, matrix=_frame(origin, z_dir, x_hint))


def _hex(name, flats, height, center, axis, material):
    """Hex bolt head or nut: base on `center`, growing along +axis."""
    r = flats / 2 / math.cos(math.pi / 6)
    c = height * 0.2
    prof = [(0.0, height), (r - c, height), (r, height - c), (r, 0.0), (0.0, 0.0)]
    return core.revolve(name, prof, 6, axis, center, material, sharp_angle=20.0)


def _hexes(name, points, axis, material, flats=0.013, height=0.006):
    return [_hex(f"{name}{i}", flats, height, p, axis, material) for i, p in enumerate(points)]


def _bellows(name, a0, a1, r0, r1, folds, depth, origin, axis, material, segments=28):
    """Rubber gaiter between axial positions a0 (radius r0) and a1 (radius r1), closed on the axis."""
    prof = [(0.0, a0), (r0, a0)]
    n = folds * 2
    for k in range(1, n):
        t = k / n
        prof.append((r0 + (r1 - r0) * t + (depth if k % 2 else 0.0), a0 + (a1 - a0) * t))
    prof += [(r1, a1), (0.0, a1)]
    return core.revolve(name, prof, segments, axis, origin, material, sharp_angle=75.0)


def _offset(poly, d):
    """Offset a counter-clockwise 2D polygon by d (positive = outwards), mitred."""
    p = np.asarray(poly, dtype=float)
    n = len(p)
    out = np.empty_like(p)
    for i in range(n):
        e0, e1 = p[i] - p[i - 1], p[(i + 1) % n] - p[i]
        n0 = np.array([e0[1], -e0[0]]) / (np.linalg.norm(e0) + 1e-12)
        n1 = np.array([e1[1], -e1[0]]) / (np.linalg.norm(e1) + 1e-12)
        b = n0 + n1
        lb = np.linalg.norm(b)
        b = n0 if lb < 1e-9 else b / lb
        out[i] = p[i] + b * (d / max(float(b @ n0), 0.35))
    return out


def _span_at(poly, y):
    """Smallest and largest x where the horizontal line at `y` crosses a 2D polygon (None if it misses)."""
    p = np.asarray(poly, dtype=float)
    xs = []
    for i in range(len(p)):
        a, b = p[i], p[(i + 1) % len(p)]
        if (a[1] - y) * (b[1] - y) < 0:
            xs.append(a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]))
    return (min(xs), max(xs)) if len(xs) >= 2 else None


def _pill(length, width, n=4):
    """Stadium outline (long axis along the first coordinate), counter-clockwise."""
    r = width / 2
    h = max(length / 2 - r, 1e-4)
    right = core.arc(r, -math.pi / 2, math.pi / 2, n + 1, (h, 0.0))
    left = core.arc(r, math.pi / 2, 1.5 * math.pi, n + 1, (-h, 0.0))
    return np.concatenate([right, left])


def _link_outline(c0, r0, c1, r1, n=12):
    """Outline of a lever: the convex hull of two circles, counter-clockwise."""
    c0, c1 = np.asarray(c0, dtype=float), np.asarray(c1, dtype=float)
    d = c1 - c0
    base = math.atan2(d[1], d[0])
    alpha = math.acos((r0 - r1) / np.linalg.norm(d))
    a0 = np.linspace(base + alpha, base + core.TAU - alpha, n)
    a1 = np.linspace(base - alpha, base + alpha, max(n // 2, 5))
    p0 = np.stack([c0[0] + r0 * np.cos(a0), c0[1] + r0 * np.sin(a0)], axis=1)
    p1 = np.stack([c1[0] + r1 * np.cos(a1), c1[1] + r1 * np.sin(a1)], axis=1)
    return np.concatenate([p0, p1])


def _extrude_xy(name, outline_xy, z0, z1, material, holes=(), sharp_angle=35.0, bevel_width=0.0):
    """Extrude a plan outline (x, y), counter-clockwise seen from above, between two heights."""
    conv = lambda pts: np.stack([-np.asarray(pts, dtype=float)[:, 1], np.asarray(pts, dtype=float)[:, 0]], axis=1)
    return core.extrude(name, conv(outline_xy), z1 - z0, Z, (0.0, 0.0, (z0 + z1) / 2), material,
                        [conv(h) for h in holes], bevel_width, sharp_angle)


def _stamped(name, outline, material, z_top, thickness=SHEET, ribs=(), rib_height=0.006, rib_wall=0.006,
             border=0.0, border_wall=0.008, border_height=0.0):
    """Pressed steel sheet lying flat: plan `outline` (x, y), a raised rim of width `border` and pill-shaped ribs
    (cx, cy, length, width, angle). Both faces follow the pressing, so ribs are ridges above and grooves below."""
    outline = np.asarray(outline, dtype=float)
    loops, levels = [outline], [border_height if border > 0 else 0.0]
    if border > 0:
        loops += [_offset(outline, -border), _offset(outline, -(border + border_wall))]
        levels += [border_height, 0.0]
    for cx, cy, length, width, angle in ribs:
        c, s = math.cos(angle), math.sin(angle)
        for grow, level in ((rib_wall, 0.0), (0.0, rib_height)):
            pts = _pill(length + 2 * grow, width + 2 * grow)
            loops.append(np.stack([cx + pts[:, 0] * c - pts[:, 1] * s, cy + pts[:, 0] * s + pts[:, 1] * c], axis=1))
            levels.append(level)
    verts, edges, level_of = [], [], []
    for pts, level in zip(loops, levels):
        base, count = len(verts), len(pts)
        verts += [Vector((float(p[0]), float(p[1]))) for p in pts]
        level_of += [level] * count
        edges += [(base + i, base + (i + 1) % count) for i in range(count)]
    out_v, _e, out_f, orig_v, _oe, _of = delaunay_2d_cdt(verts, edges, [], 1, 1e-6)
    xy = np.array([(v.x, v.y) for v in out_v])
    lv = np.array([level_of[o[0]] if len(o) else 0.0 for o in orig_v])
    tris = []
    for f in out_f:
        f = list(f)
        a, b, c = xy[f[0]], xy[f[1]], xy[f[2]]
        area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(area) < 1e-12:
            continue
        tris.append(f if area > 0 else f[::-1])
    nv = len(xy)
    top = np.column_stack([xy, z_top + lv])
    bottom = top.copy()
    bottom[:, 2] -= thickness
    faces = [tuple(f) for f in tris] + [tuple(nv + i for i in reversed(f)) for f in tris]
    directed = set()
    for f in tris:
        for a, b in zip(f, f[1:] + f[:1]):
            directed.add((a, b))
    for a, b in directed:
        if (b, a) not in directed:                       # rim of the sheet
            faces.append((a, nv + a, nv + b, b))
    obj = core.mesh_object(name, np.concatenate([top, bottom]), faces, material, True, 30.0)
    core.recalc_outside(obj)
    core.shade(obj, True, 30.0)
    return obj


def _mirror_all(objects):
    return [core.mirrored(o) for o in objects]


def _shock(name, bottom, top, top_stud=True):
    """Telescopic damper from the centre of its lower eye to its upper mount."""
    b, t = np.asarray(bottom, dtype=float), np.asarray(top, dtype=float)
    length = float(np.linalg.norm(t - b))
    parts = [
        core.tube(name + ".eye", 0.0165, 0.0075, 0.030, (0, 0, 0), X, 20, M("steel_dark"), 0.002),
        core.tube(name + ".bush", 0.0105, 0.0060, 0.034, (0, 0, 0), X, 14, M("rubber_seal")),
        core.cylinder(name + ".body", 0.0185, length * 0.50, (0, 0, 0.014 + length * 0.25), Z, 20, M("black_satin"), 0.003),
        core.cylinder(name + ".cover", 0.0235, length * 0.44, (0, 0, length * 0.70), Z, 22, M("black_gloss"), 0.004),
        core.cylinder(name + ".rod", 0.0058, length * 0.20, (0, 0, length * 0.94), Z, 10, M("steel")),
    ]
    if top_stud:
        parts += [
            core.cylinder(name + ".b1", 0.0150, 0.011, (0, 0, length - 0.0095), Z, 16, M("rubber_seal"), 0.002),
            core.cylinder(name + ".b2", 0.0150, 0.010, (0, 0, length + 0.0090), Z, 16, M("rubber_seal"), 0.002),
            core.cylinder(name + ".washer", 0.0140, 0.002, (0, 0, length + 0.0150), Z, 16, M("zinc")),
            _hex(name + ".nut", 0.014, 0.008, (0, 0, length + 0.016), Z, M("zinc")),
            core.cylinder(name + ".stud", 0.0045, 0.030, (0, 0, length + 0.018), Z, 8, M("steel")),
        ]
    else:
        parts += [
            core.tube(name + ".eye2", 0.0165, 0.0075, 0.030, (0, 0, length), X, 20, M("steel_dark"), 0.002),
            core.tube(name + ".bush2", 0.0105, 0.0060, 0.034, (0, 0, length), X, 14, M("rubber_seal")),
            core.cylinder(name + ".neck", 0.0090, 0.030, (0, 0, length - 0.026), Z, 10, M("steel")),
        ]
    return _put(core.join(name, parts), b, t - b, X)


# ======================================================================================================================
# platform
# ======================================================================================================================
PAN_OUTLINE = np.array([
    (0.099, -0.925), (0.360, -0.925), (0.585, -0.715), (0.640, -0.520), (0.640, 0.300), (0.602, 0.620),
    (0.578, 0.748), (0.308, 0.748), (0.241, 0.700), (0.164, 0.620), (0.116, 0.520), (0.099, 0.440),
])
PAN_RADII = [0.050, 0.060, 0.090, 0.200, 0.250, 0.120, 0.050, 0.050, 0.080, 0.100, 0.120, 0.100]
BATTERY_CENTER = np.array([-0.357, 0.588])       # plan position, right-hand pan


def _pan_ribs(field, skip=None):
    """Pressed ribs of one floor half (left-hand coordinates): long ones in the footwell, a grid under the seats."""
    rows = [(-0.845 + 0.080 * i, 1, None) for i in range(7)]
    rows += [(-0.200 + 0.0667 * i, 3, (0.172, 0.463)) for i in range(7)]
    rows += [(0.305 + 0.0633 * i, 3, None) for i in range(7)]
    ribs = []
    for y, count, limits in rows:
        span = _span_at(field, y)
        if span is None:
            continue
        lo, hi = max(span[0], 0.160), span[1] - 0.004
        if limits:
            lo, hi = max(lo, limits[0]), min(hi, limits[1])
        gap = 0.020
        length = (hi - lo - gap * (count - 1)) / count
        if length < 0.05:
            continue
        for k in range(count):
            cx = lo + length / 2 + k * (length + gap)
            if skip is not None and skip[0] < cx + length / 2 and cx - length / 2 < skip[1] and skip[2] < y + 0.02 and y - 0.02 < skip[3]:
                continue
            ribs.append((cx, y, length, 0.026, 0.0))
    return ribs


def _floor_pan(side):
    """One half of the floor (side = +1 left, -1 right), with seat runners, body bolts and a jacking point."""
    name = "floor_pan_left" if side > 0 else "floor_pan_right"
    mat = M("black_satin")
    outline = core.fillet_polyline(PAN_OUTLINE, PAN_RADII, 6, closed=True)
    field = _offset(outline, -(0.030 + 0.008 + 0.014))
    skip = None
    if side < 0:      # the battery tray stays flat
        skip = (-BATTERY_CENTER[0] - 0.135, -BATTERY_CENTER[0] + 0.135, BATTERY_CENTER[1] - 0.11, BATTERY_CENTER[1] + 0.11)
    sheet = _stamped(name, outline, mat, FLOOR, SHEET, _pan_ribs(field, skip), 0.006, 0.006, 0.030, 0.008, 0.007)
    zr = FLOOR - 0.0004
    parts = [
        sheet,
        core.box("runner_in", (0.026, 0.460, 0.020), (0.137, -0.005, zr + 0.010), mat, 0.003),
        core.box("runner_out", (0.026, 0.460, 0.020), (0.498, -0.005, zr + 0.010), mat, 0.003),
        core.box("seat_rail", (0.400, 0.040, 0.030), (0.3175, -0.262, zr + 0.015), mat, 0.005),
    ]
    parts += [core.box("tooth", (0.012, 0.007, 0.004), (0.137, -0.195 + 0.030 * i, zr + 0.0215), M("steel_dark")) for i in range(13)]
    # jacking point: square socket under the sill, ahead of the rear wheel
    parts.append(core.extrude("jack", core.rounded_rect(0.036, 0.036, 0.004, 3), 0.095, X, (0.655, 0.330, 0.190), mat,
                              [core.rounded_rect(0.028, 0.028, 0.002, 2)]))
    parts.append(core.box("jack_weld", (0.070, 0.056, 0.0042), (0.618, 0.330, 0.2093), mat))
    # bolts that hold the body to the rim of the pan
    rim = _offset(outline, -0.015)
    travelled, last = 0.0, -1.0
    heads = []
    for i in range(len(rim)):
        a, b = rim[i], rim[(i + 1) % len(rim)]
        seg = float(np.linalg.norm(b - a))
        steps = max(int(seg / 0.01), 1)
        for k in range(steps):
            p = a + (b - a) * (k / steps)
            travelled += seg / steps
            on_tunnel_side = p[0] < 0.33 and -0.90 < p[1] < 0.74
            if not on_tunnel_side and travelled - last >= 0.150:
                heads.append((float(p[0]), float(p[1]), FLOOR + 0.007))
                last = travelled
    parts += _hexes("body_bolt", heads, Z, M("zinc"), 0.013, 0.006)
    if side < 0:      # battery tray: a low pressed frame
        cx, cy = -BATTERY_CENTER[0], BATTERY_CENTER[1]
        for dx, dy, sx, sy in ((0, 0.092, 0.246, 0.006), (0, -0.092, 0.246, 0.006), (0.120, 0, 0.006, 0.19), (-0.120, 0, 0.006, 0.19)):
            parts.append(core.box("tray", (sx, sy, 0.012), (cx + dx, cy + dy, zr + 0.006), mat, 0.0015))
    obj = core.join(name, parts)
    if side < 0:
        core.transform(obj, scale=(-1.0, 1.0, 1.0))
    return obj


def _tunnel_ring(y, w_base, w_top, z_top, radius, lip):
    """Cross-section of the backbone at station y: flat bottom, flanges, sloping walls, rounded top."""
    zl = TUNNEL_BOT + 0.0055
    lip = max(lip, 0.004)
    top = core.fillet_polyline(np.array([(w_base, zl + 0.004), (w_top, z_top), (-w_top, z_top), (-w_base, zl + 0.004)]),
                               [0.0, radius, radius, 0.0], 5)
    pts = [(w_base + lip, TUNNEL_BOT), (w_base + lip, zl), (w_base + 0.002, zl)] + [tuple(p) for p in top] + \
          [(-w_base - 0.002, zl), (-w_base - lip, zl), (-w_base - lip, TUNNEL_BOT)]
    return np.array([(x, y, z) for x, z in pts])


def _platform():
    """Backbone: frame head, tunnel, hump over the rear torsion tube, fork, torsion tube and its end castings."""
    mat = M("black_satin")
    wb, wt, zt = D.TUNNEL_HALF_WIDTH_BASE, D.TUNNEL_HALF_WIDTH_TOP, D.TUNNEL_TOP_Z
    stations = [   # y, half width at the base, half width at the top, top height, corner radius, flange
        (-1.250, 0.118, 0.110, 0.405, 0.020, 0.0), (-1.150, 0.112, 0.100, 0.400, 0.022, 0.0),
        (-1.050, 0.100, 0.080, 0.392, 0.026, 0.0), (-0.950, wb, wt + 0.001, zt + 0.001, 0.028, 0.0),
        (-0.925, wb, wt, zt, 0.028, 0.016), (-0.500, wb, wt, zt, 0.028, 0.016), (0.000, wb, wt, zt, 0.028, 0.016),
        (0.400, wb, wt, zt, 0.028, 0.016), (0.440, wb + 0.001, wt, zt, 0.028, 0.0), (0.520, 0.105, 0.072, zt, 0.030, 0.0),
        (0.620, 0.150, 0.105, zt + 0.003, 0.034, 0.0), (0.700, 0.225, 0.165, zt + 0.007, 0.038, 0.0),
        (0.760, 0.290, 0.215, zt + 0.011, 0.040, 0.0), (TT[1] + TT_R - 0.006, 0.300, 0.225, zt + 0.011, 0.040, 0.0),
    ]
    parts = [core.loft("tunnel", [_tunnel_ring(*s) for s in stations], mat, sharp_angle=40.0)]
    # frame head: the block that the two axle tubes are bolted to, with a saddle for each tube
    head_y0, head_y1 = BEAM_Y + TUBE_R + 0.001, -1.248
    parts.append(core.box("frame_head", (0.250, head_y1 - head_y0, 0.186), (0.0, (head_y0 + head_y1) / 2, (Z_UP + Z_LO) / 2), mat, 0.006))
    for z in (Z_UP, Z_LO):
        ring = [(TUBE_R + 0.0008, -0.125), (TUBE_R + 0.009, -0.125), (TUBE_R + 0.009, 0.125), (TUBE_R + 0.0008, 0.125), (TUBE_R + 0.0008, -0.125)]
        parts.append(core.revolve("saddle", ring, 16, X, (0.0, BEAM_Y, z), mat, -math.pi / 2, math.pi))
        parts += _hexes("head_bolt", [(sx * 0.085, head_y1, z) for sx in (-1, 1)], Y, M("zinc"), 0.019, 0.010)
    # napoleon's hat: the cross rail that closes the front of the floor, and its diagonal braces
    hat = [(-0.039, 0.0), (0.039, 0.0), (0.039, 0.005), (0.022, 0.005), (0.015, 0.040), (-0.015, 0.040), (-0.022, 0.005), (-0.039, 0.005)]
    for sx in (-1, 1):
        parts.append(core.extrude("hat", hat, 0.265, X, (sx * 0.2325, -0.966, TUNNEL_BOT), mat, sharp_angle=30.0))
        brace = [(sx * 0.100, -1.004), (sx * 0.330, -1.004), (sx * 0.110, -1.215)]
        parts.append(_extrude_xy("brace", brace[::-1] if sx > 0 else brace, 0.238, 0.243, mat))
    # inspection cover over the gear-shift coupling, on the hump
    parts.append(core.box("cover", (0.090, 0.062, 0.004), (0.0, 0.690, zt + 0.0075), mat, 0.001))
    parts += _hexes("cover_bolt", [(sx * 0.034, 0.690, zt + 0.0095) for sx in (-1, 1)], Z, M("zinc"), 0.010, 0.004)
    # rear torsion tube
    parts.append(core.cylinder("torsion_tube", TT_R, 2 * (PLATE_X - 0.035), tuple(TT), X, 28, mat))
    left = []
    c = (0.0, TT[1], TT[2])
    left.append(core.cylinder("tt_collar", 0.050, 0.036, (PLATE_X - 0.055, c[1], c[2]), X, 28, mat, 0.004))
    left.append(core.extrude("tt_flange", core.rounded_rect(0.124, 0.124, 0.024, 4), 0.034, X, (PLATE_X - 0.020, c[1], c[2]), mat, bevel_width=0.003))
    left.append(core.extrude("tt_cover", core.rounded_rect(0.122, 0.122, 0.022, 4), 0.006, X, (PLATE_X + 0.019, c[1], c[2]), mat, bevel_width=0.0015))
    dome = [(0.0, PLATE_X + 0.031), (0.022, PLATE_X + 0.030), (0.038, PLATE_X + 0.026), (0.043, PLATE_X + 0.022), (0.043, PLATE_X + 0.020), (0.0, PLATE_X + 0.020)]
    left.append(core.revolve("tt_dome", dome, 24, X, (0.0, c[1], c[2]), mat))
    corners = [(sy * 0.049, sz * 0.049) for sy in (-1, 1) for sz in (-1, 1)]
    for dy, dz in corners:
        left.append(core.cylinder("tt_spacer", 0.0065, 0.020, (PLATE_X + 0.007, c[1] + dy, c[2] + dz), X, 8, M("steel")))
    left += _hexes("tt_bolt", [(PLATE_X + 0.022, c[1] + dy, c[2] + dz) for dy, dz in corners], X, M("zinc"), 0.013, 0.006)
    # cast arm that carries the top of the rear damper
    arm_path = core.catmull_rom(np.array([(PLATE_X - 0.022, TT[1] + 0.030, TT[2] + 0.035), (PLATE_X - 0.020, TT[1] + 0.130, 0.462),
                                          (PLATE_X - 0.014, TT[1] + 0.250, 0.548), (SHOCK_R_X + 0.034, SHOCK_R_TOP[1] - 0.030, 0.598),
                                          (SHOCK_R_X + 0.034, SHOCK_R_TOP[1] + 0.006, 0.606)]), 6)
    scales = np.linspace(1.25, 0.85, len(arm_path))
    left.append(core.sweep("shock_arm", arm_path, core.rounded_rect(0.026, 0.050, 0.008, 3), mat, up=X, fixed_up=True, scales=scales))
    left.append(core.cylinder("shock_boss", 0.019, 0.030, (SHOCK_R_X + 0.034, SHOCK_R_TOP[1], SHOCK_R_TOP[2]), X, 20, mat, 0.003))
    left.append(core.cylinder("shock_pin", 0.0072, 0.052, (SHOCK_R_X + 0.004, SHOCK_R_TOP[1], SHOCK_R_TOP[2]), X, 10, M("steel")))
    left += _hexes("shock_nut", [(SHOCK_R_X - 0.018, SHOCK_R_TOP[1], SHOCK_R_TOP[2])], (-1, 0, 0), M("zinc"), 0.014, 0.008)
    # frame fork: two horns that run back under the axle tubes to the gearbox carrier
    horn = core.catmull_rom(np.array([(0.218, TT[1] + 0.010, 0.262), (0.205, TT[1] + 0.110, 0.232), (0.186, 1.020, 0.2035),
                                      (0.174, 1.160, 0.2025), (HORN_X, D.FRAME_FORK_END_Y, 0.2025)]), 6)
    horn_scale = np.stack([np.linspace(1.75, 1.0, len(horn)) ** 1.0, np.linspace(1.5, 1.0, len(horn))], axis=1)
    left.append(core.sweep("horn", horn, core.rounded_rect(0.064, 0.052, 0.012, 3), mat, up=Z, fixed_up=True, scales=horn_scale))
    left.append(core.box("horn_pad", (0.062, 0.050, 0.006), (HORN_X, D.FRAME_FORK_END_Y - 0.020, 0.2375), mat, 0.0015))
    parts += left + _mirror_all(left)
    return core.join("platform_chassis", parts)


def _fuel_tank():
    """Wedge-shaped tank that sits over the front axle: deep at the front, shallow where the steering shaft passes."""
    mat = M("black_satin")
    y_front, y_rear = -1.345, -0.960
    z_top, z_seam = 0.758, 0.712
    z_bot = lambda y: 0.548 + (y - y_front) / (y_rear - y_front) * (0.688 - 0.548)
    plan = core.fillet_polyline(np.array([(-0.310, y_front), (0.310, y_front), (0.400, -1.200), (0.400, y_rear),
                                          (-0.400, y_rear), (-0.400, -1.200)]), 0.070, 7, closed=True)
    def ring(inset, z):
        pts = _offset(plan, -inset) if inset else plan
        return np.column_stack([pts, [z(p[1]) if callable(z) else z for p in pts]])
    rings = [ring(0.050, z_top), ring(0.014, z_top), ring(0.004, z_top - 0.004), ring(0.0, z_top - 0.014), ring(0.0, z_seam + 0.002),
             ring(-0.016, z_seam + 0.002), ring(-0.016, z_seam - 0.002), ring(0.0, z_seam - 0.002),
             ring(0.003, lambda y: z_bot(y) + 0.012), ring(0.010, lambda y: z_bot(y) + 0.003), ring(0.020, z_bot), ring(0.060, z_bot)]
    parts = [core.loft("fuel_tank", rings, mat, sharp_angle=50.0)]
    # pressed beads on the top
    for y in (-1.290, -1.225, -1.160, -1.095):
        parts.append(_extrude_xy("bead", _pill(0.30 if y < -1.25 else 0.42, 0.020) + np.array([0.140, y]), z_top - 0.001, z_top + 0.005, mat))
    # filler neck and cap, on the right-hand side
    fx, fy = -0.200, -1.110
    parts.append(core.cylinder("filler_neck", 0.036, 0.034, (fx, fy, z_top + 0.016), Z, 28, mat, 0.003))
    cap = [(0.0, 0.026), (0.036, 0.026), (0.044, 0.021), (0.046, 0.012), (0.046, 0.004), (0.042, 0.0), (0.0, 0.0)]
    parts.append(core.revolve("filler_cap", cap, 32, Z, (fx, fy, z_top + 0.033), M("steel")))
    parts.append(core.box("cap_grip", (0.060, 0.010, 0.006), (fx, fy, z_top + 0.0615), M("steel"), 0.002))
    # fuel gauge sender and its five screws
    sx, sy = 0.055, -1.030
    parts.append(core.cylinder("sender", 0.031, 0.008, (sx, sy, z_top + 0.004), Z, 24, M("zinc"), 0.002))
    parts += _hexes("sender_screw", [(sx + 0.024 * math.cos(a), sy + 0.024 * math.sin(a), z_top + 0.008) for a in np.linspace(0, core.TAU, 5, endpoint=False)],
                    Z, M("steel"), 0.006, 0.003)
    parts.append(core.cylinder("sender_post", 0.004, 0.012, (sx, sy, z_top + 0.014), Z, 8, M("brass")))
    # outlet with its tap, under the deep end
    parts.append(core.cylinder("outlet", 0.011, 0.026, (0.0, y_front + 0.075, z_bot(y_front + 0.075) - 0.011), Z, 12, M("brass")))
    # four hold-down clamps on the seam
    for px, py in ((0.250, y_front - 0.008), (-0.250, y_front - 0.008), (0.330, y_rear + 0.008), (-0.330, y_rear + 0.008)):
        parts.append(core.box("clamp", (0.034, 0.030, 0.004), (px, py, z_seam + 0.0045), M("steel_dark"), 0.001))
        parts += _hexes("clamp_bolt", [(px, py, z_seam + 0.0065)], Z, M("zinc"), 0.012, 0.006)
    return core.join("fuel_tank", parts)


def _battery():
    """Long, narrow three-cell battery on its tray under the rear seat."""
    cx, cy = BATTERY_CENTER
    z0 = FLOOR + 0.001
    sx, sy, sz = 0.228, 0.170, 0.168
    parts = [core.box("battery", (sx, sy, sz), (cx, cy, z0 + sz / 2), M("battery"), 0.005, 3)]
    parts.append(core.box("battery_lid", (sx - 0.014, sy - 0.014, 0.010), (cx, cy, z0 + sz + 0.004), M("battery"), 0.003))
    top = z0 + sz + 0.009
    for k in (-1, 0, 1):
        px = cx + k * 0.066
        plug = [(0.0, 0.014), (0.010, 0.014), (0.014, 0.011), (0.015, 0.004), (0.017, 0.003), (0.017, 0.0), (0.0, 0.0)]
        parts.append(core.revolve("cell_plug", plug, 16, Z, (px, cy + 0.030, top), M("plastic_black")))
    for k in (-1, 1):      # lead bars linking the cells
        parts.append(core.box("cell_link", (0.050, 0.014, 0.006), (cx + k * 0.033, cy - 0.036, top + 0.003), M("lead"), 0.002))
    for k, cable in ((-1, "cable_red"), (1, "steel")):
        px, py = cx + k * 0.088, cy - 0.036
        parts.append(core.cylinder("post", 0.0090, 0.020, (px, py, top + 0.010), Z, 14, M("lead"), 0.002, radius2=0.0080))
        parts.append(core.tube("terminal", 0.0150, 0.0085, 0.010, (px, py, top + 0.011), Z, 14, M("lead"), 0.002))
        parts.append(core.box("terminal_ear", (0.012, 0.016, 0.010), (px, py - 0.019, top + 0.011), M("lead"), 0.002))
        parts += _hexes("terminal_bolt", [(px - 0.006, py - 0.020, top + 0.011)], (-1, 0, 0), M("zinc"), 0.008, 0.004)
        if k < 0:          # live cable towards the starter, in its red sleeve
            path = core.catmull_rom(np.array([(px, py - 0.026, top + 0.011), (px - 0.004, py - 0.060, top + 0.006),
                                              (px - 0.012, py - 0.075, top - 0.040), (px - 0.015, py - 0.070, z0 + 0.020)]), 5)
            parts.append(core.pipe("live_cable", path, 0.0055, M(cable), 8))
        else:              # braided earth strap to the body
            path = np.array([(px, py - 0.026, top + 0.011), (px + 0.004, py - 0.064, top + 0.004), (px + 0.006, py - 0.078, top - 0.050)])
            parts.append(core.sweep("earth_strap", core.catmull_rom(path, 5), core.rounded_rect(0.016, 0.003, 0.001, 2), M(cable),
                                    up=X, fixed_up=True, sharp_angle=50.0))
    # hold-down: a strap over the top, hooked to the tray
    strap = core.fillet_polyline(np.array([(cx, cy - sy / 2 - 0.004, z0 + 0.010), (cx, cy - sy / 2 - 0.004, top + 0.004),
                                           (cx, cy + sy / 2 + 0.004, top + 0.004), (cx, cy + sy / 2 + 0.004, z0 + 0.010)]), 0.008, 4)
    parts.append(core.sweep("hold_down", strap, core.rounded_rect(0.022, 0.002, 0.0008, 2), M("steel_dark"), up=X, fixed_up=True, sharp_angle=50.0))
    return core.join("battery", parts)


# ======================================================================================================================
# front axle
# ======================================================================================================================
def _axle_beam():
    """Two torsion-bar tubes, their damper towers and the small hardware that is welded or screwed to them."""
    mat = M("black_satin")
    parts = []
    for z in (Z_UP, Z_LO):
        parts.append(core.cylinder("tube", TUBE_R, 2 * (TUBE_END - 0.004), (0.0, BEAM_Y, z), X, 28, mat))
        # centre anchor of the torsion leaves: grub screw with its lock nut, on the front of the tube
        parts += _hexes("anchor_nut", [(0.0, BEAM_Y - TUBE_R + 0.001, z)], (0, -1, 0), M("zinc"), 0.019, 0.007)
        parts.append(core.cylinder("anchor_screw", 0.006, 0.016, (0.0, BEAM_Y - TUBE_R - 0.012, z), Y, 8, M("steel")))
    left = []
    for z in (Z_UP, Z_LO):
        left.append(core.tube("end_collar", TUBE_R + 0.005, TUBE_R - 0.002, 0.030, (TUBE_END - 0.015, BEAM_Y, z), X, 28, mat, 0.002))
        left += _hexes("grease", [(TUBE_END - 0.016, BEAM_Y, z + TUBE_R + 0.004)], Z, M("zinc"), 0.007, 0.006)
    tx = TUBE_END - 0.045
    tower = core.catmull_rom(np.array([(tx, BEAM_Y, Z_LO - 0.040), (tx, BEAM_Y, Z_LO + 0.050), (tx, BEAM_Y, Z_UP + 0.020), (tx + 0.012, BEAM_Y + 0.006, 0.480),
                                       (tx + 0.052, BEAM_Y + 0.030, 0.560), (SHOCK_F_TOP[0] - 0.012, SHOCK_F_TOP[1] - 0.004, 0.603)]), 6)
    scales = np.stack([np.interp(np.linspace(0, 1, len(tower)), [0, 0.5, 1], [1.0, 1.0, 0.58]),
                       np.interp(np.linspace(0, 1, len(tower)), [0, 0.5, 1], [1.0, 1.0, 0.85])], axis=1)
    left.append(core.sweep("tower", tower, core.rounded_rect(0.074, 0.016, 0.005, 3), mat, up=Y, fixed_up=True, scales=scales))
    # stiffening flange of the tower (the real one is a pressed channel)
    left.append(core.sweep("tower_flange", tower + np.array([0.0, 0.034, 0.0]) * scales[:, :1], core.rounded_rect(0.008, 0.030, 0.003, 2), mat,
                           up=Y, fixed_up=True, scales=scales[:, 1]))
    left.append(core.cylinder("tower_pad", 0.024, 0.006, (SHOCK_F_TOP[0], SHOCK_F_TOP[1], SHOCK_F_TOP[2]), Z, 20, mat, 0.0015))
    # rubber buffer between the two arms, on a small bar from the tower
    zm = (Z_UP + Z_LO) / 2
    stop = [(0.0, 0.028), (0.008, 0.028), (0.013, 0.021), (0.014, 0.010), (0.014, -0.010), (0.013, -0.021), (0.008, -0.028), (0.0, -0.028)]
    left.append(core.revolve("arm_stop", stop, 14, Z, (TUBE_END + 0.040, BEAM_Y + 0.078, zm), M("rubber_seal"), sharp_angle=50.0))
    left.append(core.box("stop_bar", (0.078, 0.016, 0.014), (TUBE_END + 0.004, BEAM_Y + 0.078, zm), mat, 0.003))
    left.append(core.box("stop_foot", (0.014, 0.060, 0.014), (tx + 0.004, BEAM_Y + 0.052, zm), mat, 0.003))
    # body mounting pad on the upper tube
    left.append(core.box("body_pad", (0.052, 0.040, 0.010), (TUBE_END - 0.105, BEAM_Y, Z_UP + TUBE_R + 0.003), mat, 0.002))
    left += _hexes("body_bolt", [(TUBE_END - 0.105, BEAM_Y, Z_UP + TUBE_R + 0.008)], Z, M("zinc"), 0.017, 0.008)
    parts += left + _mirror_all(left)
    # bracket of the steering damper, on the right of the upper tube
    parts.append(core.box("damper_bracket", (0.030, 0.008, 0.052), (-0.335, BEAM_Y + TUBE_R - 0.001, Z_UP + 0.031), mat, 0.001))
    parts.append(core.box("damper_tab", (0.030, 0.034, 0.005), (-0.335, BEAM_Y + TUBE_R + 0.013, Z_UP + 0.0425), mat, 0.001))
    return core.join("front_axle_beam", parts)


def _torsion_arms():
    """Left side: upper and lower trailing arms with their link pins and the link that carries the king pin."""
    mat = M("steel_dark")
    parts = []
    hub_r, eye_r = 0.031, 0.019
    blade_x = KP_X - 0.0645
    for z in (Z_UP, Z_LO):
        parts.append(core.cylinder("arm_hub", hub_r, 0.036, (TUBE_END + 0.018, BEAM_Y, z), X, 28, mat, 0.003))
        parts.append(core.cylinder("arm_shaft", TUBE_R - 0.0045, 0.070, (TUBE_END - 0.035, BEAM_Y, z), X, 18, M("steel"), 0.002))
        outline = _link_outline((BEAM_Y, z), hub_r - 0.002, (AXLE_Y, z), eye_r - 0.001, 14)
        parts.append(core.extrude("arm_blade", outline, 0.022, X, (blade_x, 0.0, 0.0), mat, bevel_width=0.003))
        parts.append(core.cylinder("arm_eye", eye_r, 0.038, (KP_X - 0.0615, AXLE_Y, z), X, 22, mat, 0.003))
        parts.append(core.cylinder("link_pin", 0.0075, 0.076, (KP_X - 0.0500, AXLE_Y, z), X, 12, M("steel")))
        parts += _hexes("link_nut", [(KP_X - 0.0880, AXLE_Y, z)], (-1, 0, 0), M("zinc"), 0.017, 0.008)
        parts += _hexes("arm_grease", [(blade_x, AXLE_Y, z + eye_r - 0.001)], Z, M("zinc"), 0.007, 0.006)
    # pin for the lower eye of the damper, on the lower arm
    parts.append(core.cylinder("shock_pin", 0.0072, 0.060, (SHOCK_F_BOT[0] - 0.012, SHOCK_F_BOT[1], SHOCK_F_BOT[2]), X, 10, M("steel")))
    parts += _hexes("shock_nut", [(SHOCK_F_BOT[0] + 0.018, SHOCK_F_BOT[1], SHOCK_F_BOT[2])], X, M("zinc"), 0.014, 0.007)
    # link (king-pin carrier): a bar with an eye for each link pin and a boss for the king pin
    bar_x = KP_X - 0.0305
    parts.append(core.box("link_bar", (0.018, 0.040, Z_UP - Z_LO), (bar_x, AXLE_Y, (Z_UP + Z_LO) / 2), mat, 0.004))
    for z in (Z_UP, Z_LO):
        parts.append(core.cylinder("link_eye", 0.0170, 0.022, (bar_x, AXLE_Y, z), X, 20, mat, 0.003))
    parts.append(core.box("link_neck", (0.030, 0.034, 0.036), (KP_X - 0.014, AXLE_Y, D.WHEEL_Z), mat, 0.004))
    parts.append(_put(core.cylinder("link_boss", 0.0205, 0.042, (0, 0, 0), Z, 22, mat, 0.003), K0, KP_AXIS))
    return parts


def _knuckle():
    """Left steering knuckle: two bosses on the king pin, the flange for the brake backing plate, the stub axle
    and the steering arm."""
    mat = M("steel_dark")
    parts = []
    for s in (0.036, -0.036):
        parts.append(_put(core.cylinder("kp_boss", 0.0195, 0.027, (0, 0, s), Z, 20, mat, 0.003), K0, KP_AXIS))
        parts.append(core.box("kp_bridge", (0.022, 0.036, 0.026), (KP_X + 0.019, AXLE_Y, D.WHEEL_Z + s), mat, 0.003))
    parts.append(_put(core.cylinder("king_pin", 0.0090, 0.118, (0, 0, 0), Z, 12, M("steel")), K0, KP_AXIS))
    parts.append(_put(_hex("kp_cap", 0.012, 0.006, (0, 0, 0.059), Z, M("zinc")), K0, KP_AXIS))
    web_x0, web_x1 = KP_X + 0.021, PLATE_F - 0.011
    parts.append(core.box("web", (web_x1 - web_x0, 0.050, 0.104), ((web_x0 + web_x1) / 2, AXLE_Y, D.WHEEL_Z), mat, 0.005))
    parts.append(core.cylinder("flange", 0.047, 0.0118, (PLATE_F - 0.0062, AXLE_Y, D.WHEEL_Z), X, 28, mat, 0.002))
    parts += _hexes("flange_bolt", [(PLATE_F - 0.012, AXLE_Y + 0.036 * math.cos(a), D.WHEEL_Z + 0.036 * math.sin(a))
                                    for a in (math.pi / 4, 3 * math.pi / 4, 5 * math.pi / 4, 7 * math.pi / 4)], (-1, 0, 0), M("zinc"), 0.013, 0.006)
    tip = WX_F + STUB_TIP
    stub = [(0.0, tip), (0.0075, tip), (0.0085, tip - 0.002), (0.0085, tip - 0.016), (0.0115, tip - 0.018), (0.0115, tip - 0.034),
            (0.0165, tip - 0.040), (0.0165, PLATE_F + 0.004), (0.0220, PLATE_F - 0.0005), (0.0, PLATE_F - 0.0005)]
    parts.append(core.revolve("stub_axle", stub, 20, X, (0.0, AXLE_Y, D.WHEEL_Z), M("steel")))
    # steering arm: from the back of the web, rearwards and inwards to the tie-rod eye
    path = core.catmull_rom(np.array([(web_x0 - 0.004, AXLE_Y + 0.022, D.WHEEL_Z + 0.022), (KP_X + 0.012, AXLE_Y + 0.062, D.WHEEL_Z + 0.050),
                                      (KP_X - 0.014, AXLE_Y + 0.100, TIE_END[2] - 0.006), tuple(TIE_END)]), 6)
    parts.append(core.sweep("steering_arm", path, core.rounded_rect(0.016, 0.026, 0.005, 3), mat, up=Z, fixed_up=True,
                            scales=np.linspace(1.25, 0.9, len(path))))
    parts.append(core.cylinder("arm_eye", 0.0145, 0.018, tuple(TIE_END), Z, 18, mat, 0.003))
    return parts


def _tie_rod(name, inner, outer):
    """Tie rod with a ball joint at each end; `inner` is the ball on the drop arm, `outer` the knuckle's arm eye."""
    inner, outer = np.asarray(inner, dtype=float), np.asarray(outer, dtype=float)
    a = np.array([inner[0], inner[1], TIE_Z])
    b = np.array([outer[0], outer[1], TIE_Z])
    direction = (b - a) / np.linalg.norm(b - a)
    length = float(np.linalg.norm(b - a))
    parts = [_put(core.cylinder(name + ".rod", 0.0085, length - 0.050, (0, 0, length / 2), Z, 12, M("steel_dark")), a, direction)]
    for end, base, stud in ((a, inner, -1), (b, outer, -1)):
        towards = direction if end is a else -direction
        parts.append(core.sphere(name + ".ball", 0.0150, tuple(end), 16, 8, M("steel_dark"), (1.0, 1.0, 0.85)))
        parts.append(_put(core.cylinder(name + ".socket", 0.0115, 0.040, (0, 0, 0.026), Z, 12, M("steel_dark"), 0.002), end, towards))
        boot = [(0.0, 0.0), (0.0150, 0.0), (0.0160, 0.004), (0.0125, 0.010), (0.0095, 0.012), (0.0, 0.012)]
        parts.append(core.revolve(name + ".boot", boot[::-1], 14, (0, 0, -1), (end[0], end[1], TIE_Z - 0.010), M("rubber_seal"), sharp_angle=60.0))
        parts.append(core.cylinder(name + ".stud", 0.0060, TIE_Z - base[2] + 0.012, (end[0], end[1], (TIE_Z + base[2]) / 2 - 0.006), Z, 8, M("steel")))
        parts += _hexes(name + ".nut", [(end[0], end[1], base[2] - 0.010)], (0, 0, -1), M("zinc"), 0.014, 0.008)
        # adjusting sleeve clamp, a little way in from the socket
        parts.append(_put(core.tube(name + ".clamp", 0.0125, 0.0080, 0.014, (0, 0, 0.058), Z, 12, M("zinc"), 0.001), end, towards))
    return core.join(name, parts)


def _steering_box():
    """Worm-and-roller box clamped on the upper tube, with its drop (pitman) arm."""
    mat = M("black_satin")
    worm_dir = -COLUMN
    parts = [_put(core.cylinder("worm_housing", 0.029, 0.112, (0, 0, 0.050), Z, 22, mat, 0.004), BOX, worm_dir)]
    parts.append(_put(core.cylinder("worm_cap", 0.021, 0.014, (0, 0, 0.112), Z, 16, mat, 0.003), BOX, worm_dir))
    parts.append(_put(core.cylinder("worm_seal", 0.0170, 0.010, (0, 0, -0.008), Z, 14, M("steel_dark"), 0.002), BOX, worm_dir))
    zc = BOX[2] - 0.003
    parts.append(core.cylinder("roller_housing", 0.041, 0.078, (SECTOR[0], SECTOR[1], zc), Z, 26, mat, 0.006))
    parts.append(core.cylinder("top_cover", 0.036, 0.007, (SECTOR[0], SECTOR[1], zc + 0.0425), Z, 24, mat, 0.002))
    parts += _hexes("cover_bolt", [(SECTOR[0] + 0.028 * math.cos(a), SECTOR[1] + 0.028 * math.sin(a), zc + 0.046)
                                   for a in (math.pi / 4, 3 * math.pi / 4, 5 * math.pi / 4, 7 * math.pi / 4)], Z, M("zinc"), 0.010, 0.004)
    parts.append(core.cylinder("adjuster", 0.0045, 0.012, (SECTOR[0], SECTOR[1], zc + 0.052), Z, 8, M("steel")))
    parts += _hexes("adjuster_nut", [(SECTOR[0], SECTOR[1], zc + 0.046)], Z, M("zinc"), 0.013, 0.005)
    # saddle and clamp on the upper tube
    parts.append(core.box("box_foot", (0.092, 0.050, 0.024), (BOX[0] - 0.016, BEAM_Y, Z_UP + TUBE_R + 0.010), mat, 0.004))
    ring = [(TUBE_R + 0.0008, -0.016), (TUBE_R + 0.0060, -0.016), (TUBE_R + 0.0060, 0.016), (TUBE_R + 0.0008, 0.016), (TUBE_R + 0.0008, -0.016)]
    for dx in (-0.050, 0.018):
        parts.append(core.revolve("box_clamp", ring, 18, X, (BOX[0] + dx, BEAM_Y, Z_UP), M("steel_dark"), math.pi, math.pi))
    # sector shaft and drop arm, behind the tube
    parts.append(core.cylinder("sector_shaft", 0.0125, 0.070, (SECTOR[0], SECTOR[1], zc - 0.062), Z, 14, M("steel")))
    arm_z = PITMAN_TIP[2]
    outline = _link_outline((SECTOR[0], SECTOR[1]), 0.021, (PITMAN_TIP[0], PITMAN_TIP[1]), 0.031, 12)
    parts.append(_extrude_xy("drop_arm", outline, arm_z - 0.008, arm_z + 0.008, M("steel_dark"), bevel_width=0.002))
    parts += _hexes("drop_nut", [(SECTOR[0], SECTOR[1], arm_z - 0.008)], (0, 0, -1), M("zinc"), 0.024, 0.010)
    return core.join("steering_box", parts)


def _steering_damper(rod_point):
    """Horizontal telescopic damper from its bracket on the upper tube to the long tie rod."""
    a = np.array([-0.335, BEAM_Y + TUBE_R + 0.018, Z_UP + 0.057])
    b = np.asarray(rod_point, dtype=float) + np.array([0.0, -0.020, 0.016])
    direction = (b - a) / np.linalg.norm(b - a)
    length = float(np.linalg.norm(b - a))
    parts = [
        _put(core.tube("damper.eye", 0.0130, 0.0055, 0.022, (0, 0, 0), X, 16, M("steel_dark"), 0.002), a, direction, Z),
        _put(core.cylinder("damper.body", 0.0165, length * 0.52, (0, 0, 0.012 + length * 0.26), Z, 18, M("black_satin"), 0.003), a, direction),
        _put(core.cylinder("damper.rod", 0.0055, length * 0.46, (0, 0, length * 0.75), Z, 10, M("steel")), a, direction),
        _put(core.tube("damper.eye2", 0.0130, 0.0055, 0.022, (0, 0, length), X, 16, M("steel_dark"), 0.002), a, direction, Z),
        core.cylinder("damper.pin", 0.0050, 0.040, (a[0], a[1], a[2]), Z, 8, M("steel")),
        core.cylinder("damper.pin2", 0.0050, 0.040, (b[0], b[1], b[2] - 0.006), Z, 8, M("steel")),
        core.box("damper.tab", (0.026, 0.026, 0.005), (b[0], b[1] + 0.010, b[2] - 0.0135), M("steel_dark"), 0.001),
    ]
    return core.join("steering_damper", parts)


def _steering_shaft():
    """Lower steering shaft from the box up to the bulkhead, with the rubber disc coupling above the box."""
    t_wall = (D.FIREWALL_Y - BOX[1]) / COLUMN[1]
    c = 0.105                                        # the coupling sits clear of the roller housing
    parts = [core.cylinder("shaft", 0.0095, t_wall - c - 0.022, (0, 0, c + 0.022 + (t_wall - c - 0.022) / 2), Z, 14, M("steel"))]
    parts.append(core.cylinder("worm_end", 0.0095, c - 0.022, (0, 0, (c - 0.022) / 2), Z, 14, M("steel")))
    parts.append(core.cylinder("disc", 0.0370, 0.016, (0, 0, c), Z, 24, M("rubber_seal"), 0.003))
    for z, ang in ((c - 0.0115, 0.0), (c + 0.0115, math.pi / 2)):
        flange = core.extrude("flange", _pill(0.074, 0.024), 0.007, Z, (0, 0, z), M("steel_dark"), bevel_width=0.0015)
        core.rotated(flange, Z, ang)
        parts.append(flange)
        up = z > c
        for s in (-1, 1):
            px, py = 0.026 * s * math.sin(ang), -0.026 * s * math.cos(ang)
            parts += _hexes("coupling_bolt", [(px, py, z + (0.0035 if up else -0.0035))], (0, 0, 1 if up else -1), M("zinc"), 0.010, 0.005)
    parts.append(core.cylinder("hub_lo", 0.0150, 0.022, (0, 0, c - 0.026), Z, 14, M("steel_dark"), 0.002))
    parts.append(core.cylinder("hub_hi", 0.0150, 0.022, (0, 0, c + 0.026), Z, 14, M("steel_dark"), 0.002))
    # where the shaft goes through the bulkhead: the rubber grommet
    parts.append(core.cylinder("grommet", 0.0240, 0.014, (0, 0, t_wall - 0.010), Z, 18, M("rubber_seal"), 0.004))
    return _put(core.join("steering_shaft_lower", parts), BOX, COLUMN, X)


def _master_cylinder():
    """Single-circuit brake master cylinder on the left of the frame head, with its push rod."""
    cx, cz = 0.150, 0.335
    y0, y1 = -1.270, -1.120
    parts = [core.cylinder("mc_body", 0.0205, y1 - y0 - 0.012, (cx, (y0 + y1) / 2 - 0.006, cz), Y, 20, M("steel_dark"), 0.003)]
    parts.append(core.extrude("mc_flange", _pill(0.086, 0.044), 0.010, Y, (cx, y1 - 0.011, cz), M("steel_dark"), bevel_width=0.002))
    parts += _hexes("mc_bolt", [(cx + s * 0.031, y1 - 0.016, cz) for s in (-1, 1)], (0, -1, 0), M("zinc"), 0.013, 0.006)
    parts.append(core.box("mc_bracket", (0.110, 0.006, 0.070), (cx - 0.012, y1 - 0.003, cz), M("black_satin"), 0.001))
    # fluid inlet (hose from the reservoir) and the stop-light switch on the front end
    parts.append(core.cylinder("mc_inlet", 0.0070, 0.022, (cx, y0 + 0.060, cz + 0.029), Z, 10, M("zinc")))
    parts.append(core.cylinder("mc_switch", 0.0090, 0.024, (cx, y0 - 0.011, cz), Y, 6, M("zinc")))
    parts.append(core.cylinder("mc_switch_cap", 0.0070, 0.012, (cx, y0 - 0.028, cz), Y, 10, M("plastic_black")))
    # three unions for the brake pipes, and the first run of each pipe
    for k, dy in enumerate((0.018, 0.042, 0.066)):
        px = cx + 0.0205
        parts += _hexes("mc_union", [(px, y0 + dy, cz)], X, M("brass"), 0.011, 0.010)
        reach = 0.026 + 0.010 * k
        path = core.fillet_polyline(np.array([(px + 0.010, y0 + dy, cz), (px + reach, y0 + dy, cz),
                                              (px + reach, y0 + dy, cz - 0.050 - 0.008 * k)]), 0.010, 4)
        parts.append(core.pipe("mc_pipe", path, 0.0024, M("zinc"), 6))
    # dust boot and push rod towards the pedal
    parts.append(_bellows("mc_boot", y1 - 0.004, y1 + 0.030, 0.0190, 0.0085, 2, 0.004, (cx, 0.0, cz), Y, M("rubber_seal"), 16))
    parts.append(core.cylinder("mc_pushrod", 0.0048, D.FIREWALL_Y - 0.020 - y1, (cx, (y1 + D.FIREWALL_Y - 0.020) / 2, cz), Y, 8, M("steel")))
    return core.join("brake_master_cylinder", parts)


# ======================================================================================================================
# rear
# ======================================================================================================================
def _transaxle():
    """Four-speed gearbox and differential in one ribbed housing, bell housing, starter, carrier and mounts."""
    mat = M("alu_cast")
    zc = AXLE_Z + 0.012
    sections = [   # y, width, height, centre height, corner radius
        (NOSE_Y, 0.066, 0.072, zc + 0.012, 0.030), (NOSE_Y + 0.030, 0.090, 0.100, zc + 0.010, 0.040),
        (NOSE_Y + 0.070, 0.128, 0.150, zc + 0.006, 0.054), (NOSE_Y + 0.082, 0.160, 0.186, zc + 0.004, 0.062),
        (NOSE_Y + 0.100, 0.160, 0.186, zc + 0.004, 0.062), (NOSE_Y + 0.104, 0.150, 0.200, zc + 0.003, 0.056),
        (REAR_Y - 0.130, 0.156, 0.208, zc, 0.058), (REAR_Y - 0.090, 0.176, 0.214, zc, 0.066),
        (REAR_Y - 0.030, 0.196, 0.222, zc, 0.080), (REAR_Y + 0.060, 0.204, 0.226, zc + 0.004, 0.090),
        (REAR_Y + 0.082, 0.200, 0.220, zc + 0.008, 0.096),
    ]
    rings = []
    for y, w, h, z, r in sections:
        pts = core.rounded_rect(w, h, r, 6, (0.0, z))
        rings.append(np.stack([pts[:, 0], np.full(len(pts), y), pts[:, 1]], axis=1))
    parts = [core.loft("case", rings, mat, sharp_angle=38.0)]
    # ring of nuts that holds the nose cone
    ny = NOSE_Y + 0.078
    parts += _hexes("nose_nut", [(0.074 * math.cos(a), ny, zc + 0.004 + 0.088 * math.sin(a)) for a in np.linspace(0.3, 0.3 + core.TAU, 7, endpoint=False)],
                    (0, -1, 0), M("zinc"), 0.013, 0.007)
    # stiffening ribs along the gear case
    rib_y0, rib_y1 = NOSE_Y + 0.112, REAR_Y - 0.100
    for sx in (-1, 1):
        for dz in (-0.060, -0.020, 0.020, 0.060):
            parts.append(core.box("rib", (0.014, rib_y1 - rib_y0, 0.006), (sx * 0.078, (rib_y0 + rib_y1) / 2, zc + dz), mat, 0.0015))
    for dx in (-0.040, 0.0, 0.040):
        parts.append(core.box("rib_top", (0.006, rib_y1 - rib_y0, 0.012), (dx, (rib_y0 + rib_y1) / 2, zc + 0.104), mat, 0.0015))
    # differential: a drum across the car, with a cover and a domed axle-tube seat on each side
    parts.append(core.cylinder("diff", 0.100, 0.232, (0.0, REAR_Y, AXLE_Z), X, 40, mat, 0.012))
    for sx in (-1, 1):
        cover = [(0.0, 0.142), (0.040, 0.142), (0.060, 0.134), (0.066, 0.124), (0.086, 0.124), (0.088, 0.122), (0.088, 0.116), (0.0, 0.116)]
        parts.append(core.revolve("side_cover", cover, 32, (sx, 0, 0), (0.0, REAR_Y, AXLE_Z), mat))
        parts += _hexes("cover_nut", [(sx * 0.124, REAR_Y + 0.077 * math.cos(a), AXLE_Z + 0.077 * math.sin(a))
                                      for a in np.linspace(0.2, 0.2 + core.TAU, 8, endpoint=False)], (sx, 0, 0), M("zinc"), 0.012, 0.006)
    # oil filler and drain plugs
    parts += _hexes("filler_plug", [(0.0865, REAR_Y - 0.150, zc + 0.040)], X, M("steel"), 0.017, 0.006)
    parts += _hexes("drain_plug", [(0.0, REAR_Y - 0.060, zc - 0.111), (0.0, REAR_Y - 0.170, zc - 0.104)], (0, 0, -1), M("steel"), 0.017, 0.006)
    # bell housing: an open bell around the clutch, its mouth is the plane where the engine bolts on
    bell = [(0.0, REAR_Y + 0.070), (0.100, REAR_Y + 0.070), (0.118, REAR_Y + 0.090), (0.140, FLANGE_Y - 0.032), (0.150, FLANGE_Y - 0.014),
            (0.158, FLANGE_Y - 0.012), (0.158, FLANGE_Y), (0.142, FLANGE_Y), (0.142, FLANGE_Y - 0.014), (0.132, FLANGE_Y - 0.034),
            (0.108, REAR_Y + 0.100), (0.0, REAR_Y + 0.096)]
    parts.append(core.revolve("bell", bell, 44, Y, (0.0, 0.0, CRANK_Z), mat, sharp_angle=38.0))
    # clutch release bearing and input shaft, down in the bell
    inner = [(0.0, FLANGE_Y - 0.024), (0.0105, FLANGE_Y - 0.024), (0.0105, FLANGE_Y - 0.046), (0.027, FLANGE_Y - 0.046), (0.031, FLANGE_Y - 0.049),
             (0.031, FLANGE_Y - 0.058), (0.045, FLANGE_Y - 0.060), (0.045, REAR_Y + 0.094), (0.0, REAR_Y + 0.094)]
    parts.append(core.revolve("input_shaft", inner, 20, Y, (0.0, 0.0, CRANK_Z), M("steel")))
    # four bosses for the engine studs and bolts, and radial ribs on the bell
    for ang in (0.62, math.pi - 0.62, math.pi + 0.50, -0.50):
        px, pz = 0.150 * math.cos(ang), CRANK_Z + 0.150 * math.sin(ang)
        parts.append(core.cylinder("stud_boss", 0.0125, 0.030, (px, FLANGE_Y - 0.015, pz), Y, 12, mat, 0.002))
        parts += _hexes("stud_nut", [(px, FLANGE_Y - 0.030, pz)], (0, -1, 0), M("zinc"), 0.017, 0.008)
    for ang in np.linspace(0.0, core.TAU, 10, endpoint=False) + 0.16:
        rib = core.box("bell_rib", (0.005, 0.064, 0.012), (0.0, REAR_Y + 0.118, 0.1375), mat)
        core.rotated(rib, X, 0.47, (0.0, REAR_Y + 0.118, 0.1375))
        core.rotated(rib, Y, ang)
        core.moved(rib, (0.0, 0.0, CRANK_Z))
        parts.append(rib)
    # starter motor with its solenoid, on the right
    sx, sz = -0.118, CRANK_Z + 0.128
    parts.append(core.cylinder("starter", 0.0370, 0.140, (sx, FLANGE_Y - 0.090, sz), Y, 24, M("black_satin"), 0.004))
    parts.append(core.cylinder("starter_nose", 0.0300, 0.024, (sx, FLANGE_Y - 0.012, sz), Y, 20, mat, 0.003))
    parts.append(core.cylinder("starter_end", 0.0320, 0.016, (sx, FLANGE_Y - 0.166, sz), Y, 20, M("steel"), 0.004))
    parts.append(core.cylinder("solenoid", 0.0210, 0.086, (sx - 0.006, FLANGE_Y - 0.078, sz + 0.054), Y, 18, M("steel"), 0.003))
    parts.append(core.cylinder("solenoid_cap", 0.0190, 0.012, (sx - 0.006, FLANGE_Y - 0.127, sz + 0.054), Y, 16, M("plastic_black"), 0.003))
    parts += _hexes("solenoid_post", [(sx - 0.006 + dx, FLANGE_Y - 0.133, sz + 0.054) for dx in (-0.009, 0.009)], (0, -1, 0), M("brass"), 0.008, 0.008)
    # clutch release lever, on the left
    parts.append(core.cylinder("clutch_shaft", 0.0085, 0.030, (0.150, FLANGE_Y - 0.062, CRANK_Z + 0.062), X, 10, M("steel")))
    lever = _link_outline((FLANGE_Y - 0.062, CRANK_Z + 0.062), 0.014, (FLANGE_Y - 0.080, CRANK_Z + 0.122), 0.009, 10)
    parts.append(core.extrude("clutch_lever", lever, 0.009, X, (0.167, 0.0, 0.0), M("steel_dark"), bevel_width=0.002))
    parts.append(core.cylinder("clutch_cable_pin", 0.0045, 0.022, (0.167, FLANGE_Y - 0.080, CRANK_Z + 0.122), X, 8, M("steel")))
    # gear-shift shaft with the coupling for the rod that runs inside the tunnel (inside the frame hump when assembled)
    parts.append(core.cylinder("shift_shaft", 0.0075, 0.040, (0.0, NOSE_Y - 0.018, zc + 0.022), Y, 10, M("steel")))
    parts.append(core.box("shift_coupling", (0.024, 0.026, 0.024), (0.0, NOSE_Y - 0.046, zc + 0.022), M("steel_dark"), 0.003))
    parts += _hexes("shift_screw", [(0.0, NOSE_Y - 0.046, zc + 0.034)], Z, M("zinc"), 0.008, 0.005)
    # front mount: rubber block between the nose cone and the frame fork
    hump_end = TT[1] + TT_R - 0.006
    parts.append(core.box("front_mount_plate", (0.090, NOSE_Y - hump_end, 0.060), (0.0, (NOSE_Y + hump_end) / 2, zc - 0.045), M("steel_dark"), 0.001))
    parts.append(core.box("front_mount_rubber", (0.070, 0.030, 0.034), (0.0, NOSE_Y + 0.015, zc - 0.051), M("rubber_seal"), 0.004))
    # rear carrier: a pressed bar bolted to the two horns of the fork, with a rubber mount each side of the bell
    cy = D.FRAME_FORK_END_Y - 0.020
    bar = core.fillet_polyline(np.array([(-HORN_X, cy, 0.2465), (-0.118, cy, 0.2465), (-0.088, cy, 0.178), (0.088, cy, 0.178),
                                         (0.118, cy, 0.2465), (HORN_X, cy, 0.2465)]), 0.020, 4)
    parts.append(core.sweep("carrier", bar, core.rounded_rect(0.012, 0.044, 0.004, 3), M("black_satin"), up=Z, fixed_up=True))
    for sx in (-1, 1):
        parts += _hexes("carrier_bolt", [(sx * (HORN_X - 0.004), cy, 0.2525)], Z, M("zinc"), 0.017, 0.008)
        bell_r = 0.118 + (cy - (REAR_Y + 0.090)) * 0.022 / (FLANGE_Y - 0.032 - REAR_Y - 0.090)
        bx = sx * 0.062
        bz = CRANK_Z - math.sqrt(max(bell_r ** 2 - bx ** 2, 0.0))
        parts.append(core.cylinder("mount_rubber", 0.021, bz - 0.184 + 0.004, (bx, cy, (bz + 0.004 + 0.184) / 2), Z, 16, M("rubber_seal"), 0.003))
    return core.join("transaxle", parts)


def _axle_tube():
    """Left swing-axle tube: trumpet at the gearbox with its boot, bearing housing and shaft end at the wheel."""
    origin = (0.0, REAR_Y, AXLE_Z)
    barrel_x0 = PLATE_X + 0.0034
    trumpet = [(0.0, barrel_x0 + 0.004), (0.0225, barrel_x0 + 0.004), (0.0225, 0.300), (0.0260, 0.262), (0.0360, 0.215), (0.0520, 0.172),
               (0.0580, 0.152), (0.0580, 0.143), (0.0, 0.143)]
    parts = [core.revolve("axle_tube", trumpet, 24, X, origin, M("black_satin"), sharp_angle=45.0)]
    parts.append(_bellows("boot", 0.139, 0.243, 0.066, 0.034, 4, 0.010, origin, X, M("rubber_seal")))
    for x, r in ((0.143, 0.0675), (0.2385, 0.0355)):
        parts.append(core.tube("boot_clamp", r + 0.0018, r - 0.002, 0.007, (x, REAR_Y, AXLE_Z), X, 28, M("steel"), 0.0008))
    # bearing housing: barrel, square flange bolted to the brake backing plate
    parts.append(core.cylinder("bearing_housing", 0.039, PLATE_R - 0.012 - barrel_x0, ((barrel_x0 + PLATE_R - 0.012) / 2, REAR_Y, AXLE_Z), X, 26, M("steel_dark"), 0.004))
    parts.append(core.extrude("bearing_flange", core.rounded_rect(0.098, 0.098, 0.018, 4), 0.0117, X, (PLATE_R - 0.0062, REAR_Y, AXLE_Z), M("steel_dark"), bevel_width=0.002))
    parts += _hexes("flange_bolt", [(PLATE_R - 0.012, REAR_Y + sy * 0.035, AXLE_Z + sz * 0.035) for sy in (-1, 1) for sz in (-1, 1)],
                    (-1, 0, 0), M("zinc"), 0.014, 0.007)
    tip = WX_R + STUB_TIP
    shaft = [(0.0, tip), (0.0105, tip), (0.0125, tip - 0.003), (0.0125, PLATE_R - 0.001), (0.0, PLATE_R - 0.001)]
    parts.append(core.revolve("axle_shaft", shaft, 16, X, origin, M("steel")))
    # inner end of the shaft: the flat spade that slips into the differential side gear (hidden when assembled)
    parts.append(core.cylinder("axle_shaft_in", 0.0135, 0.030, (0.131, REAR_Y, AXLE_Z), X, 14, M("steel")))
    parts.append(core.box("axle_spade", (0.030, 0.012, 0.030), (0.105, REAR_Y, AXLE_Z), M("steel"), 0.002))
    # lug for the lower eye of the damper, clamped on the tube
    lug_x = SHOCK_R_X + 0.030
    parts.append(core.box("shock_lug", (0.014, 0.076, 0.070), (lug_x, REAR_Y + 0.032, AXLE_Z - 0.018), M("steel_dark"), 0.003))
    parts.append(core.cylinder("shock_pin", 0.0072, 0.052, (SHOCK_R_X + 0.004, SHOCK_R_BOT[1], SHOCK_R_BOT[2]), X, 10, M("steel")))
    parts += _hexes("shock_nut", [(SHOCK_R_X - 0.018, SHOCK_R_BOT[1], SHOCK_R_BOT[2])], (-1, 0, 0), M("zinc"), 0.014, 0.008)
    return parts


def _spring_plate():
    """Left spring plate: splined hub on the torsion bar, tapered blade, three bolts to the bearing housing."""
    y0, z0 = TT[1], TT[2]
    r_hub = 0.034
    end_h = 0.046
    front = core.arc(r_hub, math.pi / 2, 1.5 * math.pi, 10, (y0, z0))
    outline = np.concatenate([front, [(REAR_Y - 0.036, AXLE_Z - end_h), (REAR_Y + 0.046, AXLE_Z - end_h),
                                      (REAR_Y + 0.046, AXLE_Z + end_h), (REAR_Y - 0.036, AXLE_Z + end_h)]])
    outline = core.fillet_polyline(outline, [0.0] * 10 + [0.03, 0.012, 0.012, 0.03], 4, closed=True)
    holes = [core.circle(0.0150, 16, (y0, z0))[::-1], core.circle(0.0268, 20, (REAR_Y, AXLE_Z))[::-1]]
    parts = [core.extrude("spring_plate", outline, 0.006, X, (PLATE_X, 0.0, 0.0), M("steel_dark"), holes)]
    parts.append(core.tube("plate_hub", r_hub + 0.002, 0.0150, 0.010, (PLATE_X, y0, z0), X, 24, M("steel_dark"), 0.002))
    parts.append(core.tube("rubber_out", 0.040, 0.0165, 0.011, (PLATE_X + 0.0105, y0, z0), X, 24, M("rubber_seal"), 0.003))
    parts += _hexes("plate_bolt", [(PLATE_X - 0.003, REAR_Y + 0.037 * math.cos(a), AXLE_Z + 0.037 * math.sin(a))
                                   for a in (math.radians(90), math.radians(150), math.radians(210))], (-1, 0, 0), M("zinc"), 0.017, 0.008)
    return parts


# ======================================================================================================================
def _audit(parts):
    """Check every shell of every part: closed, normals pointing out, nothing under the ground clearance."""
    shells = 0
    for part in parts:
        for obj in part.objects:
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bm.faces.ensure_lookup_table()
            seen = set()
            loose = sum(1 for e in bm.edges if not e.is_manifold)
            inverted = 0
            for face in bm.faces:
                if face.index in seen:
                    continue
                stack, volume = [face], 0.0
                seen.add(face.index)
                while stack:
                    f = stack.pop()
                    v0 = f.verts[0].co
                    for k in range(1, len(f.verts) - 1):
                        volume += v0.dot(f.verts[k].co.cross(f.verts[k + 1].co)) / 6.0
                    for e in f.edges:
                        for g in e.link_faces:
                            if g.index not in seen:
                                seen.add(g.index)
                                stack.append(g)
                shells += 1
                if volume < 0:
                    inverted += 1
            low = min((v.co.z for v in bm.verts), default=1.0)
            bm.free()
            notes = []
            if loose:
                notes.append(f"{loose} open or shared edges")
            if inverted:
                notes.append(f"{inverted} shells with normals pointing in")
            if low < 0.150 - 1e-4:
                notes.append(f"lowest point {low:.3f} m is under the ground clearance")
            if notes:
                print(f"AUDIT {part.id}: " + "; ".join(notes), flush=True)
    print(f"AUDIT chassis: {shells} shells checked in {len(parts)} parts", flush=True)


def build(reg: core.Registry):
    kp_right = (-KP_AXIS[0], KP_AXIS[1], KP_AXIS[2])
    # ---------------------------------------------------------------- chassis
    reg.add("platform_chassis", "chassis", "Plataforma (túnel e garfo)", "Platform backbone (tunnel and fork)", _platform(),
            info_pt="Espinha do carro: túnel central, cabeça do chassi na frente e garfo atrás, que abraça o câmbio. O tubo transversal guarda as barras de torção traseiras.",
            info_en="The car's backbone: central tunnel, frame head at the front and a fork at the rear that cradles the gearbox. The cross tube houses the rear torsion bars.")
    reg.add("floor_pan_left", "chassis", "Assoalho esquerdo", "Left floor pan", _floor_pan(1),
            info_pt="Metade do assoalho, estampada com nervuras para ficar rígida. A carroceria é aparafusada na borda.",
            info_en="Half of the floor, pressed with ribs for stiffness. The body is bolted along its rim.")
    reg.add("floor_pan_right", "chassis", "Assoalho direito", "Right floor pan", _floor_pan(-1),
            info_pt="Metade do assoalho, estampada com nervuras. A bandeja da bateria fica atrás, sob o banco traseiro.",
            info_en="Half of the floor, pressed with ribs. The battery tray is at the back, under the rear seat.")
    reg.add("fuel_tank", "chassis", "Tanque de combustível", "Fuel tank", _fuel_tank(),
            info_pt="Fica no porta-malas dianteiro, sobre o eixo. Abastece-se com o capô aberto; a coluna de direção passa por baixo dele.",
            info_en="Sits in the front luggage compartment, above the axle. It is filled with the hood open; the steering column passes under it.")
    reg.add("battery", "chassis", "Bateria", "Battery", _battery(),
            info_pt="Fica sob o banco traseiro, do lado direito, presa por uma cinta à bandeja do assoalho.",
            info_en="Sits under the rear seat, on the right, strapped to the tray in the floor.")
    # ---------------------------------------------------------------- front axle
    reg.add("front_axle_beam", "mechanical", "Eixo dianteiro (tubos das barras de torção)", "Front axle beam (torsion-bar tubes)", _axle_beam(),
            info_pt="Dois tubos transversais guardam as barras de torção em feixe. As torres nas pontas seguram os amortecedores.",
            info_en="Two cross tubes house the laminated torsion bars. The towers at their ends hold the dampers.")
    arms = _torsion_arms()
    knuckle = _knuckle()
    arm_pivot = (TUBE_END, BEAM_Y, (Z_UP + Z_LO) / 2)
    arms_r, knuckle_r = _mirror_all(arms), _mirror_all(knuckle)
    for side, pt, en, objs_a, objs_k in (("left", "esquerd", "Left", arms, knuckle), ("right", "direit", "Right", arms_r, knuckle_r)):
        s = 1 if side == "left" else -1
        reg.add(f"torsion_arms_{side}", "mechanical", f"Braços arrastados {pt}os", f"{en} trailing arms", core.join(f"torsion_arms_{side}", objs_a),
                (s * arm_pivot[0], arm_pivot[1], arm_pivot[2]), X,
                "Os braços superior e inferior giram nas pontas dos tubos e torcem as barras de torção. O suporte entre eles leva o pino-mestre.",
                "The upper and lower arms turn in the tube ends and twist the torsion bars. The link between them carries the king pin.")
        reg.add(f"steering_knuckle_{side}", "mechanical", f"Manga de eixo {pt}a", f"{en} steering knuckle", core.join(f"steering_knuckle_{side}", objs_k),
                (s * K0[0], K0[1], K0[2]), tuple(KP_AXIS) if s > 0 else kp_right,
                "Gira no pino-mestre para esterçar a roda; a ponta de eixo leva os rolamentos do tambor. Inclinação do pino-mestre: 4°20′.",
                "Swivels on the king pin to steer the wheel; the stub axle carries the drum bearings. King-pin inclination: 4°20′.")
    shock_f = _shock("front_shock_left", SHOCK_F_BOT, SHOCK_F_TOP, True)
    for side, pt, en, obj in (("left", "esquerdo", "Left", shock_f), ("right", "direito", "Right", core.mirrored(shock_f, "front_shock_right"))):
        reg.add(f"front_shock_{side}", "mechanical", f"Amortecedor dianteiro {pt}", f"{en} front damper", obj,
                info_pt="Amortecedor telescópico entre a torre do eixo e o braço inferior.",
                info_en="Telescopic damper between the axle tower and the lower arm.")
    bar_y, bar_z = BEAM_Y - TUBE_R - 0.030, Z_LO - 0.034
    bx = KP_X - 0.0645
    half = core.fillet_polyline(np.array([(bx, AXLE_Y - 0.055, bar_z), (bx, bar_y, bar_z), (0.0, bar_y, bar_z)]), 0.035, 6)
    path = np.concatenate([half, half[-2::-1] * np.array([-1.0, 1.0, 1.0])])
    stab = [core.pipe("stabilizer_bar", path, 0.0062, M("steel_dark"), 10)]
    for s in (-1, 1):
        stab.append(core.cylinder("stab_rubber", 0.0125, 0.030, (s * bx, AXLE_Y - 0.072, bar_z), Y, 12, M("rubber_seal"), 0.002))
        stab.append(core.box("stab_clamp", (0.032, 0.022, 0.004), (s * bx, AXLE_Y - 0.072, bar_z + 0.0125), M("zinc"), 0.001))
        stab.append(core.box("stab_clamp_lo", (0.032, 0.022, 0.004), (s * bx, AXLE_Y - 0.072, bar_z - 0.0125), M("zinc"), 0.001))
    reg.add("stabilizer_bar", "mechanical", "Barra estabilizadora", "Anti-roll bar", core.join("stabilizer_bar", stab),
            info_pt="Liga os dois braços inferiores e reduz a inclinação da carroceria nas curvas.",
            info_en="Links the two lower arms and reduces body roll in corners.")
    # ---------------------------------------------------------------- steering
    reg.add("steering_box", "mechanical", "Caixa de direção", "Steering box", _steering_box(),
            info_pt="Sem-fim e rolete: transforma o giro da coluna no vaivém do braço pitman. Relação total de 14,34:1.",
            info_en="Worm and roller: turns the column's rotation into the swing of the drop arm. Overall ratio 14.34:1.")
    ball_l = PITMAN_TIP + np.array([0.017, 0.0, 0.0])
    ball_r = PITMAN_TIP + np.array([-0.017, 0.0, 0.0])
    reg.add("tie_rod_left", "mechanical", "Barra de direção esquerda (curta)", "Left tie rod (short)", _tie_rod("tie_rod_left", ball_l, TIE_END),
            info_pt="Leva o movimento do braço pitman à manga de eixo. O comprimento da barra ajusta a convergência.",
            info_en="Carries the drop arm's movement to the knuckle. The rod's length sets the toe-in.")
    tie_end_r = TIE_END * np.array([-1.0, 1.0, 1.0])
    reg.add("tie_rod_right", "mechanical", "Barra de direção direita (longa)", "Right tie rod (long)", _tie_rod("tie_rod_right", ball_r, tie_end_r),
            info_pt="Atravessa o carro por trás do eixo e esterça a roda direita junto com a esquerda.",
            info_en="Crosses the car behind the axle beam and steers the right wheel together with the left one.")
    t = 0.26
    rod_point = np.array([ball_r[0] + (tie_end_r[0] - ball_r[0]) * t, ball_r[1] + (tie_end_r[1] - ball_r[1]) * t, TIE_Z])
    reg.add("steering_damper", "mechanical", "Amortecedor de direção", "Steering damper", _steering_damper(rod_point),
            info_pt="Amortecedor horizontal que filtra os trancos da roda antes de chegarem ao volante.",
            info_en="Horizontal damper that absorbs wheel kicks before they reach the steering wheel.")
    reg.add("steering_shaft_lower", "mechanical", "Eixo inferior da coluna de direção", "Lower steering shaft", _steering_shaft(),
            tuple(BOX), tuple(COLUMN),
            "Liga a coluna à caixa de direção. A junta de borracha isola a vibração que vem das rodas.",
            "Joins the column to the steering box. The rubber coupling isolates the vibration coming from the wheels.")
    reg.add("brake_master_cylinder", "mechanical", "Cilindro-mestre de freio", "Brake master cylinder", _master_cylinder(),
            info_pt="Transforma a força do pedal em pressão hidráulica para os quatro tambores.",
            info_en="Turns pedal force into hydraulic pressure for the four drums.")
    # ---------------------------------------------------------------- rear
    reg.add("transaxle", "mechanical", "Câmbio e diferencial (transeixo)", "Gearbox and differential (transaxle)", _transaxle(),
            info_pt="Quatro marchas e o diferencial numa só carcaça, presa ao garfo do chassi. O motor é aparafusado na caixa seca.",
            info_en="Four gears and the differential in one housing, held by the frame fork. The engine bolts to the bell housing.")
    tube = _axle_tube()
    plate = _spring_plate()
    shock_r = _shock("rear_shock_left", SHOCK_R_BOT, SHOCK_R_TOP, False)
    tube_r, plate_r = _mirror_all(tube), _mirror_all(plate)
    for side, pt, en in (("left", "esquerd", "Left"), ("right", "direit", "Right")):
        s = 1 if side == "left" else -1
        objs_t = tube if s > 0 else tube_r
        objs_p = plate if s > 0 else plate_r
        reg.add(f"axle_tube_{side}", "mechanical", f"Trombeta do semieixo {pt}o", f"{en} swing-axle tube", core.join(f"axle_tube_{side}", objs_t),
                (s * 0.125, REAR_Y, AXLE_Z), Y,
                "O semieixo oscilante gira dentro da trombeta, que balança junto ao diferencial. A coifa de borracha veda a articulação.",
                "The swing-axle shaft turns inside the tube, which pivots at the differential. A rubber boot seals the joint.")
        reg.add(f"spring_plate_{side}", "mechanical", f"Facão {pt}o (barra de torção traseira)", f"{en} spring plate (rear torsion bar)",
                core.join(f"spring_plate_{side}", objs_p), (s * PLATE_X, TT[1], TT[2]), X,
                "Chapa de aço-mola que liga a barra de torção à trombeta. Com a roda descarregada, fica a 17°30′.",
                "Spring-steel plate that joins the torsion bar to the axle tube. With the wheel unladen it sits at 17°30′.")
        reg.add(f"rear_shock_{side}", "mechanical", f"Amortecedor traseiro {pt}o", f"{en} rear damper",
                shock_r if s > 0 else core.mirrored(shock_r, "rear_shock_right"),
                info_pt="Amortecedor telescópico entre o braço do chassi e a ponta da trombeta.",
                info_en="Telescopic damper between the frame bracket and the outer end of the axle tube.")
    mine = [p for p in reg if p.group in ("chassis", "mechanical") and not p.id.startswith(("brake_drum", "brake_plate"))]
    _audit(mine)
