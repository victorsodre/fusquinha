"""Wheels: 5.60-15 crossply tyre with a narrow whitewall, 4J x 15 five-bolt steel wheel, chrome hubcap, brake drum.

Everything is built once in a local frame (wheel axis = X, outboard = +X, wheel centre at the origin) and then
copied to the four corners; right-hand wheels are mirror images so the whitewall always faces outwards.
"""
from __future__ import annotations

import math

import bmesh
import bpy
import numpy as np

from . import core, datums as D
from .materials import M

R_TYRE = D.TYRE_DIAMETER / 2          # 0.3215
R_SEAT = D.RIM_DIAMETER / 2           # 0.1905 bead seat
HALF_SECTION = D.TYRE_SECTION_WIDTH / 2
HALF_RIM = D.RIM_WIDTH / 2            # 0.0508 between the flanges
R_FLANGE = R_SEAT + 0.0135
FACE_X = D.WHEEL_OFFSET               # wheel mounting face, outboard of the rim centre line
SEGMENTS = 96


# ----------------------------------------------------------------------------------------------------------------------
def _sidewall(n=22):
    """Outboard sidewall from the tread edge down to the bead: list of (radius, axial) and the whitewall flags."""
    key = np.array([
        (0.3180, 0.0500), (0.3125, 0.0590), (0.3020, 0.0660), (0.2840, 0.0712), (0.2600, 0.0735),
        (0.2380, 0.0718), (0.2200, 0.0668), (0.2085, 0.0612), (0.2010, 0.0560), (0.1930, 0.0505),
    ])
    curve = core.catmull_rom(key, 12)
    radius = curve[:, 0][::-1]
    axial = curve[:, 1][::-1]
    lo, hi = D.WHITEWALL_INNER_R, D.WHITEWALL_OUTER_R
    radii = sorted(set(np.round(np.concatenate([
        np.linspace(key[0, 0], hi + 0.0130, 5), [hi + 0.0085, hi + 0.0040, hi + 0.0012, hi, hi - 0.0010],
        np.linspace(hi - 0.008, lo + 0.008, 3), [lo + 0.0010, lo, lo - 0.0012], np.linspace(lo - 0.0045, key[-1, 0], 4)]), 5)), reverse=True)
    pts, white = [], []
    for r in radii:
        a = float(np.interp(r, radius, axial))
        inside = lo - 1e-9 <= r <= hi + 1e-9
        raised = 0.0009 if lo + 0.0005 <= r <= hi - 0.0005 else (0.0009 if inside else 0.0)
        # a fine scuff rib just outside the whitewall
        rib = 0.0012 * math.exp(-((r - (hi + 0.0085)) / 0.0022) ** 2)
        pts.append((r, a + raised + rib))
        white.append(inside)
    return pts, white


def tyre(name="tyre"):
    """Crossply tyre with five ribs and four zig-zag grooves. Outboard (whitewall) side is +X."""
    side, white = _sidewall()
    grooves = [-0.0335, -0.0112, 0.0112, 0.0335]      # groove centre lines (axial)
    groove_w, groove_d = 0.0052, 0.0070
    zig_amp, zig_n, per = 0.0030, 26, 4
    sections = zig_n * per
    crown = lambda a: R_TYRE - 0.0034 * (a / 0.050) ** 2
    rows, flags = [], None
    for s in range(sections):
        phase = (s % per) / per
        tri = 1.0 - 4.0 * abs(phase - 0.5)              # -1..1 triangle wave
        tread = []
        cursor = -0.0500
        for k, g in enumerate(grooves):
            c = g + zig_amp * tri * (1 if k % 2 == 0 else -1)
            left, right = c - groove_w / 2, c + groove_w / 2
            mid = (cursor + left) / 2
            tread += [(crown(mid), mid), (crown(left), left), (crown(left) - groove_d, left + 0.0009),
                      (crown(right) - groove_d, right - 0.0009), (crown(right), right)]
            cursor = right
        mid = (cursor + 0.0500) / 2
        tread.append((crown(mid), mid))
        inboard = [(r, -a) for r, a in side[::-1]]
        section = inboard + [(crown(-0.0500), -0.0500)] + tread + [(crown(0.0500), 0.0500)] + list(side)
        if flags is None:
            flags = [False] * (len(inboard) + 1 + len(tread) + 1) + list(white)
        ang = core.TAU * s / sections
        prof = np.array(section)
        rows.append(np.stack([prof[:, 1], prof[:, 0] * math.cos(ang), prof[:, 0] * math.sin(ang)], axis=1))
    obj = core.loft(name, rows, M("rubber"), closed_u=True, closed_v=False, cap=False, sharp_angle=38.0)
    # whitewall faces: both profile points of the face are flagged
    obj.data.materials.append(M("whitewall"))
    m = len(rows[0])
    flags = np.array(flags)
    for poly in obj.data.polygons:
        cols = [v % m for v in poly.vertices]
        if all(flags[c] for c in cols):
            poly.material_index = 1
    # the loft above walks the section from inboard to outboard while the angle grows: fix the winding by the centroid
    _face_outwards_from_ring(obj, R_SEAT + 0.07)
    core.shade(obj, True, 38.0)
    return obj


def _face_outwards_from_ring(obj, ring_radius):
    """Orient the normals of a torus-like shell away from its core circle (radius `ring_radius` around X)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    flip = []
    for f in bm.faces:
        c = f.calc_center_median()
        radial = math.hypot(c.y, c.z)
        core_point = (0.0, c.y / radial * ring_radius, c.z / radial * ring_radius) if radial > 1e-9 else (0.0, 0.0, 0.0)
        out = (c.x - core_point[0], c.y - core_point[1], c.z - core_point[2])
        if f.normal.x * out[0] + f.normal.y * out[1] + f.normal.z * out[2] < 0:
            flip.append(f)
    if flip:
        bmesh.ops.reverse_faces(bm, faces=flip)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def rim(name="rim"):
    """Rolled steel rim, pearl white: two flanges, bead seats and the drop centre (closed ring, 3 mm sheet)."""
    t = 0.0030
    outer = np.array([   # tyre side of the sheet, outboard (+) to inboard (-): (radius, axial)
        (R_FLANGE - 0.0010, HALF_RIM + 0.0105), (R_FLANGE, HALF_RIM + 0.0070), (R_FLANGE - 0.0030, HALF_RIM + 0.0022),
        (R_SEAT + 0.0030, HALF_RIM), (R_SEAT, HALF_RIM - 0.0045), (R_SEAT - 0.0012, HALF_RIM - 0.0190),
        (0.1760, HALF_RIM - 0.0260), (0.1690, HALF_RIM - 0.0320), (0.1680, -0.0130), (0.1720, -0.0200),
        (R_SEAT - 0.0012, -HALF_RIM + 0.0190), (R_SEAT, -HALF_RIM + 0.0045), (R_SEAT + 0.0030, -HALF_RIM),
        (R_FLANGE - 0.0030, -HALF_RIM - 0.0022), (R_FLANGE, -HALF_RIM - 0.0070), (R_FLANGE - 0.0010, -HALF_RIM - 0.0105),
    ])
    # offset towards the axis for the visible (air) side of the sheet
    d = np.gradient(outer, axis=0)
    nrm = np.stack([-d[:, 1], d[:, 0]], axis=1)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    nrm *= np.sign(-nrm[:, 0].mean()) if abs(nrm[:, 0].mean()) > 1e-6 else 1.0
    inner = outer + nrm * t
    inner[0] = outer[0] + (-0.0026, 0.0018)      # rolled lips
    inner[-1] = outer[-1] + (-0.0026, -0.0018)
    profile = np.concatenate([outer, inner[::-1], outer[:1]])
    obj = core.revolve(name, profile[:, [0, 1]], 80, core.X, (0, 0, 0), M("wheel_white"), sharp_angle=50.0)
    core.recalc_outside(obj)
    core.shade(obj, True, 50.0)
    return obj


def disc(name="disc"):
    """Pressed wheel centre, gloss black: mounting ring for the five bolts, dished face with ten cooling slots."""
    t = 0.0035
    face = np.array([    # outboard face from the centre hole outwards: (radius, axial)
        (0.0760, FACE_X + 0.0005), (0.0800, FACE_X + 0.0030), (0.1180, FACE_X + 0.0030), (0.1260, FACE_X - 0.0005),
        (0.1330, FACE_X - 0.0090), (0.1420, FACE_X - 0.0150), (0.1560, FACE_X - 0.0170), (0.1640, FACE_X - 0.0135),
        (0.1688, FACE_X - 0.0060), (0.1692, FACE_X + 0.0040),
    ])
    back = face.copy()
    back[:, 1] -= t
    back[-1] = (0.1692, FACE_X - 0.0240)
    back[-2] = (0.1650, FACE_X - 0.0200)
    profile = np.concatenate([face, back[::-1], face[:1]])
    obj = core.revolve(name, profile, 120, core.X, (0, 0, 0), M("black_gloss"), sharp_angle=42.0)
    core.recalc_outside(obj)
    # ten slots between the hubcap edge and the rim
    cutters = []
    for k in range(10):
        ang = core.TAU * (k + 0.5) / 10
        slot = core.extrude(f"slot{k}", core.rounded_rect(0.046, 0.0125, 0.0061, 4), 0.08, core.X, (FACE_X - 0.02, 0, 0))
        core.transform(slot, location=(0, 0, 0.1490))
        core.rotated(slot, core.X, ang)
        cutters.append(slot)
    cutter = core.join("slots", cutters)
    mod = obj.modifiers.new("slots", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter
    core.apply_modifiers(obj)
    bpy.data.objects.remove(cutter, do_unlink=True)
    core.shade(obj, True, 42.0)
    return obj


def lug_bolts(name="bolts"):
    out = []
    for k in range(D.WHEEL_BOLTS):
        ang = core.TAU * k / D.WHEEL_BOLTS + math.pi / 2
        r = D.WHEEL_BOLT_CIRCLE / 2
        out.append(core.bolt(f"{name}{k}", 0.0140, 0.012, 0.0095, (FACE_X + 0.0030, r * math.cos(ang), r * math.sin(ang)),
                             core.X, M("steel")))
    return core.join(name, out)


def _vw_emblem(radius, x, material):
    """Raised VW roundel: ring plus the V over the W (thin chrome bars)."""
    bar_w, bar_h = radius * 0.13, radius * 0.10
    def stroke(points):
        pts = np.array(points) * radius
        path = np.stack([np.full(len(pts), x), pts[:, 0], pts[:, 1]], axis=1)
        prof = core.rounded_rect(bar_h * 2, bar_w, bar_h * 0.45, 3)
        return core.sweep("stroke", path, prof, material, up=(1, 0, 0), fixed_up=True, cap=True, sharp_angle=60.0)
    parts = [
        stroke([(-0.47, 0.83), (0.0, 0.10), (0.47, 0.83)]),                                              # V
        stroke([(-0.93, 0.05), (-0.42, -0.86), (0.0, -0.06), (0.42, -0.86), (0.93, 0.05)]),              # W
    ]
    ring = core.torus("ring", radius * 0.99, bar_h * 0.95, (x, 0, 0), core.X, 48, 8, material)
    return core.join("emblem", parts + [ring])


def hubcap(name="hubcap"):
    """Domed chrome hubcap with the VW roundel on its flat crown."""
    r_out, dome = D.HUBCAP_DIAMETER / 2, 0.050
    x0 = FACE_X + 0.0045
    prof = [(0.0, x0 + dome)]
    crown = 0.034
    prof.append((crown, x0 + dome))
    prof.append((crown + 0.004, x0 + dome - 0.0012))
    for t in np.linspace(0.0, 1.0, 16)[1:]:
        ang = t * math.pi / 2
        r = crown + 0.004 + (r_out - crown - 0.010) * math.sin(ang) ** 0.92
        prof.append((r, x0 + (dome - 0.0012) * math.cos(ang) ** 0.75 + 0.0045))
    prof += [(r_out - 0.002, x0 + 0.0030), (r_out, x0), (r_out - 0.0015, x0 - 0.0035), (r_out - 0.0060, x0 - 0.0045),
             (r_out - 0.0100, x0 - 0.0030), (0.0, x0 - 0.0030)]
    shell = core.revolve(name, prof, 72, core.X, (0, 0, 0), M("chrome"), sharp_angle=32.0)
    emblem = _vw_emblem(crown * 0.80, x0 + dome + 0.0002, M("chrome"))
    return core.join(name, [shell, emblem])


def brake_drum(name="drum"):
    """Cast drum with its hub, bearing cap and the five threaded bosses; dark raw iron."""
    r_in = D.BRAKE_DRUM_INNER_DIAMETER / 2
    r_out = r_in + 0.012
    f = FACE_X
    prof = [   # (radius, axial) from the outboard hub tip, around the outside, to the inboard open edge
        (0.0, f + 0.030), (0.020, f + 0.030), (0.024, f + 0.026), (0.026, f + 0.016), (0.045, f + 0.010),
        (0.060, f + 0.0005), (0.118, f + 0.0005), (0.122, f - 0.004), (r_out - 0.004, f - 0.006), (r_out, f - 0.010),
        (r_out, f - 0.022), (r_out + 0.004, f - 0.024), (r_out + 0.004, f - 0.028), (r_out, f - 0.030),
        (r_out, f - 0.060), (r_out + 0.003, f - 0.062), (r_out + 0.003, f - 0.068), (r_in, f - 0.068),
        (r_in, f - 0.014), (0.0, f - 0.014),
    ]
    drum = core.revolve(name, prof, 64, core.X, (0, 0, 0), M("steel_dark"), sharp_angle=40.0)
    cap = core.revolve(name + ".cap", [(0.0, f + 0.044), (0.012, f + 0.043), (0.019, f + 0.037), (0.021, f + 0.030),
                                       (0.021, f + 0.026), (0.0, f + 0.026)], 32, core.X, (0, 0, 0), M("steel"))
    return core.join(name, [drum, cap])


def backing_plate(name="backing"):
    """Stationary brake backing plate behind the drum (black)."""
    f = FACE_X
    r = D.BRAKE_DRUM_INNER_DIAMETER / 2 + 0.019
    prof = [(0.030, f - 0.071), (r - 0.006, f - 0.071), (r, f - 0.066), (r, f - 0.062), (r - 0.002, f - 0.062),
            (r - 0.008, f - 0.068), (r - 0.008, f - 0.074), (0.030, f - 0.074), (0.030, f - 0.071)]
    return core.revolve(name, prof, 48, core.X, (0, 0, 0), M("black_satin"), sharp_angle=40.0)


# ----------------------------------------------------------------------------------------------------------------------
NAMES = {
    "front_left": ("dianteiro esquerdo", "dianteira esquerda", "front left"),
    "front_right": ("dianteiro direito", "dianteira direita", "front right"),
    "rear_left": ("traseiro esquerdo", "traseira esquerda", "rear left"),
    "rear_right": ("traseiro direito", "traseira direita", "rear right"),
}


def place(obj, key):
    """Move a locally built wheel component to its corner (mirrored on the right-hand side)."""
    cx, cy, cz = D.WHEEL_CENTERS[key]
    if cx < 0:
        core.transform(obj, scale=(-1.0, 1.0, 1.0))
    return core.moved(obj, (cx, cy, cz))


def build(reg: core.Registry):
    for key, center in D.WHEEL_CENTERS.items():
        masc, fem, en = NAMES[key]
        axis = core.X
        reg.add(f"tyre_{key}", "wheels", f"Pneu {masc}", f"{en.capitalize()} tyre", place(tyre(f"tyre_{key}"), key), center, axis,
                "Pneu diagonal 5.60-15 com faixa branca estreita; 643 mm de diâmetro.",
                "5.60-15 crossply tyre with a narrow whitewall; 643 mm in diameter.")
        wheel = core.join(f"wheel_{key}", [place(rim(f"rim_{key}"), key), place(disc(f"disc_{key}"), key),
                                           place(lug_bolts(f"bolts_{key}"), key)])
        reg.add(f"wheel_{key}", "wheels", f"Roda {fem}", f"{en.capitalize()} wheel", wheel, center, axis,
                "Roda de aço 4J x 15, cinco parafusos em círculo de 205 mm, aro branco-pérola e centro preto.",
                "4J x 15 steel wheel, five bolts on a 205 mm circle, pearl-white rim and black centre.")
        reg.add(f"hubcap_{key}", "wheels", f"Calota {fem}", f"{en.capitalize()} hubcap", place(hubcap(f"hubcap_{key}"), key), center, axis,
                "Calota cromada abaulada, presa por pressão em cinco grampos da roda.",
                "Domed chrome hubcap, snapped onto five spring clips on the wheel.")
        drum = core.join(f"brake_drum_{key}", [place(brake_drum(f"drum_{key}"), key)])
        reg.add(f"brake_drum_{key}", "mechanical", f"Tambor de freio {masc}", f"{en.capitalize()} brake drum", drum, center, axis,
                "Tambor de freio de 230 mm de diâmetro interno; a roda é parafusada direto nele.",
                "Brake drum, 230 mm inner diameter; the wheel bolts straight onto it.")
        reg.add(f"brake_plate_{key}", "mechanical", f"Espelho de freio {masc}", f"{en.capitalize()} brake backing plate",
                place(backing_plate(f"plate_{key}"), key), center, axis,
                "Espelho fixo que segura as sapatas e o cilindro de freio.",
                "Fixed backing plate that carries the brake shoes and wheel cylinder.")
