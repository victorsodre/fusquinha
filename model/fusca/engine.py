"""Engine: the air-cooled 1,192 cc flat four (34 hp, 77 x 64 mm) of the 1965 VW 1200, with its exhaust.

Everything is drawn in an engine frame and moved to the car at the end:
    origin = crankshaft axis at the gearbox mating plane, +x car left, +y towards the rear, +z up.
The flywheel faces the gearbox (front, y = 0) and the crankshaft pulley faces the rear of the car.
Layout seen from behind the car, as on the real engine: the black fan housing stands across the front, the
generator lies on its pedestal to the RIGHT of the crankshaft (so the belt runs at a slant), the carburettor and
its oil-bath air cleaner sit left of the generator on the T-shaped manifold, the distributor and fuel pump are at
the lower left, the oil filler at the right. The transverse muffler hangs behind and below the pulley.

OFFICIAL numbers used: bore and stroke (datums), fan speed 1.8 x crankshaft (pulley ratio). Every other size is
an estimate read from photographs of 1961-65 engines and fitted into the envelope given by fusca/datums.py.

Parts never share space: pipes and hoses end face to face on their unions, and whatever goes through a cover
plate has its own hole. Two development aids, triggered by the name of the preview output folder (FUSCA_TAG):
    "engine-check"  prints every pair of parts whose surfaces cross;
    "engine-under"  turns the engine upside down so the underside can be photographed above the studio floor.
"""
from __future__ import annotations

import math
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix
from mathutils.bvhtree import BVHTree

from . import core, datums as D, materials
from .materials import M

materials.PALETTE.setdefault("ceramic", ("#ECE9E0", 0.30, 0.0, {}))     # spark-plug insulators

# ---------------------------------------------------------------------------------------------------------------------
# envelope (from the shared datums) and the engine's own layout, all in the engine frame
# ---------------------------------------------------------------------------------------------------------------------
FL, CZ = D.ENGINE_FLANGE_Y, D.CRANK_Z
OFF = np.array([0.0, FL, CZ])
BOTTOM = D.ENGINE_BOTTOM_Z - CZ          # sump plate, about -0.155
TOP = D.ENGINE_TOP_Z - CZ                # top of the air cleaner, about +0.420
REAR = D.ENGINE_REAR_Y - FL              # rear face of the muffler, about +0.535
TIP_X, TIP_Z, TIP_Y = D.EXHAUST_TIP_X, D.EXHAUST_TIP_Z - CZ, 2.030 - FL

GAP = 0.0002                             # parts that touch are drawn this far apart
CB = BOTTOM + 0.007                      # underside of the case (the strainer cover and its nuts hang below)
CYL = {1: (0.137, 0.249), -1: (0.113, 0.225)}     # cylinder centres along y; the right bank sits further forward
X_SEAT, X_DECK, X_HEAD, X_ROCK = 0.108, 0.203, 0.262, 0.3055   # case face, head joint, rocker box, cover joint
XG, ZG = -0.075, 0.2332                  # generator / fan axis, right of the crankshaft
YB = 0.382                               # plane of the belt
RC, RG = 0.0837, 0.0465                  # belt pitch radii on the crankshaft and generator pulleys (ratio 1.8)
XC, YM, Z_RUN, Z_CARB = 0.022, 0.200, 0.140, 0.210   # carburettor axis, manifold run height, carburettor flange
SH_Y0, SH_Y1, SH_A, SH_B, SH_ZC, SH_ZB, SH_XI = 0.060, 0.147, 0.268, 0.205, 0.150, 0.090, 0.110   # fan housing
Y_LEAD = SH_Y1 + 0.0105                  # ignition leads run along the back of the fan housing
WALL_Y = 0.324                           # step of the rear cover plate, just behind the heads
MUF_R = 0.068
MUF_Y, MUF_Z, MUF_HALF = REAR - MUF_R, BOTTOM + 0.009 + MUF_R, 0.300
HX_X, HX_Z, HX_R = 0.200, -0.121, 0.033  # heat exchanger axis and radius
HOSE_R, HOSE_X, HOSE_Y = 0.0165, 0.180, 0.352     # heater hoses and where they go down through the rear plate
PLUG_TILT = math.radians(52.0)
TIN_TOP = [(0.1050, 0.0882), (0.1062, 0.0870), (0.1090, 0.0862), (0.2000, 0.0862), (0.2620, 0.0800), (0.3000, 0.0760),
           (0.3120, 0.0740), (0.3950, 0.0740), (0.3980, 0.0820)]       # cylinder cover plate, section across the car
SIDE = {1: "left", -1: "right"}


# ---------------------------------------------------------------------------------------------------------------------
# small local helpers
# ---------------------------------------------------------------------------------------------------------------------
def _section(points, plane, c):
    p = np.asarray(points, dtype=float)
    k = np.full(len(p), float(c))
    if plane == "xz":
        return np.stack([p[:, 0], k, p[:, 1]], axis=1)
    if plane == "yz":
        return np.stack([k, p[:, 0], p[:, 1]], axis=1)
    if plane == "xy":
        return np.stack([p[:, 0], p[:, 1], k], axis=1)
    raise ValueError(plane)


def prism(name, points, plane, lo, hi, mat, bevel=0.0, sharp=35.0):
    """Extrude a closed outline drawn in `plane` ("xz", "yz" or "xy") between two values of the third axis."""
    obj = core.loft(name, [_section(points, plane, lo), _section(points, plane, hi)], M(mat), closed_v=True, cap=True,
                    sharp_angle=sharp)
    if bevel > 0:
        core.bevel(obj, bevel, 2, 30.0)
    return obj


def rrect(cx, cy, w, h, r, n=4):
    return core.rounded_rect(w, h, r, n, (cx, cy))


def frame(origin, zdir, xhint=(1.0, 0.0, 0.0)):
    """Right-handed frame (u, v, d, origin) whose third axis is `zdir`."""
    d = np.asarray(zdir, dtype=float)
    d = d / np.linalg.norm(d)
    h = np.asarray(xhint, dtype=float)
    u = h - d * float(h @ d)
    if np.linalg.norm(u) < 1e-6:
        u = np.cross(d, (0.0, 1.0, 0.0))
    u = u / np.linalg.norm(u)
    return u, np.cross(d, u), d, np.asarray(origin, dtype=float)


def place(obj, fr):
    """Move an object built along its local +Z into a frame."""
    u, v, d, o = fr
    return core.transform(obj, matrix=Matrix(((u[0], v[0], d[0], o[0]), (u[1], v[1], d[1], o[1]), (u[2], v[2], d[2], o[2]),
                                              (0.0, 0.0, 0.0, 1.0))))


def at(fr, x, y, z):
    u, v, d, o = fr
    return o + u * x + v * y + d * z


def lathe_z(name, profile, mat, segments=24):
    """Lathe a (radius, height) profile around the local Z axis (to be placed in a frame afterwards)."""
    return core.revolve(name, profile, segments, core.Z, (0.0, 0.0, 0.0), M(mat))


def hose(name, points, radius, mat, segments=8, smooth=5, corrugated=0.0):
    path = core.catmull_rom(np.asarray(points, dtype=float), smooth)
    if corrugated:
        radii = radius + corrugated * np.where(np.arange(len(path)) % 2 == 0, 1.0, -1.0)
        radii[[0, 1, -2, -1]] = radius
        return core.pipe(name, path, radius, M(mat), segments, radii=radii)
    return core.pipe(name, path, radius, M(mat), segments)


def cut(obj, cutter):
    mod = obj.modifiers.new("cut", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter
    core.apply_modifiers(obj)
    bpy.data.objects.remove(cutter, do_unlink=True)
    return obj


def heal(obj):
    """Tidy a mesh after boolean cuts: merge hairline gaps, drop slivers, close pinholes, face outwards."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-5)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges)
    edges = [e for e in bm.edges if e.is_boundary]
    if edges:
        bmesh.ops.holes_fill(bm, edges=edges, sides=8)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


def inset(polygon, distance):
    """Offset a counter-clockwise outline inwards."""
    p = np.asarray(polygon, dtype=float)
    e1 = p - np.roll(p, 1, axis=0)
    e2 = np.roll(p, -1, axis=0) - p
    e1 /= np.linalg.norm(e1, axis=1, keepdims=True)
    e2 /= np.linalg.norm(e2, axis=1, keepdims=True)
    n1 = np.stack([-e1[:, 1], e1[:, 0]], axis=1)
    n2 = np.stack([-e2[:, 1], e2[:, 0]], axis=1)
    b = n1 + n2
    b /= np.maximum(np.linalg.norm(b, axis=1, keepdims=True), 1e-9)
    cos_half = np.clip((b * n1).sum(axis=1, keepdims=True), 0.5, 1.0)
    return p + b * distance / cos_half


def plug_frame(s, yc):
    """Frame of a spark plug: it starts in the head and leans outwards."""
    return frame((s * 0.214, yc, 0.046), (s * math.sin(PLUG_TILT), 0.0, math.cos(PLUG_TILT)), (0.0, 1.0, 0.0))


def tin_height(x):
    """Top surface of the cylinder cover plate at a distance x from the car's centre line."""
    xs, zs = zip(*TIN_TOP[2:])
    return float(np.interp(abs(x), xs, zs))


def plug_seal_frame(s, yc):
    """Where a spark plug comes through the cover plate: a frame lying on the plate."""
    u, v, d, o = plug_frame(s, yc)
    t = 0.05
    for _ in range(20):                     # walk along the plug until it meets the plate
        p = o + d * t
        t += (tin_height(p[0]) - p[2]) / d[2] * 0.8
    p = o + d * t
    slope = (tin_height(abs(p[0]) + 0.004) - tin_height(abs(p[0]) - 0.004)) / 0.008
    return frame(p, (-s * slope, 0.0, 1.0), (0.0, 1.0, 0.0))


_a, _b = math.sin(math.radians(18.0)), math.sin(math.radians(6.0))
DIST_FRAME = frame((0.080, 0.305, 0.099), (_a, _b, math.sqrt(1.0 - _a * _a - _b * _b)), (0.0, -1.0, 0.0))
DIST_TOWER_R, DIST_TOWER_TOP = 0.0185, 0.142
COIL_FRAME = frame((0.102, SH_Y1 + 0.030, 0.182), (0.728, 0.0, 0.685), (0.0, -1.0, 0.0))


# ---------------------------------------------------------------------------------------------------------------------
# crankcase, sump cover, flywheel
# ---------------------------------------------------------------------------------------------------------------------
def crankcase():
    alu = "alu_cast"
    half = [(0.070, CB), (0.097, CB + 0.030), (X_SEAT, -0.080), (X_SEAT, 0.078), (0.086, 0.101), (0.040, 0.106)]
    outline = core.fillet_polyline([(-0.070, CB)] + half + [(-x, z) for x, z in half[::-1]][:-1], 0.010, 4, closed=True)
    body = prism("case_body", outline, "xz", 0.036, 0.360, alu)
    for s in (1, -1):                      # the four bores that take the cylinders
        for yc in CYL[s]:
            cut(body, core.cylinder("cut_bore", 0.0425, 0.060, (s * 0.090, yc, 0.0), core.X, 28))
    heal(body)
    core.bevel(body, 0.004, 2, 30.0, harden=False)
    core.shade(body, True, 25.0)           # flat faces stay flat next to the chamfers
    objs = [body]
    # flywheel housing: an open cup towards the gearbox
    objs.append(core.revolve("case_bell", [(0.0, 0.030), (0.138, 0.030), (0.138, 0.0), (0.152, 0.0), (0.152, 0.030),
                                           (0.146, 0.0365), (0.0, 0.0365)], 64, core.Y, (0, 0, 0), M(alu)))
    for ang in (38.0, 142.0, 218.0, 322.0):
        a = math.radians(ang)
        objs.append(core.bolt("case_stud", 0.009, 0.004, 0.007, (0.145 * math.cos(a), 0.0365, 0.145 * math.sin(a)),
                              core.Y, M("zinc")))
    # pulley end: seal boss and oil-pump cover
    objs.append(core.cylinder("case_seal", 0.040, 0.0035, (0.0, 0.36175, 0.0), core.Y, 32, M(alu), chamfer=0.001))
    objs.append(core.cylinder("case_pump", 0.034, 0.0045, (0.0, 0.36225, -0.094), core.Y, 28, M(alu), chamfer=0.001))
    # the four cylinder seats
    for s in (1, -1):
        for yc in CYL[s]:
            objs.append(core.tube("case_seat", 0.0505, 0.0432, 0.005, (s * (X_SEAT + 0.0015), yc, 0.0), core.X, 28, M(alu)))
            for dy in (-0.020, 0.020):     # bosses where the pushrod tubes enter
                objs.append(core.tube("case_pushrod_boss", 0.0128, 0.0104, 0.005, (s * (X_SEAT + 0.0025), yc + dy, -0.068), core.X,
                                      16, M(alu)))
    # generator pedestal with its cradle
    objs.append(core.loft("case_stand", [_section(rrect(XG, 0.286, 0.092, 0.096, 0.010), "xy", 0.098),
                                         _section(rrect(XG, 0.287, 0.0824, 0.088, 0.008), "xy", 0.150)], M(alu)))
    cradle = [(XG - 0.0412, 0.150), (XG + 0.0412, 0.150)]
    for t in np.linspace(math.radians(-30.0), math.radians(-150.0), 14):
        cradle.append((XG + 0.0468 * math.cos(t), ZG + 0.0468 * math.sin(t)))
    objs.append(prism("case_cradle", cradle, "xz", 0.243, 0.331, alu, bevel=0.002))
    # machined boss that carries the distributor
    objs.append(place(lathe_z("case_distributor_boss", [(0.0, -0.022), (0.019, -0.022), (0.019, 0.006), (0.017, 0.008),
                                                        (0.0, 0.008)], alu, 20), DIST_FRAME))
    # joint between the two case halves along the top, with its bolts
    objs.append(core.box("case_joint", (0.012, 0.103, 0.006), (0.0, 0.2165, 0.108), M(alu), 0.0015))
    for y in (0.172, 0.236, 0.262):
        objs.append(core.bolt("case_bolt", 0.0065, 0.004, 0.005, (0.006, y, 0.108), core.X, M("zinc")))
    # joint of the two halves down the pulley end
    objs.append(core.box("case_joint_rear", (0.008, 0.0016, 0.060), (0.0, 0.3608, 0.074), M(alu), 0.0006))
    # ribs under the sump, in front of and behind the strainer cover
    for x in (-0.052, -0.028, 0.0, 0.028, 0.052):
        objs.append(core.box("case_rib", (0.004, 0.085, 0.005), (x, 0.090, CB - 0.002), M(alu), 0.001))
        objs.append(core.box("case_rib", (0.004, 0.070, 0.005), (x, 0.318, CB - 0.002), M(alu), 0.001))
    return core.join("engine_crankcase", objs)


def strainer_cover():
    z = CB - GAP
    objs = [core.cylinder("strainer", 0.062, 0.0035, (0.0, 0.215, z - 0.00175), core.Z, 40, M("steel"), chamfer=0.0008)]
    for k in range(6):
        a = core.TAU * k / 6
        objs.append(core.bolt("strainer_nut", 0.0062, 0.002, 0.0030, (0.052 * math.cos(a), 0.215 + 0.052 * math.sin(a),
                                                                       z - 0.0035), (0, 0, -1), M("zinc")))
    objs.append(core.bolt("drain_plug", 0.011, 0.002, 0.0032, (0.0, 0.215, z - 0.0035), (0, 0, -1), M("steel")))
    return core.join("engine_oil_strainer_cover", objs)


def flywheel():
    objs = [core.revolve("flywheel_disc", [(0.0, 0.018), (0.129, 0.018), (0.129, 0.0292), (0.0, 0.0292)], 64, core.Y,
                         (0, 0, 0), M("steel"))]
    teeth, pts = 109, []
    for k in range(teeth):
        a0, p = core.TAU * k / teeth, core.TAU / teeth
        for frac, r in ((0.0, 0.1300), (0.18, 0.1345), (0.50, 0.1345), (0.68, 0.1300)):
            a = a0 + frac * p
            pts.append((r * math.cos(a), r * math.sin(a)))
    objs.append(prism("flywheel_ring_gear", pts, "xz", 0.0195, 0.0275, "steel_dark", sharp=30.0))
    # clutch cover, release ring and centre nut face the gearbox
    objs.append(core.revolve("clutch_cover", [(0.036, 0.004), (0.078, 0.004), (0.090, 0.012), (0.092, 0.0155),
                                              (0.108, 0.0155), (0.108, 0.018), (0.036, 0.018), (0.036, 0.004)], 48, core.Y,
                             (0, 0, 0), M("steel_dark")))
    objs.append(core.tube("clutch_release", 0.030, 0.019, 0.0035, (0.0, 0.00425, 0.0), core.Y, 32, M("steel"), 0.0008))
    objs.append(core.cylinder("gland_nut", 0.0175, 0.008, (0.0, 0.012, 0.0), core.Y, 6, M("steel"), chamfer=0.0015))
    for k in range(6):
        a = core.TAU * (k + 0.5) / 6
        objs.append(core.bolt("clutch_bolt", 0.008, 0.002, 0.004, (0.100 * math.cos(a), 0.0155, 0.100 * math.sin(a)),
                              (0, -1, 0), M("zinc")))
    for k in range(3):
        lever = core.box("clutch_lever", (0.012, 0.004, 0.034), (0.0, 0.0085, 0.052), M("steel"), 0.001)
        core.rotated(lever, core.Y, core.TAU * k / 3 + 0.5)
        objs.append(lever)
    return core.join("engine_flywheel", objs)


# ---------------------------------------------------------------------------------------------------------------------
# cylinders, heads, valve covers, pushrod tubes (one bank at a time: s = +1 left, -1 right)
# ---------------------------------------------------------------------------------------------------------------------
def cylinders(s):
    iron = "steel_dark"
    objs = []
    for yc in CYL[s]:
        objs.append(core.cylinder("barrel", 0.0450, 0.0906, (s * 0.1575, yc, 0.0), core.X, 28, M(iron)))
        objs.append(core.cylinder("barrel_foot", 0.0495, 0.006, (s * 0.1152, yc, 0.0), core.X, 28, M(iron), chamfer=0.001))
        outline = rrect(yc, 0.0055, 0.108, 0.123, 0.030, 4)
        for x in np.linspace(0.1245, 0.1985, 12):
            objs.append(prism("fin", outline, "yz", s * x - 0.0011, s * x + 0.0011, iron))
    return core.join(f"engine_cylinders_{SIDE[s]}", objs)


def head(s):
    alu = "alu_cast"
    y_front, y_rear = CYL[s]
    yh = (y_front + y_rear) / 2
    objs = [core.box("head_core", (0.059 - GAP, 0.248, 0.092), (s * (0.2325 + GAP / 2), yh, 0.0), M(alu), 0.004)]
    fin = rrect(s * 0.232, 0.0035, 0.054, 0.121, 0.008, 3)
    for y in np.arange(yh - 0.1225, yh + 0.1230, 0.0111):
        objs.append(prism("head_fin", fin, "xz", y - 0.0011, y + 0.0011, alu))
    objs.append(core.box("rocker_box", (0.044, 0.242, 0.140), (s * 0.2835, yh, -0.010), M(alu), 0.008))
    # intake port in the middle, on top
    objs.append(core.cylinder("intake_port", 0.019, 0.044, (s * 0.236, yh, 0.062), core.Z, 20, M(alu)))
    objs.append(prism("intake_flange", rrect(s * 0.236, yh, 0.064, 0.040, 0.010), "xy", 0.084, 0.089, alu))
    # exhaust ports at both ends, underneath
    for y in (y_front - 0.050, y_rear + 0.050):
        objs.append(core.cylinder("exhaust_port", 0.0185, 0.020, (s * 0.232, y, -0.050), core.Z, 20, M(alu)))
        objs.append(prism("exhaust_flange", rrect(s * 0.230, y, 0.058, 0.036, 0.010), "xy", -0.060, -0.055, alu))
    # spark plugs
    for yc in CYL[s]:
        fr = plug_frame(s, yc)
        objs.append(place(core.cylinder("plug_hex", 0.0095, 0.012, (0.0, 0.0, 0.018), core.Z, 6, M("steel"), chamfer=0.001), fr))
        objs.append(place(lathe_z("plug_insulator", [(0.0, 0.024), (0.0062, 0.024), (0.0062, 0.030), (0.0052, 0.034),
                                                     (0.0045, 0.060), (0.0030, 0.062), (0.0030, 0.070), (0.0, 0.070)],
                                  "ceramic", 12), fr))
    return core.join(f"engine_head_{SIDE[s]}", objs)


def valve_cover(s):
    yh = sum(CYL[s]) / 2
    x0 = X_ROCK + GAP
    sections = []
    for x, shrink in ((x0, 0.0), (x0 + 0.004, 0.0), (x0 + 0.0045, 0.004), (x0 + 0.030, 0.012), (x0 + 0.042, 0.024),
                      (x0 + 0.0465, 0.045)):
        outline = core.rounded_rect(0.252 - 2 * shrink, 0.146 - 2 * shrink, max(0.032 - shrink, 0.008), 5, (yh, -0.010))
        sections.append(_section(outline, "yz", s * x))
    cover = core.loft("valve_cover", sections, M("black_satin"), closed_v=True, cap=True, sharp_angle=40.0)
    bail_path = [(0.300, 0.0655), (0.3075, 0.068), (0.316, 0.067), (0.334, 0.058), (0.352, 0.033), (0.3578, -0.010),
                 (0.352, -0.053), (0.334, -0.078), (0.316, -0.087), (0.3075, -0.088), (0.300, -0.0855)]
    bail = hose("valve_cover_bail", [(s * x, yh, z) for x, z in bail_path], 0.0027, "steel", 8, 5)
    return core.join(f"engine_valve_cover_{SIDE[s]}", [cover, bail])


def pushrod_tubes(s):
    length = X_HEAD - 0.0007 - X_SEAT - GAP
    r, bump = 0.0078, 0.0096
    profile = [(0.0, 0.0), (r, 0.0), (r, 0.006), (bump, 0.009), (r, 0.012), (bump, 0.015), (r, 0.018), (0.0082, 0.022),
               (0.0082, length - 0.022), (r, length - 0.018), (bump, length - 0.015), (r, length - 0.012),
               (bump, length - 0.009), (r, length - 0.006), (r, length), (0.0, length)]
    x0 = X_SEAT + GAP if s > 0 else -(X_SEAT + GAP + length)
    objs = [core.revolve("pushrod_tube", profile, 10, core.X, (x0, yc + dy, -0.068), M("steel"), sharp_angle=50.0)
            for yc in CYL[s] for dy in (-0.020, 0.020)]
    return core.join(f"engine_pushrod_tubes_{SIDE[s]}", objs)


# ---------------------------------------------------------------------------------------------------------------------
# cooling: fan housing, fan, oil cooler, cover plates
# ---------------------------------------------------------------------------------------------------------------------
def shroud_outline():
    """Rear view of the fan housing: a wide dome on straight sides (the recess over the crankcase is cut afterwards)."""
    pts, radii = [(SH_A, SH_ZB)], [0.032]
    for t in np.linspace(0.0, math.pi, 41):
        pts.append((SH_A * math.cos(t), SH_ZC + SH_B * math.sin(t)))
        radii.append(0.0)
    pts.append((-SH_A, SH_ZB))
    radii.append(0.032)
    return core.fillet_polyline(pts, radii, 5, closed=True)


def fan_shroud():
    black = "black_satin"
    outline = shroud_outline()
    ym = (SH_Y0 + SH_Y1) / 2
    sections = [_section(inset(outline, d), "xz", y) for y, d in (
        (SH_Y0, 0.022), (SH_Y0 + 0.006, 0.008), (SH_Y0 + 0.022, 0.0), (ym - 0.0032, 0.0), (ym - 0.0020, -0.0022),
        (ym + 0.0020, -0.0022), (ym + 0.0032, 0.0), (SH_Y1 - 0.022, 0.0), (SH_Y1 - 0.006, 0.008), (SH_Y1, 0.022))]
    body = core.loft("shroud_body", sections, M(black), closed_v=True, cap=True, sharp_angle=40.0)
    # air intake and fan chamber open towards the front; the generator comes in from the rear
    cut(body, core.cylinder("cut_fan", 0.106, 0.070, (XG, SH_Y0 + 0.025, ZG), core.Y, 64))
    cut(body, core.cylinder("cut_generator", 0.0475, 0.060, (XG, SH_Y1 - 0.015, ZG), core.Y, 40))
    # recess in the middle, where the housing stands over the crankcase, and the pocket for the oil cooler
    cut(body, core.box("cut_case", (2 * (SH_XI + 0.002), 0.200, 0.110), (0.0, (SH_Y0 + SH_Y1) / 2, 0.055)))
    cut(body, core.box("cut_cooler", (0.074, 0.072, 0.250), (0.103, 0.1035, 0.180)))
    heal(body)
    core.shade(body, True, 40.0)
    objs = [body]
    objs.append(core.torus("shroud_lip", 0.106, 0.0042, (XG, SH_Y0 + 0.0005, ZG), core.Y, 64, 8, M(black)))
    objs.append(core.tube("shroud_plate", 0.098, 0.0475, 0.003, (XG, SH_Y1 + 0.0015, ZG), core.Y, 48, M(black), 0.0008))
    for k in range(4):
        a = core.TAU * (k + 0.5) / 4
        objs.append(core.bolt("shroud_screw", 0.006, 0.002, 0.003, (XG + 0.086 * math.cos(a), SH_Y1 + 0.003,
                                                                     ZG + 0.086 * math.sin(a)), core.Y, M("zinc")))
    for s in (1, -1):          # fresh-air outlets for the heater hoses
        objs.append(core.tube("shroud_outlet", HOSE_R + 0.0008, HOSE_R - 0.0022, 0.019, (s * 0.222, SH_Y1 + 0.0085, 0.168),
                              core.Y, 24, M(black)))
    # maker's plate
    objs.append(core.box("shroud_data_plate", (0.058, 0.0008, 0.034), (0.086, SH_Y1 + 0.0004, 0.300), M("aluminium")))
    for dx in (-0.025, 0.025):
        objs.append(core.cylinder("shroud_rivet", 0.0016, 0.0016, (0.086 + dx, SH_Y1 + 0.0012, 0.300), core.Y, 8, M("aluminium")))
    return core.join("engine_fan_shroud", objs)


def fan():
    metal = "steel_dark"
    y0, y1 = SH_Y0 + 0.014, SH_Y0 + 0.044
    objs = [core.cylinder("fan_back", 0.098, 0.002, (XG, y1 - 0.001, ZG), core.Y, 48, M(metal)),
            core.tube("fan_ring", 0.098, 0.066, 0.002, (XG, y0 + 0.001, ZG), core.Y, 48, M(metal))]
    blades = 26
    for k in range(blades):
        a = core.TAU * k / blades
        p1 = np.array([math.cos(a), math.sin(a)]) * 0.068
        p2 = np.array([math.cos(a - 0.22), math.sin(a - 0.22)]) * 0.097
        d = p2 - p1
        n = np.array([-d[1], d[0]]) / np.linalg.norm(d) * 0.0007
        quad = np.array([p1 - n, p2 - n, p2 + n, p1 + n]) + (XG, ZG)
        objs.append(prism("fan_blade", quad, "xz", y0 + 0.002, y1 - 0.002, metal))
    objs.append(core.revolve("fan_hub", [(0.0, y0 + 0.006), (0.014, y0 + 0.006), (0.016, y0 + 0.010), (0.030, y1 - 0.0025),
                                         (0.030, y1 - 0.002), (0.0, y1 - 0.002)], 24, core.Y, (XG, 0.0, ZG), M(metal)))
    objs.append(core.bolt("fan_nut", 0.012, 0.002, 0.007, (XG, y0 + 0.006, ZG), (0, -1, 0), M("zinc")))
    return core.join("engine_fan", objs), (XG, (y0 + y1) / 2, ZG)


def oil_cooler():
    cx, cy = 0.108, 0.1035
    objs = [core.box("cooler_core", (0.040, 0.050, 0.165), (cx, cy, 0.2035), M("steel_dark"), 0.003),
            core.box("cooler_base", (0.050, 0.054, 0.010), (cx, cy, 0.111), M("alu_cast"), 0.002),
            core.box("cooler_foot", (0.026, 0.046, 0.008), (0.083, cy, 0.108), M("alu_cast"), 0.002),
            core.box("cooler_top", (0.044, 0.054, 0.012), (cx, cy, 0.288), M("steel_dark"), 0.003)]
    for k in range(13):
        objs.append(core.box("cooler_fin", (0.050, 0.058, 0.0016), (cx, cy, 0.128 + k * 0.012), M("steel_dark")))
    return core.join("engine_oil_cooler", objs)


def tin_profile(points, thickness=0.0012):
    """Closed outline of a bent sheet: the given polyline is the top surface, the sheet hangs below it."""
    p = np.asarray(points, dtype=float)
    d = np.gradient(p, axis=0)
    n = np.stack([d[:, 1], -d[:, 0]], axis=1)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    if n[:, 1].mean() > 0:
        n = -n
    return np.concatenate([p, (p + n * thickness)[::-1]])


def cylinder_tin(s):
    yh = sum(CYL[s]) / 2
    outline = tin_profile([(s * x, z) for x, z in TIN_TOP])
    tin = prism("cylinder_tin", outline, "xz", 0.0460, WALL_Y - 0.002, "black_satin", sharp=50.0)
    for yc in CYL[s]:                      # the spark plugs come up through the plate
        hole = place(core.cylinder("cut_plug", 0.0115, 0.050, (0.0, 0.0, 0.056), core.Z, 16), plug_frame(s, yc))
        cut(tin, hole)
    cut(tin, core.box("cut_intake", (0.080, 0.056, 0.060), (s * 0.236, yh, 0.085)))     # and so does the intake port
    heal(tin)
    core.shade(tin, True, 50.0)
    return core.join(f"engine_tin_{SIDE[s]}", [tin])


def rear_tin():
    black = "black_satin"
    w = WALL_Y
    radius = (0.398 ** 2 + 0.062 ** 2) / (2 * 0.062)            # rear edge: an arc that follows the body's tail
    half_angle = math.asin(0.398 / radius)
    edge = [(radius * math.sin(a), 0.505 - radius + radius * math.cos(a)) for a in np.linspace(half_angle, -half_angle, 17)]
    yn = YB + 0.030
    shelf = [(-0.398, w), (-0.112, w), (-0.112, 0.362), (-0.095, 0.362), (-0.095, yn), (0.095, yn),
             (0.095, 0.362), (0.112, 0.362), (0.112, w), (0.398, w)] + edge[1:-1] + [(-0.398, edge[-1][1])]
    shelf.insert(10, (0.398, edge[0][1]))
    plate = prism("tin_shelf", shelf, "xy", 0.0200, 0.0212, black)
    for s in (1, -1):          # openings for the heater hoses, and one for the breather tube
        cut(plate, core.cylinder("cut_hose", HOSE_R + 0.0045, 0.02, (s * HOSE_X, HOSE_Y, 0.0206), core.Z, 24))
    cut(plate, core.cylinder("cut_breather", 0.0105, 0.02, (-0.140, 0.356, 0.0206), core.Z, 16))
    heal(plate)
    core.shade(plate, True, 35.0)
    objs = [plate]
    for s in (1, -1):
        objs.append(prism("tin_wall", [(s * 0.112, 0.020), (s * 0.398, 0.020), (s * 0.398, 0.066), (s * 0.112, 0.066)],
                          "xz", w, w + 0.0012, black))
    apron = [(-0.112, 0.0212), (-0.112, 0.0)] + [(0.108 * math.cos(a), 0.108 * math.sin(a)) for a in np.linspace(math.pi, core.TAU, 25)]
    apron += [(0.112, 0.0), (0.112, 0.0212)]
    objs.append(prism("tin_pulley", apron, "xz", 0.3652, 0.3664, black))
    lip_path = np.array([(x, y - 0.0006, 0.0256) for x, y in edge])
    objs.append(core.sweep("tin_lip", lip_path, rrect(0.0, 0.0, 0.009, 0.0012, 0.0004, 2), M(black), up=(0.0, 0.0, 1.0), fixed_up=True))
    for s in (1, -1):          # rubber grommets around the openings
        objs.append(core.tube("tin_grommet", HOSE_R + 0.0075, HOSE_R + 0.0022, 0.005, (s * HOSE_X, HOSE_Y, 0.0237), core.Z, 24,
                              M("rubber_seal")))
    objs.append(core.tube("tin_grommet", 0.0135, 0.0086, 0.005, (-0.140, 0.356, 0.0237), core.Z, 16, M("rubber_seal")))
    return core.join("engine_tin_rear", objs)


def front_tin():
    objs = []
    for s in (1, -1):
        pts = [(s * 0.398, 0.072), (s * 0.398, 0.125)]
        for z in np.linspace(0.125, 0.072, 7):
            pts.append((s * math.sqrt(0.158 ** 2 - z ** 2), z))
        objs.append(prism("tin_front", pts, "xz", 0.0380, 0.0392, "black_satin"))
        objs.append(prism("tin_front_lip", [(s * 0.100, 0.125), (s * 0.398, 0.125), (s * 0.398, 0.1262), (s * 0.100, 0.1262)],
                          "xz", 0.026, 0.0392, "black_satin"))
    return core.join("engine_tin_front", objs)


# ---------------------------------------------------------------------------------------------------------------------
# generator, pulleys, belt
# ---------------------------------------------------------------------------------------------------------------------
def generator():
    o = (XG, 0.0, ZG)
    y_front = SH_Y1 - 0.014
    y_fan = SH_Y0 + 0.044 + GAP             # back of the fan
    objs = [core.revolve("generator_body", [(0.0, y_front + 0.017), (0.045, y_front + 0.017), (0.045, 0.328), (0.0, 0.328)], 40,
                         core.Y, o, M("black_gloss")),
            core.revolve("generator_front", [(0.0, y_front), (0.030, y_front), (0.0435, y_front + 0.005),
                                             (0.0445, y_front + 0.0165), (0.0, y_front + 0.0165)], 40, core.Y, o, M("alu_cast")),
            core.revolve("generator_rear", [(0.0, 0.3285), (0.0445, 0.3285), (0.0435, 0.340), (0.032, 0.346), (0.020, 0.346),
                                            (0.018, 0.353), (0.0, 0.353)], 40, core.Y, o, M("alu_cast")),
            core.cylinder("generator_shaft_front", 0.0085, y_front - y_fan, (XG, (y_front + y_fan) / 2, ZG), core.Y, 12, M("steel")),
            core.cylinder("generator_shaft_rear", 0.0085, YB - 0.012 - GAP - 0.353, (XG, (0.353 + YB - 0.012 - GAP) / 2, ZG),
                          core.Y, 12, M("steel")),
            core.tube("generator_band", 0.0458, 0.0440, 0.018, (XG, 0.314, ZG), core.Y, 40, M("steel"))]
    objs.append(core.revolve("generator_strap", [(0.0462, -0.010), (0.0478, -0.010), (0.0478, 0.010), (0.0462, 0.010),
                                                 (0.0462, -0.010)], 28, core.Y, (XG, 0.287, ZG), M("steel"),
                             start=math.radians(-16.0), sweep=math.radians(212.0)))
    # voltage regulator on top
    zr = ZG + 0.045
    objs.append(core.box("regulator_base", (0.066, 0.076, 0.003), (XG, 0.232, zr + 0.0015), M("steel"), 0.0008))
    objs.append(core.box("regulator", (0.060, 0.070, 0.040), (XG, 0.232, zr + 0.023), M("black_gloss"), 0.004))
    for dx in (-0.018, 0.0, 0.018):
        objs.append(core.bolt("regulator_terminal", 0.004, 0.002, 0.003, (XG + dx, 0.267, zr + 0.012), core.Y, M("brass")))
    return core.join("engine_generator", objs)


def generator_pulley():
    o = (XG, 0.0, ZG)
    y0, y1 = YB - 0.012, YB + 0.012
    profile = [(0.010, y0), (0.036, y0), (0.0615, YB - 0.0115), (0.0625, YB - 0.0105), (0.0625, YB - 0.0095),
               (0.0413, YB - 0.0018), (0.0413, YB + 0.0018), (0.0625, YB + 0.0095), (0.0625, YB + 0.0105),
               (0.0615, YB + 0.0115), (0.052, YB + 0.0078), (0.028, YB + 0.0066), (0.022, y1), (0.010, y1), (0.010, y0)]
    objs = [core.revolve("generator_pulley", profile, 48, core.Y, o, M("black_satin"), sharp_angle=30.0),
            core.cylinder("generator_pulley_shaft", 0.0085, 0.028, (XG, YB + 0.002, ZG), core.Y, 12, M("steel")),
            core.cylinder("generator_pulley_washer", 0.017, 0.002, (XG, y1 + 0.001, ZG), core.Y, 20, M("steel")),
            core.bolt("generator_pulley_nut", 0.014, 0.002, 0.008, (XG, y1 + 0.002, ZG), core.Y, M("steel"))]
    return core.join("engine_generator_pulley", objs), (XG, YB, ZG)


def crank_pulley():
    y0, y1 = YB - 0.0112, YB + 0.012
    profile = [(0.0, y0), (0.072, y0), (0.0885, YB - 0.0085), (0.0895, YB - 0.0075), (0.0895, YB - 0.0058),
               (0.0785, YB - 0.0018), (0.0785, YB + 0.0018), (0.0895, YB + 0.0058), (0.0895, YB + 0.0075),
               (0.0885, YB + 0.0085), (0.072, y1 - 0.0005), (0.050, y1 - 0.0005), (0.044, y1 - 0.006), (0.026, y1 - 0.006),
               (0.022, y1), (0.0, y1)]
    objs = [core.revolve("crank_pulley", profile, 64, core.Y, (0, 0, 0), M("black_satin"), sharp_angle=30.0),
            core.cylinder("crank_pulley_hub", 0.022, 0.0028, (0.0, y0 - 0.0014, 0.0), core.Y, 24, M("steel")),
            core.cylinder("crank_pulley_washer", 0.021, 0.002, (0.0, y1 + 0.001, 0.0), core.Y, 24, M("steel")),
            core.bolt("crank_pulley_bolt", 0.019, 0.002, 0.008, (0.0, y1 + 0.002, 0.0), core.Y, M("steel"))]
    # timing notch: a small bright mark on the rim
    objs.append(core.box("crank_pulley_mark", (0.0025, 0.0030, 0.003), (0.0, YB + 0.0068, 0.0888), M("aluminium")))
    return core.join("engine_crank_pulley", objs), (0.0, YB, 0.0)


def fan_belt():
    c1, c2 = np.array([0.0, 0.0]), np.array([XG, ZG])
    dist = float(np.linalg.norm(c2 - c1))
    phi = math.atan2(c2[1] - c1[1], c2[0] - c1[0])
    beta = math.acos((RC - RG) / dist)
    pts = []
    for a in np.linspace(phi + beta, phi - beta + core.TAU, 44):
        pts.append(c1 + RC * np.array([math.cos(a), math.sin(a)]))
    for a in np.linspace(phi - beta, phi + beta, 20):
        pts.append(c2 + RG * np.array([math.cos(a), math.sin(a)]))
    pts = np.array(pts)
    path = np.stack([pts[:, 0], np.full(len(pts), YB), pts[:, 1]], axis=1)
    # V section: wide outside, narrow towards the pulley (the second profile axis points to the inside of the loop)
    section = core.fillet_polyline([(-0.00475, -0.004), (0.00475, -0.004), (0.00185, 0.004), (-0.00185, 0.004)], 0.0008, 3,
                                   closed=True)
    return core.sweep("engine_fan_belt", path, section, M("rubber_seal"), closed_path=True, closed_profile=True,
                      up=(0.0, 1.0, 0.0), fixed_up=True, sharp_angle=50.0)


# ---------------------------------------------------------------------------------------------------------------------
# induction: manifold, carburettor, air cleaner
# ---------------------------------------------------------------------------------------------------------------------
def intake_manifold():
    grey = "grey_primer"
    objs = []
    for s in (1, -1):
        yh = sum(CYL[s]) / 2
        run = [(XC, YM, Z_RUN), (s * 0.100, YM, Z_RUN), (s * 0.165, YM, Z_RUN), (s * 0.205, YM + (yh - YM) * 0.15, Z_RUN - 0.008),
               (s * 0.229, YM + (yh - YM) * 0.75, Z_RUN - 0.018), (s * 0.236, yh, 0.112), (s * 0.236, yh, 0.094)]
        objs.append(hose("manifold_run", run, 0.014, grey, 12, 6))
        objs.append(prism("manifold_flange", rrect(s * 0.236, yh, 0.064, 0.040, 0.010), "xy", 0.089 + GAP, 0.095, grey))
        for dx in (-0.024, 0.024):
            objs.append(core.bolt("manifold_nut", 0.0065, 0.002, 0.005, (s * 0.236 + dx, yh, 0.095), core.Z, M("zinc")))
    objs.append(core.sphere("manifold_tee", 0.0175, (XC, YM, Z_RUN), 16, 8, M(grey)))
    objs.append(core.cylinder("manifold_riser", 0.0155, Z_CARB - 0.006 - Z_RUN, (XC, YM, (Z_RUN + Z_CARB - 0.006) / 2), core.Z, 20,
                              M(grey)))
    objs.append(prism("manifold_top", rrect(XC, YM, 0.074, 0.044, 0.014, 5), "xy", Z_CARB - 0.006, Z_CARB - GAP, grey))
    return core.join("engine_intake_manifold", objs)


def carburetor():
    alu = "alu_cast"
    z0 = Z_CARB
    objs = [prism("carb_flange", rrect(XC, YM, 0.074, 0.044, 0.014, 5), "xy", z0, z0 + 0.008, alu),
            core.cylinder("carb_throat", 0.0215, 0.046, (XC, YM, z0 + 0.031), core.Z, 24, M(alu)),
            core.box("carb_body", (0.058, 0.060, 0.046), (XC + 0.010, YM + 0.002, z0 + 0.073), M(alu), 0.005),
            core.box("carb_bowl", (0.034, 0.050, 0.040), (XC + 0.036, YM + 0.004, z0 + 0.068), M(alu), 0.006),
            prism("carb_cover", rrect(XC + 0.014, YM + 0.002, 0.086, 0.064, 0.010, 4), "xy", z0 + 0.096, z0 + 0.104, alu, 0.0015),
            core.cylinder("carb_horn", 0.026, 0.016, (XC, YM, z0 + 0.112), core.Z, 28, M(alu), chamfer=0.0015),
            core.box("carb_pump", (0.028, 0.008, 0.028), (XC + 0.004, YM + 0.036, z0 + 0.062), M(alu), 0.002),
            core.cylinder("carb_shaft", 0.003, 0.062, (XC, YM, z0 + 0.030), core.X, 10, M("steel")),
            core.cylinder("carb_inlet", 0.004, 0.016, (XC + 0.036, YM + 0.037, z0 + 0.080), core.Y, 10, M("brass")),
            core.cylinder("carb_jet", 0.0035, 0.012, (XC + 0.030, YM - 0.030, z0 + 0.052), core.Y, 8, M("brass"))]
    for dx, dy in ((-0.022, -0.024), (0.050, -0.024), (-0.022, 0.028), (0.050, 0.028)):
        objs.append(core.bolt("carb_screw", 0.0042, 0.002, 0.0022, (XC + dx, YM + dy, z0 + 0.104), core.Z, M("steel"), False))
    for dx, dz in ((-0.008, -0.008), (0.016, -0.008), (-0.008, 0.008), (0.016, 0.008)):
        objs.append(core.bolt("carb_pump_screw", 0.0034, 0.002, 0.0018, (XC + dx, YM + 0.040, z0 + 0.062 + dz), core.Y, M("steel"),
                              False))
    for dx in (-0.026, 0.026):
        objs.append(core.bolt("carb_nut", 0.0065, 0.002, 0.005, (XC + dx, YM, z0 + 0.008), core.Z, M("zinc")))
    lever = [(YM - 0.006, z0 + 0.024), (YM + 0.006, z0 + 0.024), (YM + 0.030, z0 + 0.052), (YM + 0.022, z0 + 0.058)]
    objs.append(prism("carb_lever", lever, "yz", XC - 0.030, XC - 0.028, "zinc"))
    return core.join("engine_carburetor", objs)


def air_cleaner():
    zt = TOP                                # the wing nut on the lid is the highest point of the engine
    profile = [(0.0, zt - 0.0885), (0.031, zt - 0.0885), (0.034, zt - 0.080), (0.068, zt - 0.065), (0.0745, zt - 0.0585),
               (0.075, zt - 0.034), (0.0772, zt - 0.032), (0.0772, zt - 0.0285), (0.074, zt - 0.0265), (0.071, zt - 0.017),
               (0.056, zt - 0.008), (0.030, zt - 0.0043), (0.0, zt - 0.004)]
    black = "black_gloss"
    objs = [core.revolve("cleaner_body", profile, 56, core.Z, (XC, YM, 0.0), M(black), sharp_angle=32.0),
            core.tube("cleaner_clamp", 0.0305, 0.0268, 0.014, (XC, YM, zt - 0.0955), core.Z, 28, M("steel")),
            core.cylinder("cleaner_clamp_screw", 0.003, 0.016, (XC - 0.012, YM + 0.0335, zt - 0.0955), core.X, 8, M("steel")),
            core.cylinder("cleaner_nut", 0.006, 0.006, (XC, YM, zt - 0.003), core.Z, 6, M("zinc"))]
    objs.append(hose("cleaner_spout", [(XC, YM + 0.060, zt - 0.045), (XC, YM + 0.090, zt - 0.047), (XC, YM + 0.116, zt - 0.055)],
                     0.019, black, 16, 4))
    return core.join("engine_air_cleaner", objs)


# ---------------------------------------------------------------------------------------------------------------------
# ignition and fuel
# ---------------------------------------------------------------------------------------------------------------------
def _tower_points():
    """Local (x, y) of the four outer towers of the distributor cap."""
    return [(DIST_TOWER_R * math.cos(a), DIST_TOWER_R * math.sin(a)) for a in (math.radians(45 + 90 * k) for k in range(4))]


def distributor():
    alu = "alu_cast"
    objs = [lathe_z("dist_shaft", [(0.0, 0.008 + GAP), (0.0135, 0.008 + GAP), (0.0135, 0.036), (0.0, 0.036)], alu, 16),
            lathe_z("dist_body", [(0.0, 0.034), (0.020, 0.034), (0.030, 0.042), (0.031, 0.046), (0.031, 0.084), (0.0, 0.084)],
                    alu, 32),
            lathe_z("dist_cap", [(0.0, 0.083), (0.0335, 0.083), (0.0345, 0.086), (0.0345, 0.100), (0.030, 0.118),
                                 (0.022, 0.124), (0.0, 0.124)], "plastic_red", 32)]
    tower = [(0.0, 0.117), (0.0060, 0.117), (0.0055, DIST_TOWER_TOP - 0.002), (0.0040, DIST_TOWER_TOP), (0.0, DIST_TOWER_TOP)]
    for x, y in [(0.0, 0.0)] + _tower_points():
        objs.append(core.revolve("dist_tower", tower, 10, core.Z, (x, y, 0.0), M("plastic_red")))
    objs.append(core.box("dist_clamp", (0.040, 0.018, 0.004), (0.010, 0.0, 0.0105), M("steel"), 0.001))
    objs.append(core.bolt("dist_clamp_bolt", 0.006, 0.002, 0.004, (0.024, 0.0, 0.0125), core.Z, M("zinc")))
    # vacuum advance unit on the left side, and the cap clips
    objs.append(core.box("dist_vacuum_arm", (0.012, 0.034, 0.010), (0.0, 0.040, 0.060), M("steel"), 0.002))
    objs.append(core.revolve("dist_vacuum", [(0.0, 0.044), (0.020, 0.044), (0.026, 0.048), (0.026, 0.056), (0.020, 0.060),
                                             (0.008, 0.062), (0.0, 0.062)], 28, core.Y, (0.0, 0.0, 0.060), M("steel")))
    for sx in (1, -1):
        objs.append(core.box("dist_clip", (0.004, 0.010, 0.030), (sx * 0.0355, 0.0, 0.090), M("steel"), 0.001))
    return place(core.join("engine_distributor", objs), DIST_FRAME)


def ignition_coil():
    objs = [lathe_z("coil_body", [(0.0, 0.0), (0.022, 0.0), (0.0265, 0.004), (0.0265, 0.095), (0.0245, 0.100), (0.0, 0.100)],
                    "aluminium", 32),
            lathe_z("coil_cap", [(0.0, 0.099), (0.0245, 0.099), (0.0235, 0.106), (0.012, 0.110), (0.011, 0.122),
                                 (0.008, 0.124), (0.0, 0.124)], "plastic_black", 28),
            core.tube("coil_band", 0.0278, 0.0267, 0.018, (0.0, 0.0, 0.045), core.Z, 32, M("steel")),
            core.box("coil_bracket", (0.0018, 0.058, 0.030), (0.0289, 0.0, 0.045), M("steel"), 0.0006)]
    for sy in (1, -1):
        objs.append(core.bolt("coil_terminal", 0.0045, 0.002, 0.006, (0.0, sy * 0.016, 0.106), core.Z, M("brass")))
        objs.append(core.bolt("coil_bracket_bolt", 0.006, 0.0012, 0.003, (0.028, sy * 0.022, 0.045), (-1, 0, 0), M("zinc")))
    return place(core.join("engine_ignition_coil", objs), COIL_FRAME)


def _boot(name, r_in, r_out, depth, mat="plastic_black", segments=10):
    """Rubber cap that slips over a tower: hollow underneath, closed on top (z = 0 is the top of the tower)."""
    return lathe_z(name, [(r_in, -depth), (r_out, -depth), (r_out, 0.002), (r_out * 0.72, 0.008), (0.0, 0.008), (0.0, 0.0025),
                          (r_in, 0.0025), (r_in, -depth)], mat, segments)


def ignition_leads():
    black = "plastic_black"
    objs = []
    dd = DIST_FRAME[2]
    towers = [at(DIST_FRAME, x, y, DIST_TOWER_TOP) for x, y in _tower_points()]
    centre = at(DIST_FRAME, 0.0, 0.0, DIST_TOWER_TOP)
    order = sorted(range(4), key=lambda k: -towers[k][0])          # leftmost towers feed the left bank
    yr = Y_LEAD
    via = {
        (1, 1): [(0.200, 0.300, 0.215), (0.262, 0.272, 0.185)],
        (1, 0): [(0.215, 0.285, 0.238), (0.290, 0.225, 0.190), (0.304, 0.168, 0.150)],
        (-1, 1): [(0.068, 0.258, 0.207), (0.066, 0.226, 0.172), (0.064, 0.196, 0.164), (0.055, yr + 0.009, 0.152),
                  (0.030, yr + 0.001, 0.142), (-0.060, yr, 0.138), (-0.130, yr, 0.136), (-0.172, 0.168, 0.112),
                  (-0.200, 0.200, 0.101), (-0.240, 0.222, 0.118), (-0.275, 0.226, 0.136), (-0.303, 0.226, 0.132)],
        (-1, 0): [(0.078, 0.262, 0.215), (0.076, 0.228, 0.180), (0.074, 0.196, 0.172), (0.064, yr + 0.010, 0.160),
                  (0.034, yr + 0.001, 0.150), (-0.060, yr, 0.146), (-0.150, yr, 0.152), (-0.200, yr, 0.192),
                  (-0.248, yr - 0.002, 0.197), (-0.292, 0.146, 0.172), (-0.308, 0.128, 0.142)],
    }
    for tower_index, (s, k) in zip(order, [(1, 1), (1, 0), (-1, 1), (-1, 0)]):
        t = towers[tower_index]
        yc = CYL[s][k]
        plug = plug_frame(s, yc)
        d = plug[2]
        tip = at(plug, 0.0, 0.0, 0.098)
        objs.append(place(_boot("lead_boot", 0.0066, 0.0078, 0.016), frame(t, dd)))
        # plug connector: a cap over the insulator, and the rubber seal that lies on the cover plate
        objs.append(place(lathe_z("lead_connector", [(0.0068, 0.0500), (0.0085, 0.0500), (0.0085, 0.086), (0.0065, 0.094),
                                                     (0.0040, 0.098), (0.0, 0.098), (0.0, 0.072), (0.0068, 0.072),
                                                     (0.0068, 0.0500)], black, 12), plug))
        objs.append(place(lathe_z("lead_seal", [(0.0135, GAP), (0.0240, GAP), (0.0240, 0.0020), (0.0215, 0.0034),
                                                (0.0135, 0.0034), (0.0135, GAP)], "rubber_seal", 24), plug_seal_frame(s, yc)))
        path = [t + dd * 0.008, t + dd * 0.034] + [np.array(p) for p in via[(s, k)]] + [tip + d * 0.022, tip]
        objs.append(hose("lead", path, 0.0034, black, 8, 5))
    coil_tip = at(COIL_FRAME, 0.0, 0.0, 0.124)
    cd = COIL_FRAME[2]
    objs.append(place(_boot("lead_boot", 0.0066, 0.0078, 0.016), frame(centre, dd)))
    objs.append(place(_boot("coil_boot", 0.0128, 0.0142, 0.010, segments=16), frame(coil_tip, cd)))
    path = [coil_tip + cd * 0.008, coil_tip + cd * 0.040, np.array((0.198, 0.240, 0.312)), np.array((0.160, 0.298, 0.300)),
            centre + dd * 0.050, centre + dd * 0.008]
    objs.append(hose("coil_lead", path, 0.0034, black, 8, 5))
    return core.join("engine_ignition_leads", objs)


def fuel_pump():
    cx, cy = 0.012, 0.300
    zb = 0.106 + GAP
    carb_inlet = np.array([XC + 0.036, YM + 0.045 + GAP, Z_CARB + 0.080])          # tip of the carburettor's inlet stub
    objs = [core.box("pump_base", (0.040, 0.052, 0.025), (cx, cy, zb + 0.0125), M("plastic_black"), 0.003),
            core.cylinder("pump_lower", 0.026, 0.020, (cx, cy, 0.141), core.Z, 28, M("alu_cast")),
            core.cylinder("pump_flange", 0.031, 0.006, (cx, cy, 0.153), core.Z, 28, M("alu_cast"), chamfer=0.001),
            core.revolve("pump_dome", [(0.0, 0.155), (0.027, 0.155), (0.027, 0.166), (0.021, 0.178), (0.010, 0.184), (0.0, 0.185)],
                         28, core.Z, (cx, cy, 0.0), M("alu_cast")),
            core.bolt("pump_top_screw", 0.006, 0.002, 0.003, (cx, cy, 0.185), core.Z, M("steel")),
            core.cylinder("pump_outlet", 0.0042, 0.016, (cx, cy - 0.031, 0.166), core.Y, 10, M("brass")),
            core.cylinder("pump_inlet", 0.0042, 0.016, (cx - 0.031, cy, 0.166), core.X, 10, M("brass"))]
    for k in range(6):
        a = core.TAU * (k + 0.5) / 6
        objs.append(core.bolt("pump_screw", 0.004, 0.002, 0.002, (cx + 0.0275 * math.cos(a), cy + 0.0275 * math.sin(a), 0.156),
                              core.Z, M("steel"), False))
    start = np.array([cx, cy - 0.039 - GAP, 0.166])
    carb_inlet = carb_inlet + (0.0, 0.0004, 0.0)
    line = [start, start + (0.0, -0.006, 0.0), start + (0.0, -0.012, 0.002), (0.022, 0.249, 0.200), (0.044, 0.262, 0.250),
            (0.055, 0.270, 0.280), carb_inlet + (0.0, 0.020, 0.0), carb_inlet + (0.0, 0.010, 0.0), carb_inlet]
    objs.append(hose("pump_hose", line, 0.0048, "rubber_seal", 8, 6))
    objs.append(core.tube("pump_hose_clip", 0.0061, 0.0051, 0.007, tuple(start + (0.0, -0.0005, 0.0)), core.Y, 12, M("zinc")))
    objs.append(core.tube("pump_hose_clip", 0.0061, 0.0051, 0.007, tuple(carb_inlet + (0.0, 0.0005, 0.0)), core.Y, 12, M("zinc")))
    return core.join("engine_fuel_pump", objs)


def dipstick():
    x = -0.097                                                  # a point on the case's right shoulder
    z = 0.078 + (X_SEAT + x) * (0.101 - 0.078) / (X_SEAT - 0.086)
    normal = np.array([-(0.101 - 0.078), 0.0, X_SEAT - 0.086])
    normal /= np.linalg.norm(normal)
    d = np.array([-0.42, 0.0, 0.91])
    d = d / np.linalg.norm(d)
    fr = frame(np.array([x, 0.346, z]) + normal * 0.0030, d, (0.0, 1.0, 0.0))
    objs = [place(lathe_z("dipstick_tube", [(0.0, 0.0), (0.0060, 0.0), (0.0060, 0.020), (0.0045, 0.022), (0.0, 0.022)], "steel", 12), fr),
            place(lathe_z("dipstick_rod", [(0.0, 0.022), (0.0016, 0.022), (0.0016, 0.038), (0.0, 0.038)], "steel", 8), fr)]
    ring = core.torus("dipstick_ring", 0.0085, 0.0015, (0.0, 0.0, 0.0), core.X, 20, 6, M("steel"))
    core.transform(ring, location=(0.0, 0.0, 0.0465))
    objs.append(place(ring, fr))
    return core.join("engine_dipstick", objs)


def oil_filler():
    side = XG - 0.0412 - 0.0006             # just outside the face of the generator cradle
    r_bend, y0, z0 = 0.030, 0.290, 0.172
    tube = [(side, y0, z0), (side - 0.007, y0, z0), (side - 0.014, y0, z0)]
    for deg in (25.0, 50.0, 70.0):
        a = math.radians(deg)
        tube.append((side - 0.014 - r_bend * math.sin(a), y0 + 0.020 * deg / 70.0, z0 + r_bend * (1.0 - math.cos(a))))
    d = np.array([-math.cos(math.radians(70.0)), 0.20, math.sin(math.radians(70.0))])
    d /= np.linalg.norm(d)
    top = np.array(tube[-1]) + d * 0.060
    tube += [tuple(top - d * 0.030), tuple(top)]
    objs = [hose("filler_tube", tube, 0.019, "black_gloss", 16, 5)]
    objs.append(place(lathe_z("filler_cap", [(0.0, GAP), (0.026, GAP), (0.027, 0.004), (0.027, 0.016), (0.024, 0.020), (0.0, 0.021)],
                              "aluminium", 24), frame(top, d)))
    elbow = np.array(tube[5])
    draft = [tuple(elbow + (0.0, 0.019, 0.0)), tuple(elbow + (0.002, 0.028, -0.020)), (-0.148, 0.350, 0.110), (-0.141, 0.356, 0.064),
             (-0.140, 0.356, 0.027)]
    objs.append(hose("filler_draft", draft, 0.0072, "black_gloss", 10, 5))
    return core.join("engine_oil_filler", objs)


# ---------------------------------------------------------------------------------------------------------------------
# exhaust and heating
# ---------------------------------------------------------------------------------------------------------------------
def heat_exchanger(s):
    steel = "exhaust"
    port_y = CYL[s][0] - 0.050
    y0 = port_y - 0.012                    # front end of the casing
    pipe = [(0.232, port_y, -0.0640), (0.232, port_y, -0.0700), (0.232, port_y, -0.0770), (0.226, port_y + 0.008, -0.100),
            (0.212, port_y + 0.026, -0.116), (HX_X, port_y + 0.054, HX_Z), (HX_X, 0.250, HX_Z), (HX_X, 0.384, HX_Z)]
    objs = [hose("hx_pipe", [(s * x, y, z) for x, y, z in pipe], 0.0165, steel, 12, 6)]
    objs.append(prism("hx_flange", rrect(s * 0.230, port_y, 0.058, 0.036, 0.010), "xy", -0.065, -0.060 - GAP, steel))
    for dx in (-0.0225, 0.0225):
        objs.append(core.bolt("hx_nut", 0.0060, 0.002, 0.005, (s * 0.230 + dx, port_y, -0.065), (0, 0, -1), M("zinc")))
    rib = HX_R + 0.001
    casing = [(0.0, y0), (0.022, y0), (HX_R, y0 + 0.012), (HX_R, y0 + 0.020), (rib, y0 + 0.022), (rib, y0 + 0.026),
              (HX_R, y0 + 0.028), (HX_R, 0.314), (rib, 0.316), (rib, 0.320), (HX_R, 0.322), (HX_R, 0.366), (0.022, 0.376),
              (0.0, 0.376)]
    objs.append(core.revolve("hx_casing", casing, 28, core.Y, (s * HX_X, 0.0, HX_Z), M(steel), sharp_angle=35.0))
    # warm-air outlet towards the cabin (front, inboard) and fresh-air inlet from the fan housing (rear, on top)
    outlet = [(0.176, y0 + 0.034, HX_Z), (0.152, y0 + 0.022, HX_Z), (0.136, y0 + 0.004, HX_Z + 0.002)]
    objs.append(hose("hx_outlet", [(s * x, y, z) for x, y, z in outlet], 0.018, steel, 14, 4))
    z_top = 0.017
    objs.append(core.cylinder("hx_inlet", HOSE_R + 0.001, z_top - (HX_Z + 0.026), (s * HOSE_X, HOSE_Y, (z_top + HX_Z + 0.026) / 2),
                              core.Z, 20, M(steel)))
    return core.join(f"engine_heat_exchanger_{SIDE[s]}", objs)


def heater_hose(s):
    pts = [(0.222, SH_Y1 + 0.018 + GAP, 0.168), (0.222, SH_Y1 + 0.030, 0.168), (0.224, 0.205, 0.166), (0.226, 0.262, 0.150),
           (0.214, 0.312, 0.122), (0.192, 0.343, 0.090), (HOSE_X, HOSE_Y, 0.056), (HOSE_X, HOSE_Y, 0.027)]
    obj = hose(f"engine_heater_hose_{SIDE[s]}", [(s * x, y, z) for x, y, z in pts], HOSE_R, "rubber_seal", 14, 7, corrugated=0.0009)
    core.shade(obj, True, 70.0)
    return obj


def muffler():
    steel = "exhaust"
    h = MUF_HALF
    profile = [(0.0, -h - 0.018), (0.030, -h - 0.016), (0.055, -h - 0.008), (MUF_R - 0.002, -h + 0.004), (MUF_R, -h + 0.014),
               (MUF_R + 0.0018, -h + 0.016), (MUF_R + 0.0018, -h + 0.020), (MUF_R, -h + 0.022), (MUF_R, h - 0.022),
               (MUF_R + 0.0018, h - 0.020), (MUF_R + 0.0018, h - 0.016), (MUF_R, h - 0.014), (MUF_R - 0.002, h - 0.004),
               (0.055, h + 0.008), (0.030, h + 0.016), (0.0, h + 0.018)]
    objs = [core.revolve("muffler_body", profile, 40, core.X, (0.0, MUF_Y, MUF_Z), M(steel), sharp_angle=35.0)]
    for s in (1, -1):
        # inlet from the heat exchanger (front cylinder) with its clamp
        objs.append(core.cylinder("muffler_inlet", 0.0170, 0.030, (s * HX_X, 0.403 + GAP, HX_Z), core.Y, 16, M(steel)))
        objs.append(core.tube("muffler_clamp", 0.0220, 0.0182, 0.012, (s * HX_X, 0.386, HX_Z), core.Y, 20, M("steel")))
        # stub that bolts to the rear cylinder's port
        port_y = CYL[s][1] + 0.050
        stub = [(0.232, port_y, -0.0640), (0.232, port_y, -0.0690), (0.232, port_y + 0.0035, -0.0775),
                (0.234, port_y + 0.012, -0.0835), (0.240, port_y + 0.026, -0.0845), (0.247, 0.352, -0.078), (0.251, 0.377, -0.066),
                (0.252, 0.403, -0.046), (0.250, 0.428, -0.030)]
        objs.append(hose("muffler_stub", [(s * x, y, z) for x, y, z in stub], 0.0165, steel, 12, 6))
        objs.append(prism("muffler_flange", rrect(s * 0.230, port_y, 0.058, 0.036, 0.010), "xy", -0.065, -0.060 - GAP, steel))
        for dx in (-0.0225, 0.0225):
            objs.append(core.bolt("muffler_nut", 0.0060, 0.002, 0.005, (s * 0.230 + dx, port_y, -0.065), (0, 0, -1), M("zinc")))
        # outlet stub that the tailpipe slips over
        objs.append(core.cylinder("muffler_outlet", 0.0165, 0.056, (s * TIP_X, MUF_Y + 0.052, TIP_Z), core.Y, 16, M(steel)))
    return core.join("engine_muffler", objs)


def tailpipe(s):
    y0 = MUF_Y + 0.070
    length = TIP_Y - y0
    objs = [core.tube("tailpipe", 0.0205, 0.0176, length, (s * TIP_X, y0 + length / 2, TIP_Z), core.Y, 28, M("chrome"), 0.0012),
            core.tube("tailpipe_clamp", 0.0235, 0.0206, 0.012, (s * TIP_X, y0 + 0.010, TIP_Z), core.Y, 24, M("steel")),
            core.bolt("tailpipe_clamp_bolt", 0.005, 0.0015, 0.004, (s * TIP_X, y0 + 0.010, TIP_Z - 0.0235), (0, 0, -1), M("zinc"))]
    return core.join(f"exhaust_tailpipe_{SIDE[s]}", objs)


# ---------------------------------------------------------------------------------------------------------------------
# assembly
# ---------------------------------------------------------------------------------------------------------------------
def _orient_shells(obj):
    """Make every closed shell of an object face outwards (signed volume), whatever the lathe or the join left behind.

    Returns (shells, open shells, shells that had to be turned inside out).
    """
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.index_update()
    bm.edges.index_update()
    seen = [False] * len(bm.faces)
    shells = open_shells = turned = 0
    for seed in bm.faces:
        if seen[seed.index]:
            continue
        seen[seed.index] = True
        island, stack = [seed], [seed]
        while stack:
            face = stack.pop()
            for edge in face.edges:
                for other in edge.link_faces:
                    if not seen[other.index]:
                        seen[other.index] = True
                        island.append(other)
                        stack.append(other)
        shells += 1
        closed, consistent = True, True
        for face in island:
            for loop in face.loops:
                links = loop.edge.link_loops
                if len(links) != 2:
                    closed = False
                elif links[0].vert == links[1].vert:      # both faces run along the edge the same way
                    consistent = False
        if not closed:
            open_shells += 1
            cs = np.array([tuple(f.calc_center_median()) for f in island])
            print(f"OPEN shell in {obj.name}: {len(island)} faces, x {cs[:, 0].min():+.3f}..{cs[:, 0].max():+.3f} "
                  f"y {cs[:, 1].min():+.3f}..{cs[:, 1].max():+.3f} z {cs[:, 2].min():+.3f}..{cs[:, 2].max():+.3f}", flush=True)
            bad = {}
            for face in island:
                for loop in face.loops:
                    if len(loop.edge.link_loops) != 2:
                        bad[loop.edge.index] = (len(loop.edge.link_loops), tuple(round(c, 4) for c in (loop.edge.verts[0].co + loop.edge.verts[1].co) / 2))
            for k, (count, mid) in list(bad.items())[:12]:
                print(f"   edge with {count} faces at {mid}", flush=True)
            print(f"   {len(bad)} such edges", flush=True)
            continue
        if not consistent:
            bmesh.ops.recalc_face_normals(bm, faces=island)
        volume = 0.0
        for face in island:
            v = [w.co for w in face.verts]
            for i in range(1, len(v) - 1):
                volume += v[0].dot(v[i].cross(v[i + 1]))
        if volume < 0.0:
            bmesh.ops.reverse_faces(bm, faces=island)
            turned += 1
    if turned:
        bm.to_mesh(obj.data)
        obj.data.update()
    bm.free()
    return shells, open_shells, turned


def _interference_report(reg):
    """Print every pair of engine parts whose surfaces cross (development aid)."""
    trees = {}
    for part in reg:
        if not (part.id.startswith("engine_") or part.id.startswith("exhaust_")):
            continue
        bm = bmesh.new()
        lo, hi = None, None
        for obj in part.objects:
            bm.from_mesh(obj.data)
            a, b = core.bounds(obj)
            lo = a if lo is None else np.minimum(lo, a)
            hi = b if hi is None else np.maximum(hi, b)
        centres = np.array([tuple(f.calc_center_median()) for f in bm.faces]) - OFF
        trees[part.id] = (BVHTree.FromBMesh(bm), lo, hi, centres)
        bm.free()
    ids = sorted(trees)
    hits = 0
    for i, a in enumerate(ids):
        ta, lo_a, hi_a, centres = trees[a]
        for b in ids[i + 1:]:
            tb, lo_b, hi_b, _ = trees[b]
            if np.any(lo_a > hi_b) or np.any(lo_b > hi_a):
                continue
            pairs = ta.overlap(tb)
            if pairs:
                hits += 1
                text = f"CROSS {a} x {b}: {len(pairs)} pairs"
                for label, cs, idx in ((a, centres, {ia for ia, _ in pairs}), (b, trees[b][3], {ib for _, ib in pairs})):
                    where = cs[sorted(idx)]
                    lo_w, hi_w = where.min(0), where.max(0)
                    text += (f" | {label.split('_', 1)[1]} x {lo_w[0]:+.3f}..{hi_w[0]:+.3f} y {lo_w[1]:+.3f}..{hi_w[1]:+.3f} "
                             f"z {lo_w[2]:+.3f}..{hi_w[2]:+.3f}")
                print(text)
    print(f"CROSS_TOTAL {hits} pairs", flush=True)


def build(reg: core.Registry):
    made = []                                   # (object, group, pt, en, pivot, axis, info_pt, info_en)

    def add(obj, pt, en, info_pt, info_en, pivot=None, axis=None, group="engine"):
        made.append((obj, group, pt, en, pivot, axis, info_pt, info_en))

    add(crankcase(), "Carcaça do motor", "Crankcase",
        "Carcaça de liga leve em duas metades; abriga o virabrequim e o comando e guarda o óleo.",
        "Two-piece light-alloy case; it houses the crankshaft and camshaft and holds the oil.")
    add(strainer_cover(), "Tampa da peneira de óleo", "Oil strainer cover",
        "Tampa da peneira de óleo no fundo do cárter, com o bujão de dreno no centro.",
        "Oil strainer cover under the sump, with the drain plug in its centre.")
    add(flywheel(), "Volante do motor com embreagem", "Flywheel and clutch",
        "Volante com a embreagem; a cremalheira na borda recebe o motor de arranque.",
        "Flywheel with the clutch; the ring gear on its rim meshes with the starter.")
    for s, pt, pt_f, en in ((1, "esquerdo", "esquerda", "Left"), (-1, "direito", "direita", "Right")):
        add(cylinders(s), f"Cilindros do lado {pt}", f"{en} cylinders",
            "Dois cilindros de ferro fundido com aletas; o ar da ventoinha passa entre elas e leva o calor.",
            "Two finned cast-iron cylinders; air from the fan flows between the fins and carries the heat away.")
        add(head(s), f"Cabeçote {pt}", f"{en} cylinder head",
            "Cabeçote de liga leve para dois cilindros, com as válvulas, as velas e as saídas de escape.",
            "Light-alloy head for two cylinders, with the valves, the spark plugs and the exhaust ports.")
        add(valve_cover(s), f"Tampa de válvulas {pt_f}", f"{en} valve cover",
            "Tampa de aço presa por um grampo de arame; cobre os balancins das válvulas.",
            "Steel cover held by a wire bail; it covers the valve rockers.")
        add(pushrod_tubes(s), f"Tubos das varetas do lado {pt}", f"{en} pushrod tubes",
            "Tubos que protegem as varetas das válvulas e devolvem o óleo do cabeçote à carcaça.",
            "Tubes that shield the valve pushrods and return oil from the head to the case.")
        add(cylinder_tin(s), f"Chapa de arrefecimento {pt_f}", f"{en} cylinder cover plate",
            "Chapa que cobre os cilindros e obriga o ar da ventoinha a passar pelas aletas.",
            "Cover plate over the cylinders that forces the fan air through the fins.")
        add(heat_exchanger(s), f"Trocador de calor {pt}", f"{en} heat exchanger",
            "Trocador de calor: o ar passa em volta do tubo de escape quente e aquece a cabine.",
            "Heat exchanger: air flows around the hot exhaust pipe and warms the cabin.")
        add(heater_hose(s), f"Mangueira de ar quente {pt_f}", f"{en} heater hose",
            "Mangueira que leva ar limpo da coifa da ventoinha ao trocador de calor.",
            "Hose that takes fresh air from the fan housing to the heat exchanger.")
        add(tailpipe(s), f"Ponteira de escape {pt_f}", f"{en} tailpipe",
            "Ponteira cromada do escapamento, presa por abraçadeira na saída do silencioso.",
            "Chrome exhaust tailpipe, clamped onto the muffler outlet.")
    add(fan_shroud(), "Coifa da ventoinha", "Fan housing",
        "Coifa de chapa que conduz o ar da ventoinha para os cilindros e os cabeçotes.",
        "Sheet-metal housing that ducts the fan's air down to the cylinders and heads.")
    fan_obj, fan_pivot = fan()
    add(fan_obj, "Ventoinha de arrefecimento", "Cooling fan",
        "Ventoinha radial na ponta do eixo do dínamo; gira 1,8 vez a cada volta do virabrequim.",
        "Radial fan on the end of the generator shaft; it turns 1.8 times per crankshaft turn.", fan_pivot, (0, 1, 0))
    add(oil_cooler(), "Radiador de óleo", "Oil cooler",
        "Radiador de óleo em pé dentro da coifa, resfriado pelo mesmo ar da ventoinha.",
        "Upright oil cooler inside the fan housing, cooled by the same fan air.")
    add(rear_tin(), "Chapa traseira do motor", "Rear engine cover plate",
        "Chapa traseira; mantém o calor do escapamento fora do ar limpo do compartimento do motor.",
        "Rear cover plate; it keeps the exhaust heat out of the engine bay's clean air.")
    add(front_tin(), "Chapa dianteira do motor", "Front engine cover plate",
        "Chapa dianteira; fecha o compartimento do motor do lado do câmbio.",
        "Front cover plate; it closes the engine bay on the gearbox side.")
    add(generator(), "Dínamo", "Generator",
        "Dínamo de 6 volts com o regulador de tensão em cima; o mesmo eixo move a ventoinha.",
        "6-volt generator with the voltage regulator on top; the same shaft drives the fan.")
    pulley_obj, pulley_pivot = generator_pulley()
    add(pulley_obj, "Polia do dínamo", "Generator pulley",
        "Polia bipartida; calços entre as duas metades ajustam a tensão da correia.",
        "Split pulley; shims between its two halves set the belt tension.", pulley_pivot, (0, 1, 0))
    crank_obj, crank_pivot = crank_pulley()
    add(crank_obj, "Polia do virabrequim", "Crankshaft pulley",
        "Polia do virabrequim; move a correia e traz a marca de ponto da ignição.",
        "Crankshaft pulley; it drives the belt and carries the ignition timing mark.", crank_pivot, (0, 1, 0))
    add(fan_belt(), "Correia", "Fan belt",
        "Correia em V que leva o giro do virabrequim ao dínamo e à ventoinha.",
        "V-belt that carries the crankshaft's rotation to the generator and the fan.")
    add(intake_manifold(), "Coletor de admissão", "Intake manifold",
        "Coletor em T que leva a mistura do carburador aos dois cabeçotes.",
        "T-shaped manifold that carries the mixture from the carburettor to both heads.")
    add(carburetor(), "Carburador Solex 28 PICT", "Solex 28 PICT carburettor",
        "Carburador de corpo simples e fluxo descendente; mistura o ar com a gasolina.",
        "Single-barrel downdraught carburettor; it mixes the air with the petrol.")
    add(air_cleaner(), "Filtro de ar em banho de óleo", "Oil-bath air cleaner",
        "Filtro em banho de óleo: o ar passa por uma malha molhada de óleo, que segura a poeira.",
        "Oil-bath cleaner: the air passes through an oil-wetted mesh that traps the dust.")
    add(distributor(), "Distribuidor", "Distributor",
        "Distribuidor; manda a alta tensão da bobina para a vela de cada cilindro na hora certa.",
        "Distributor; it sends the coil's high voltage to each cylinder's spark plug at the right moment.")
    add(ignition_coil(), "Bobina de ignição", "Ignition coil",
        "Bobina; transforma a baixa tensão da bateria na alta tensão da faísca.",
        "Coil; it turns the battery's low voltage into the high voltage for the spark.")
    add(ignition_leads(), "Cabos de vela", "Ignition leads",
        "Cabos de vela e o cabo da bobina, com os terminais das quatro velas.",
        "Spark-plug leads and the coil lead, with the four plug connectors.")
    add(fuel_pump(), "Bomba de combustível", "Fuel pump",
        "Bomba mecânica de diafragma, com a mangueira que leva a gasolina ao carburador.",
        "Mechanical diaphragm pump, with the hose that takes the petrol to the carburettor.")
    add(oil_filler(), "Bocal de óleo com respiro", "Oil filler and breather",
        "Bocal de abastecimento de óleo, com o respiro do cárter.",
        "Oil filler neck with the crankcase breather.")
    add(dipstick(), "Vareta de óleo", "Oil dipstick",
        "Vareta que mostra o nível do óleo no cárter.",
        "Dipstick that shows the oil level in the sump.")
    add(muffler(), "Silencioso", "Muffler",
        "Silencioso transversal; junta o escape dos quatro cilindros.",
        "Transverse muffler; it collects the exhaust of all four cylinders.")

    flip = any("engine-under" in a for a in sys.argv)
    check = any("engine-check" in a for a in sys.argv)
    for obj, group, pt, en, pivot, axis, info_pt, info_en in made:
        shells, open_shells, turned = _orient_shells(obj)
        if check and (open_shells or turned):
            print(f"AUDIT {obj.name}: {shells} shells, {open_shells} open, {turned} turned outwards", flush=True)
        core.moved(obj, tuple(OFF))
        if flip:
            core.rotated(obj, core.Y, math.pi, (0.0, 0.0, 0.50))
        if pivot is not None:
            pivot = tuple(float(v) for v in (np.asarray(pivot, dtype=float) + OFF))
        reg.add(obj.name, group, pt, en, obj, pivot, axis, info_pt, info_en)

    if check:
        print("AUDIT_DONE", flush=True)
        _interference_report(reg)
