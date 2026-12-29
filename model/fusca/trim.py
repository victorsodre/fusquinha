"""Lamps and exterior trim: bumpers, headlights, indicators, tail lights, licence plates, handles, wipers,
door mirror, aerial and horn grilles of the 1965 car (European bumpers, sloping pre-1967 headlights).

Every component is built in its own local frame and put on the car by an anchor from `fusca/datums.py`:
a position (always) and a direction (the datum named below when it exists, otherwise the value measured on the
reference body, written next to it in the code). Moving a component later only takes a new anchor value.

    component          position datum                                                 optional datums
    bumpers            FRONT/REAR_BUMPER_FACE_Y, BUMPER_Z, FRONT/REAR_BUMPER_HALF_WIDTH   BUMPER_GUARD_X, BUMPER_BRACKET_ENTRY_X, BUMPER_BRACKET_REACH
    headlight          HEADLIGHT_CENTER (centre of the opening in the fender),            HEADLIGHT_HOLE_DIAMETER
                       HEADLIGHT_AXIS, HEADLIGHT_RIM_DIAMETER
    front indicator    FRONT_INDICATOR_CENTER (centre of the foot, on the fender)         FRONT_INDICATOR_NORMAL, FRONT_INDICATOR_FORWARD
    tail light         TAILLIGHT_CENTER (centre of the foot, on the fender)               TAILLIGHT_NORMAL
    plates             FRONT_PLATE_CENTER (centre of the sheet),                          FRONT_PLATE_NORMAL, REAR_PLATE_NORMAL
                       REAR_PLATE_CENTER (on the lid, under the middle of the sheet)
    plate lamp         just above the rear plate                                          PLATE_LIGHT_CENTER, PLATE_LIGHT_NORMAL
    door handle        DOOR_HANDLE_CENTER (on the door skin, middle of the handle)        DOOR_HANDLE_NORMAL
    hood handle        HOOD_HANDLE_CENTER (on the hood, between the two feet)             HOOD_HANDLE_NORMAL
    engine lid handle  ENGINE_LID_HANDLE_CENTER (on the lid)                              ENGINE_LID_HANDLE_NORMAL
    wipers             WIPER_PIVOTS (spindles on the cowl), WINDSHIELD_NORMAL,            WIPER_PARK_SIGN, WINDSHIELD_HALF_WIDTH
                       WINDSHIELD_BASE (a point of the glass at its lower edge)           WIPER_PIVOT_NORMAL (cowl, for the grommet)
    door mirror        MIRROR_BASE (foot of the arm, on the door by the vent window)      MIRROR_NORMAL
    aerial             ANTENNA_BASE (centre of the black foot, on the panel)              ANTENNA_NORMAL, ANTENNA_MAST
    horn grilles       HORN_GRILLE_CENTER (centre of the opening in the fender)           HORN_GRILLE_NORMAL, HORN_GRILLE_SIZE

Left-hand parts are built and mirrored for the right. Tail-light housings and the plate lamp are body colour, as
on the real 1962-67 cars (two constants below turn them chrome). The wipers rest pointing to the driver's side,
as in the official 1965 photo. Every part goes through `solidity()` when it is registered: closed shells, faces out.
"""
from __future__ import annotations

import math

import bmesh
import numpy as np
from mathutils import Matrix

from . import core, datums as D
from .materials import M

TAILLIGHT_HOUSING_MATERIAL = "paint"     # 1962-67 housings are painted with the body; "chrome" for bright ones
PLATE_LIGHT_MATERIAL = "paint"           # the lamp pod over the rear plate is body colour too
PLATE_SIZE = (0.390, 0.130)              # width, height of both plates (3:1, the texture the app draws)
PLATE_BLANK_UV = (0.5, 0.095)            # a spot of plain background in that texture, for the back and edges
UP = (0.0, 0.0, 1.0)


def _d(name, default):
    """Optional anchor from datums.py."""
    return getattr(D, name, default)


# ----------------------------------------------------------------------------------------------------------------------
# small geometry helpers
# ----------------------------------------------------------------------------------------------------------------------
def unit(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


def frame(origin, z_axis, up=UP):
    """Local frame as a 4x4 array: +Z along `z_axis`, +Y along `up` made perpendicular to it, +X = Y x Z."""
    z = unit(z_axis)
    up = np.asarray(up, dtype=float)
    y = up - z * float(up @ z)
    if np.linalg.norm(y) < 1e-6:
        y = np.array([0.0, 1.0, 0.0]) - z * z[1]
    y = unit(y)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = np.cross(y, z), y, z, np.asarray(origin, dtype=float)
    return m


def place(obj, m):
    """Move an object built in a local frame to the car."""
    return core.transform(obj, matrix=Matrix(np.asarray(m).tolist()))


def world(m, p):
    p = np.asarray(p, dtype=float)
    return p @ m[:3, :3].T + m[:3, 3]


def clean(obj, sharp=35.0, weld=1e-6):
    """Weld coincident points, drop collapsed faces, make the normals point out, shade smooth with hard edges."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=weld)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return core.shade(obj, True, sharp)


def ellipse(a, b, n=32, center=(0.0, 0.0)):
    t = np.linspace(0.0, core.TAU, n, endpoint=False)
    return np.stack([center[0] + a * np.cos(t), center[1] + b * np.sin(t)], axis=1)


def prism(name, outline, z0, z1, material, bevel=0.0, sharp=35.0):
    """Closed solid from a flat outline in the local XY plane between two heights."""
    pts = np.asarray(outline, dtype=float)
    n = len(pts)
    verts = np.concatenate([np.column_stack([pts, np.full(n, z0)]), np.column_stack([pts, np.full(n, z1)])])
    faces = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    faces += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    obj = clean(core.mesh_object(name, verts, faces, material, True, sharp), sharp)
    if bevel > 0:
        core.bevel(obj, bevel, 2, 30.0)
    return obj


def shell(name, outer, inner, material, sharp=35.0):
    """Closed solid between two surfaces given as grids of the same shape (rows, columns, 3)."""
    outer, inner = np.asarray(outer, dtype=float), np.asarray(inner, dtype=float)
    rows, cols = outer.shape[:2]
    verts = np.concatenate([outer.reshape(-1, 3), inner.reshape(-1, 3)])
    o = lambda i, j: i * cols + j
    k = lambda i, j: rows * cols + i * cols + j
    faces = []
    for i in range(rows - 1):
        for j in range(cols - 1):
            faces.append((o(i, j), o(i + 1, j), o(i + 1, j + 1), o(i, j + 1)))
            faces.append((k(i, j), k(i, j + 1), k(i + 1, j + 1), k(i + 1, j)))
        faces.append((o(i, 0), k(i, 0), k(i + 1, 0), o(i + 1, 0)))
        faces.append((o(i, cols - 1), o(i + 1, cols - 1), k(i + 1, cols - 1), k(i, cols - 1)))
    for j in range(cols - 1):
        faces.append((o(0, j), o(0, j + 1), k(0, j + 1), k(0, j)))
        faces.append((o(rows - 1, j), k(rows - 1, j), k(rows - 1, j + 1), o(rows - 1, j + 1)))
    return clean(core.mesh_object(name, verts, faces, material, True, sharp), sharp)


def at_lengths(points, lengths):
    """Points of a polyline at the given distances along it."""
    pts = np.asarray(points, dtype=float)
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    return np.stack([np.interp(lengths, s, pts[:, k]) for k in range(pts.shape[1])], axis=1), s[-1]


def dome_screw(name, radius, center, axis, material="chrome", slot=True):
    """Small domed screw head sitting on a surface."""
    head = core.sphere(name, radius, (0, 0, 0), 14, 6, M(material), scale=(1.0, 1.0, 0.55))
    parts = [head]
    if slot:
        parts.append(core.box(name + ".slot", (radius * 1.5, radius * 0.22, radius * 0.2), (0, 0, radius * 0.5), M("black_matte")))
    return place(core.join(name, parts), frame(center, axis))


def solidity(obj):
    """Turn every closed shell of the mesh so its faces point outwards (signed volume, shell by shell).

    Returns (shells, shells turned, edges that are not shared by exactly two faces)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.index_update()
    seen, shells, turned = set(), 0, 0
    for seed in bm.faces:
        if seed.index in seen:
            continue
        seen.add(seed.index)
        stack, shell_faces = [seed], []
        while stack:
            f = stack.pop()
            shell_faces.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g.index not in seen:
                        seen.add(g.index)
                        stack.append(g)
        shells += 1
        if any(len(e.link_faces) != 2 for f in shell_faces for e in f.edges):
            continue                                   # open shell: nothing to decide, it shows up in the count below
        bmesh.ops.recalc_face_normals(bm, faces=shell_faces)
        volume = 0.0
        for f in shell_faces:
            v0 = f.verts[0].co
            for i in range(1, len(f.verts) - 1):
                volume += v0.dot(f.verts[i].co.cross(f.verts[i + 1].co))
        if volume < 0.0:
            bmesh.ops.reverse_faces(bm, faces=shell_faces)
            turned += 1
    loose = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return shells, turned, loose


CHECKS = []       # (part id, shells, shells turned, open edges, triangles): printed at the end of build()


def add(reg, id, group, label_pt, label_en, objects, pivot=None, axis=None, info_pt="", info_en=""):
    """Register a part after making sure it is made of closed shells that face outwards."""
    objects = list(objects) if isinstance(objects, (list, tuple)) else [objects]
    for obj in objects:
        shells, turned, loose = solidity(obj)
        CHECKS.append((id, shells, turned, loose, core.triangle_count(obj)))
    return reg.add(id, group, label_pt, label_en, objects, pivot, axis, info_pt, info_en)


def both_sides(reg, base, group, pt, en, objects, pivot=None, axis=None, info_pt="", info_en="", masculine=True):
    """Register the left part and its mirror image. `pt` and `en` have a {} for the side word."""
    left = core.join(f"{base}_left", objects)
    right = core.mirrored(left, f"{base}_right")
    sides_pt = ("esquerdo", "direito") if masculine else ("esquerda", "direita")
    flip = lambda v: None if v is None else (-v[0], v[1], v[2])
    add(reg, f"{base}_left", group, pt.format(sides_pt[0]), en.format("Left", "left"), left, pivot, axis, info_pt, info_en)
    add(reg, f"{base}_right", group, pt.format(sides_pt[1]), en.format("Right", "right"), right, flip(pivot), flip(axis), info_pt, info_en)


# ----------------------------------------------------------------------------------------------------------------------
# bumpers: European blade, two overriders and two steel brackets each
# ----------------------------------------------------------------------------------------------------------------------
_PLAN = np.array([(0.00, 0.000), (0.12, 0.004), (0.24, 0.017), (0.36, 0.036), (0.46, 0.064), (0.54, 0.100),
                  (0.61, 0.140), (0.66, 0.182), (0.70, 0.228), (0.72, 0.258), (0.745, 0.300)])
_BLADE_FACE = np.array([   # outer face of the blade: (depth behind its foremost line, height from its centre line)
    (0.0215, -0.0500), (0.0135, -0.0488), (0.0065, -0.0450), (0.0015, -0.0340), (0.0000, -0.0200),
    (0.0008, -0.0040), (0.0042, 0.0130), (0.0105, 0.0290), (0.0200, 0.0410), (0.0320, 0.0480), (0.0460, 0.0500)])
_BLADE_GAUGE = 0.0030
GUARD_X = _d("BUMPER_GUARD_X", 0.330)             # overriders, lateral position
BRACKET_ENTRY_X = _d("BUMPER_BRACKET_ENTRY_X", 0.335)   # where the bracket arm goes into the body
BRACKET_REACH = _d("BUMPER_BRACKET_REACH", 0.280)       # how far behind the face the arm ends


def _plan_depth(x):
    """How far behind its foremost point the blade sits at lateral position x (both bumpers share the curve)."""
    keys = np.concatenate([_PLAN[:0:-1] * (-1.0, 1.0), _PLAN])
    curve = core.catmull_rom(keys, 16)
    return np.interp(np.asarray(x, dtype=float), curve[:, 0], curve[:, 1])


def _face_depth(z):
    """Depth of the blade's outer face at height z from its centre line."""
    return np.interp(z, _BLADE_FACE[:, 1], _BLADE_FACE[:, 0])


class _Bumper:
    """Geometry of one bumper: where its face is and which way is outwards at any lateral position."""

    def __init__(self, face_y, half_width, toward_body):
        self.face_y, self.half_width, self.toward_body, self.z = face_y, half_width, toward_body, D.BUMPER_Z

    def point(self, x, depth=0.0, height=0.0):
        """World point at lateral x, `depth` behind the face along the local normal, `height` above the centre line."""
        c = np.array([x, self.face_y + self.toward_body * float(_plan_depth(x)), self.z + height])
        return c - self.outward(x) * depth

    def lateral(self, x):
        slope = (float(_plan_depth(x + 1e-4)) - float(_plan_depth(x - 1e-4))) / 2e-4
        return unit((1.0, self.toward_body * slope, 0.0))

    def outward(self, x):
        t = self.lateral(x)
        return self.toward_body * np.array([t[1], -t[0], 0.0])

    def frame(self, x, depth=0.0, height=0.0):
        """Local frame at lateral x: +X along the blade, +Y up, +Z outwards."""
        m = np.eye(4)
        o = self.outward(x)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = np.cross((0.0, 0.0, 1.0), o), (0.0, 0.0, 1.0), o, self.point(x, depth, height)
        return m


def _blade(name, b):
    face = _BLADE_FACE
    t = np.gradient(face, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    inner = face + _BLADE_GAUGE * np.stack([t[:, 1], -t[:, 0]], axis=1)
    loop = np.concatenate([face, inner[::-1]])
    profile = np.stack([loop[:, 1], -loop[:, 0]], axis=1)          # (height, outwards)
    xs = np.linspace(-b.half_width, b.half_width, 500)
    dense = np.stack([xs, b.face_y + b.toward_body * _plan_depth(xs), np.full_like(xs, b.z)], axis=1)
    _, total = at_lengths(dense, [0.0])
    end = 0.040
    lengths = np.concatenate([np.linspace(0.0, end, 7), np.linspace(end, total - end, 66)[1:-1], np.linspace(total - end, total, 7)])
    path, _ = at_lengths(dense, lengths)
    k = np.clip(np.minimum(lengths, total - lengths) / end, 0.0, 1.0)
    q = np.sqrt(1.0 - (1.0 - k) ** 2)
    scales = np.stack([0.34 + 0.66 * q, 0.30 + 0.70 * q], axis=1)
    if b.toward_body < 0:                      # rear: walk the other way so the profile still faces outwards
        path, scales = path[::-1], scales[::-1]
    blade = core.sweep(name, path, profile, M("chrome"), up=UP, fixed_up=True, scales=scales, cap=True, sharp_angle=42.0)
    bolts = []
    for side in (-1, 1):
        x = side * (GUARD_X - 0.115)
        bolts.append(place(core.sphere(f"{name}.bolt", 0.0095, (0, 0, 0), 16, 6, M("chrome"), scale=(1.0, 1.0, 0.45)),
                           b.frame(x, float(_face_depth(-0.018)), -0.018)))
    return core.join(name, [blade] + bolts)


def _guard(name, b, x):
    """Overrider: a chrome tooth that wraps the blade from above and below."""
    stations = [-0.083, -0.078, -0.068, -0.057, -0.0505, -0.0475, -0.040, -0.028, -0.012, 0.006, 0.022, 0.034,
                0.043, 0.0470, 0.0492, 0.0512, 0.062, 0.078, 0.094, 0.106, 0.113, 0.117]
    front = lambda z: float(np.interp(z, [-0.083, -0.078, -0.068, -0.057, -0.040, 0.0, 0.040, 0.062, 0.078, 0.094, 0.106, 0.113, 0.117],
                                      [0.004, -0.006, -0.017, -0.0235, -0.0262, -0.0270, -0.0262, -0.0245, -0.0215, -0.015, -0.005, 0.006, 0.020]))
    width = lambda z: float(np.interp(z, [-0.083, -0.078, -0.068, 0.094, 0.106, 0.113, 0.117], [0.044, 0.058, 0.066, 0.066, 0.060, 0.050, 0.036]))

    def back(z):
        if z > 0.050:
            return float(np.interp(z, [0.050, 0.0512, 0.094, 0.106, 0.113, 0.117], [0.0452, 0.0452, 0.0450, 0.043, 0.040, 0.034]))
        if z < -0.050:
            return float(np.interp(z, [-0.083, -0.078, -0.068, -0.050], [0.015, 0.0195, 0.0215, 0.0210]))
        return float(_face_depth(z)) - 0.0008

    m = b.frame(x)
    sections = []
    for z in stations:
        f, k = front(z), back(z)
        depth = max(k - f, 0.004)
        ring = core.rounded_rect(width(z), depth, min(0.011, depth * 0.46), 4, (0.0, -(f + k) / 2))   # (along the blade, outwards)
        sections.append(world(m, np.column_stack([ring[:, 0], np.full(len(ring), z), ring[:, 1]])))
    return core.loft(name, sections, M("chrome"), closed_v=True, cap=True, sharp_angle=40.0)


def _bracket(name, b, side):
    """Steel bracket: a plate bolted behind the blade and the arm that goes into the body."""
    xg = side * GUARD_X
    xs = np.linspace(xg - side * 0.140, xg + side * 0.028, 14)
    plate_path = np.array([b.point(x, 0.0115, -0.004) for x in xs])
    plate = core.sweep(name + ".plate", plate_path, core.rounded_rect(0.030, 0.0050, 0.0012, 2), M("black_satin"),
                       up=UP, fixed_up=True, cap=True)
    xa = xg - side * 0.035
    a0 = b.point(xa, 0.0135, -0.002)
    entry = np.array([side * BRACKET_ENTRY_X, b.face_y + b.toward_body * BRACKET_REACH, b.z + 0.012])
    keys = np.array([a0, b.point(xa, 0.055, 0.006), entry - (0.0, b.toward_body * 0.075, 0.0), entry])
    arm = core.sweep(name + ".arm", core.catmull_rom(keys, 6), core.rounded_rect(0.034, 0.0080, 0.0018, 2), M("black_satin"),
                     up=UP, fixed_up=True, cap=True)
    nuts = [place(core.cylinder(name + ".nut", 0.0085, 0.006, (0, 0, 0), core.Z, 6, M("steel"), chamfer=0.001),
                  b.frame(x, 0.0168, -0.004)) for x in (xg, xg - side * 0.115)]
    obj = core.join(name, [plate, arm] + nuts)
    return obj


def build_bumpers(reg):
    for key, pt, en, face_y, half_width, toward in (
            ("front", "dianteiro", "Front", D.FRONT_BUMPER_FACE_Y, D.FRONT_BUMPER_HALF_WIDTH, 1.0),
            ("rear", "traseiro", "Rear", D.REAR_BUMPER_FACE_Y, D.REAR_BUMPER_HALF_WIDTH, -1.0)):
        b = _Bumper(face_y, half_width, toward)
        add(reg, f"bumper_{key}", "trim", f"Para-choque {pt}", f"{en} bumper", _blade(f"bumper_{key}", b),
                info_pt="Lâmina de aço cromado do modelo europeu, curvada para acompanhar a carroceria.",
                info_en="Chrome-plated steel blade of the European model, curved to follow the body.")
        for side, spt, sen in ((1, "esquerda", "left"), (-1, "direita", "right")):
            add(reg, f"bumper_guard_{key}_{sen}", "trim", f"Garra {spt} do para-choque {pt}", f"{sen.capitalize()} {en.lower()} bumper overrider",
                    _guard(f"bumper_guard_{key}_{sen}", b, side * GUARD_X),
                    info_pt="Protetor vertical cromado que abraça a lâmina e recebe o primeiro toque.",
                    info_en="Vertical chrome guard that wraps the blade and takes the first knock.")
            spt_m = "esquerdo" if side > 0 else "direito"
            add(reg, f"bumper_bracket_{key}_{sen}", "trim", f"Suporte {spt_m} do para-choque {pt}", f"{sen.capitalize()} {en.lower()} bumper bracket",
                    _bracket(f"bumper_bracket_{key}_{sen}", b, side),
                    info_pt="Braço de aço que atravessa a lataria e prende a lâmina à estrutura do carro.",
                    info_en="Steel arm that passes through the body and ties the blade to the car's frame.")


# ----------------------------------------------------------------------------------------------------------------------
# headlights: chrome rim, domed fluted lens, bulb, reflector aimed straight ahead inside a steel bowl.
# The unit is drawn for a 205 mm rim and scaled as a whole to HEADLIGHT_RIM_DIAMETER; the bowl is sized to pass
# through the opening in the fender (HEADLIGHT_HOLE_DIAMETER).
# ----------------------------------------------------------------------------------------------------------------------
HEADLIGHT_NOMINAL_RIM = 0.205
LENS_R = 0.0875           # glass radius (its edge hides under the rim)
LENS_EDGE_Z = 0.0060
LENS_SAG = 0.0300
LENS_GAUGE = 0.0035
REFLECTOR_R = 0.0780
REFLECTOR_FOCUS = 0.0220
REFLECTOR_GAUGE = 0.0015


def _lens_height(r):
    rs = (LENS_R ** 2 + LENS_SAG ** 2) / (2 * LENS_SAG)
    return LENS_EDGE_Z + np.sqrt(np.maximum(rs ** 2 - r ** 2, 0.0)) - math.sqrt(rs ** 2 - LENS_R ** 2)


def _headlight_lens(name):
    """Domed glass with vertical prisms inside and a trace of them outside (columns run along local Y, up)."""
    cols, rows = 48, 16
    xs = np.linspace(-LENS_R, LENS_R, cols + 1)
    ts = np.linspace(-1.0, 1.0, rows + 1)
    outer = np.empty((cols + 1, rows + 1, 3))
    inner = np.empty_like(outer)
    for i, x in enumerate(xs):
        half = math.sqrt(max(LENS_R ** 2 - x ** 2, 0.0))
        y = ts * half
        r = np.sqrt(x ** 2 + y ** 2)
        z = _lens_height(r)
        fade = np.clip((0.0815 - r) / 0.012, 0.0, 1.0)
        outer[i] = np.column_stack([np.full_like(y, x), y, z - 0.00022 * (i % 2) * fade])
        inner[i] = np.column_stack([np.full_like(y, x) * 0.985, y * 0.985, z - LENS_GAUGE - 0.0016 * (i % 2) * fade])
    return shell(name, outer, inner, M("lens_clear"), 35.0)


def _reflector_frame(beta, bowl_inner):
    """In the lens frame: reflector axis (straight ahead), its two cross axes, rim centre and apex.

    The reflector sits as deep as it takes for its upper edge to stay behind the sloping glass and as high as the
    bowl lets it, with its axis through the middle of the lens when there is room."""
    axis = np.array([0.0, -math.sin(beta), math.cos(beta)])
    e1, e2 = np.array([1.0, 0.0, 0.0]), np.array([0.0, math.cos(beta), math.sin(beta)])
    rim_z = -REFLECTOR_R * abs(math.sin(beta)) - 0.0010
    centred = (0.012 - rim_z) * math.tan(beta)
    fits = bowl_inner - 0.0012 - REFLECTOR_GAUGE * math.sin(beta) - (REFLECTOR_R + REFLECTOR_GAUGE) * math.cos(beta)
    rim = np.array([0.0, min(centred, fits), rim_z])
    apex = rim - REFLECTOR_R ** 2 / (4 * REFLECTOR_FOCUS) * axis
    return axis, e1, e2, rim, apex


def _headlight_parts(m, beta, bowl_outer):
    """Lens with bulb, rim, and reflector bowl, built in the lens frame (205 mm rim) and placed with `m`."""
    gauge = REFLECTOR_GAUGE
    bowl_inner = bowl_outer - 0.0015
    axis, e1, e2, rim_c, apex = _reflector_frame(beta, bowl_inner)
    t = np.linspace(0.0, core.TAU, 64, endpoint=False)
    ring = lambda c, r: c + r * (np.outer(np.cos(t), e1) + np.outer(np.sin(t), e2))
    flat = lambda r, z: np.column_stack([r * np.cos(t), r * np.sin(t), np.full_like(t, z)])
    # --- lens and bulb (this piece lights up)
    lens = _headlight_lens("lens")
    focus = apex + REFLECTOR_FOCUS * axis
    bulb = core.sphere("bulb", 0.0105, focus, 16, 10, M("bulb"))
    neck = core.cylinder("bulb.neck", 0.0062, 0.016, focus - axis * 0.014, tuple(axis), 12, M("bulb"))
    lens_piece = place(core.join("lens_piece", [lens, bulb, neck]), m)
    # --- chrome rim, rubber seal and the fixing screw at the bottom
    R = HEADLIGHT_NOMINAL_RIM / 2
    rim_profile = [(0.1025, 0.0000), (0.1031, 0.0040), (0.1016, 0.0090), (0.0976, 0.0134), (0.0926, 0.0150), (0.0882, 0.0139),
                   (0.0858, 0.0106), (0.0862, 0.0086), (0.0900, 0.0071), (0.0960, 0.0040), (0.0995, 0.0000), (0.1025, 0.0000)]
    rim = core.revolve("rim", rim_profile, 64, core.Z, (0, 0, 0), M("chrome"), sharp_angle=50.0)
    seal = core.revolve("rim.seal", [(0.0965, -0.0008), (0.1052, -0.0008), (0.1052, 0.0022), (0.0965, 0.0022), (0.0965, -0.0008)],
                        48, core.Z, (0, 0, 0), M("rubber_seal"), sharp_angle=40.0)
    tab = prism("rim.tab", core.rounded_rect(0.0130, 0.0200, 0.0052, 4, (0.0, -(R + 0.0058))), 0.0006, 0.0042, M("chrome"), bevel=0.0008)
    screw = dome_screw("rim.screw", 0.0036, (0.0, -(R + 0.0082), 0.0042), core.Z)
    rim_piece = place(core.join("rim_piece", [rim, seal, tab, screw]), m)
    # --- reflector (parabola aimed straight ahead) with the collar up to the lens, bulb holder and shield, steel bowl
    radii = REFLECTOR_R * np.array([1.0, 0.95, 0.89, 0.82, 0.75, 0.67, 0.59, 0.51, 0.43, 0.35, 0.27, 0.20])
    inside = [flat(0.0845, 0.0035), ring(rim_c, REFLECTOR_R)]
    inside += [ring(apex + r ** 2 / (4 * REFLECTOR_FOCUS) * axis, r) for r in radii[1:]]
    outside = [ring(apex + (r ** 2 / (4 * REFLECTOR_FOCUS) - gauge) * axis, r + gauge) for r in radii[::-1]]
    outside += [flat(0.0862, 0.0020)]
    reflector = core.loft("reflector", inside + outside, M("reflector"), closed_u=True, closed_v=True, cap=False, sharp_angle=40.0)
    holder = core.tube("holder", 0.0125, 0.0068, 0.020, apex - axis * 0.001, tuple(axis), 20, M("steel"), chamfer=0.0012)
    shield_c = focus + axis * 0.0175
    shield = place(core.sphere("shield", 0.0125, (0, 0, 0), 16, 6, M("reflector"), scale=(1.0, 1.0, 0.5)), frame(shield_c, axis))
    legs = []
    for sgn in (-1, 1):
        foot = apex + 0.030 ** 2 / (4 * REFLECTOR_FOCUS) * axis + sgn * 0.030 * e1
        legs.append(core.pipe("shield.leg", np.array([shield_c + sgn * 0.011 * e1, foot]), 0.0009, M("steel"), 6))
    low = float((apex - axis * 0.011)[2]) - 0.0125 * abs(math.sin(beta))          # lowest point of the bulb holder
    d = max(0.105, 0.0145 - low)                                                  # depth of the bowl
    ri, ro = bowl_inner, bowl_outer
    bowl_profile = [(0.0, -d - 0.0015), (0.636 * ri + 0.0008, -d + 0.0047), (0.896 * ri + 0.0014, -d + 0.0235), (ro, -d + 0.0515), (ro, 0.0),
                    (ri, 0.0), (ri, -d + 0.0520), (0.896 * ri, -d + 0.0245), (0.636 * ri, -d + 0.0060), (0.0, -d)]
    bowl = core.revolve("bowl", bowl_profile, 48, core.Z, (0, 0, 0), M("black_satin"), sharp_angle=40.0)
    bowl_piece = place(core.join("bowl_piece", [reflector, holder, shield, bowl] + legs), m)
    return lens_piece, rim_piece, bowl_piece


def build_headlights(reg):
    axis = unit(D.HEADLIGHT_AXIS)
    scale = D.HEADLIGHT_RIM_DIAMETER / HEADLIGHT_NOMINAL_RIM
    hole = _d("HEADLIGHT_HOLE_DIAMETER", D.HEADLIGHT_RIM_DIAMETER - 0.018)
    m = frame(D.HEADLIGHT_CENTER, axis)
    m[:3, :3] *= scale                                              # the whole unit grows with the rim
    beta = math.asin(float(np.clip(axis[2], -0.9, 0.9)))            # slope of the lens: the reflector still points ahead
    lens, rim, bowl = _headlight_parts(m, beta, (hole / 2 - 0.0030) / scale)
    center = tuple(float(v) for v in world(m, (0.0, 0.0, 0.012)))
    both_sides(reg, "headlight", "trim", "Lente do farol {}", "{0} headlight lens", [lens], pivot=center,
               info_pt="Lente de vidro abaulada e inclinada, com prismas verticais por dentro, e a lâmpada atrás dela.",
               info_en="Sloping domed glass lens with vertical prisms inside, and the bulb behind it.")
    both_sides(reg, "headlight_rim", "trim", "Aro do farol {}", "{0} headlight rim", [rim],
               info_pt="Aro cromado que cobre a abertura do para-lama e prende a lente por um parafuso embaixo.",
               info_en="Chrome rim that covers the opening in the fender and holds the lens with one screw at the bottom.")
    both_sides(reg, "headlight_bowl", "trim", "Refletor do farol {}", "{0} headlight reflector", [bowl],
               info_pt="Refletor parabólico apontado para a frente, dentro da carcaça de aço que entra no para-lama.",
               info_en="Parabolic reflector aimed straight ahead, inside the steel bowl that goes into the fender.")


# ----------------------------------------------------------------------------------------------------------------------
# front indicators (1964-66): chrome teardrop pod on the fender with the amber lens as its nose
# ----------------------------------------------------------------------------------------------------------------------
_IND_S = np.array([-0.092, -0.085, -0.070, -0.050, -0.030, -0.012, 0.000, 0.015, 0.030, 0.040, 0.046, 0.049])
_IND_W = np.array([0.0030, 0.0090, 0.0165, 0.0235, 0.0285, 0.0314, 0.0326, 0.0330, 0.0318, 0.0294, 0.0262, 0.0228])
_IND_H = np.array([0.0040, 0.0080, 0.0140, 0.0210, 0.0280, 0.0338, 0.0366, 0.0382, 0.0378, 0.0340, 0.0250, 0.0130])
_IND_SPLIT = -0.004       # where the chrome body ends and the lens starts
_IND_FOOT = 0.0050        # top of the chrome base plate


def _indicator_section(s, count=22):
    w, h = float(np.interp(s, _IND_S, _IND_W)), float(np.interp(s, _IND_S, _IND_H))
    n = float(np.interp(s, [-0.092, -0.030, 0.000, 0.049], [2.0, 2.4, 3.2, 3.4]))
    t = np.linspace(0.0, math.pi, count)
    x = w * np.sign(np.cos(t)) * np.abs(np.cos(t)) ** (2 / n)
    z = _IND_FOOT + h * np.abs(np.sin(t)) ** (2 / n)
    return np.column_stack([x, np.full(count, s), z])


def _indicator_outline(grow):
    s = np.concatenate([np.linspace(-0.092, -0.050, 6), np.linspace(-0.050, 0.049, 12)[1:]])
    w = np.interp(s, _IND_S, _IND_W) + grow
    right = np.column_stack([w, s])
    a = np.linspace(0.0, math.pi, 11)[1:-1]
    nose = np.column_stack([w[-1] * np.cos(a), s[-1] + (0.0052 + grow * 0.6) * np.sin(a)])
    left = np.column_stack([-w[::-1], s[::-1]])
    tail = np.array([(0.0, s[0] - grow - 0.0025)])
    return np.concatenate([right, nose, left, tail])


def build_indicators(reg):
    normal = unit(_d("FRONT_INDICATOR_NORMAL", (0.05, -0.12, 0.99)))
    forward = _d("FRONT_INDICATOR_FORWARD", (-0.10, -0.99, -0.07))
    m = frame(D.FRONT_INDICATOR_CENTER, normal, forward)        # local +Y = towards the front of the car
    body_s = np.concatenate([[-0.092], np.linspace(-0.085, _IND_SPLIT, 11)])
    lens_s = np.concatenate([np.linspace(_IND_SPLIT, 0.040, 8), [0.046, 0.049]])
    body = core.loft("ind.body", [_indicator_section(s) for s in body_s], M("chrome"), closed_v=True, cap=True, sharp_angle=40.0)
    lens = core.loft("ind.lens", [_indicator_section(s) for s in lens_s], M("lens_amber"), closed_v=True, cap=True, sharp_angle=40.0)
    foot = prism("ind.foot", _indicator_outline(0.0030), 0.0014, _IND_FOOT, M("chrome"), bevel=0.0012)
    gasket = prism("ind.gasket", _indicator_outline(0.0052), -0.0004, 0.0016, M("rubber_seal"))
    lens = place(lens, m)
    base = place(core.join("ind.base", [body, foot, gasket]), m)
    center = tuple(float(v) for v in world(m, (0.0, 0.022, 0.024)))
    both_sides(reg, "indicator_front", "trim", "Lente do pisca dianteiro {}", "{0} front indicator lens", [lens], pivot=center,
               info_pt="Lente âmbar que forma o nariz do pisca em cima do para-lama.",
               info_en="Amber lens that forms the nose of the indicator on top of the fender.")
    both_sides(reg, "indicator_base", "trim", "Base do pisca dianteiro {}", "{0} front indicator housing", [base],
               info_pt="Carcaça cromada em gota, assentada no para-lama sobre uma junta de borracha.",
               info_en="Chrome teardrop housing, seated on the fender over a rubber gasket.")


# ----------------------------------------------------------------------------------------------------------------------
# tail lights 1962-67: body-colour pod on the rear fender, egg-shaped lens in a chrome bezel, amber top (Europe)
# ----------------------------------------------------------------------------------------------------------------------
_TL_BASE = (0.050, 0.098)             # half axes of the foot on the fender (across, along the slope)
_TL_BEZEL = (0.044, 0.060)            # half axes of the lens opening
_TL_BEZEL_C = np.array([0.0, -0.030, 0.052])
_TL_TILT = math.radians(25.0)         # the lens leans back less than the fender


def build_taillights(reg):
    normal = unit(_d("TAILLIGHT_NORMAL", (0.20, 0.755, 0.625)))
    m = frame(D.TAILLIGHT_CENTER, normal)                      # local +Y = up the fender slope
    ex, ey, ez = np.array([1.0, 0.0, 0.0]), np.array([0.0, math.cos(_TL_TILT), math.sin(_TL_TILT)]), np.array([0.0, -math.sin(_TL_TILT), math.cos(_TL_TILT)])
    count = 48
    t = np.linspace(0.0, core.TAU, count, endpoint=False)
    base = np.column_stack([_TL_BASE[0] * np.cos(t), _TL_BASE[1] * np.sin(t), np.zeros(count)])
    bezel = _TL_BEZEL_C + np.outer(_TL_BEZEL[0] * np.cos(t), ex) + np.outer(_TL_BEZEL[1] * np.sin(t), ey)
    delta = bezel - base
    rings = [base * (1.0, 1.0, 0.0)]
    for phi in (0.10, 0.22, 0.36, 0.50, 0.64, 0.78, 0.90, 1.0):
        a = phi * math.pi / 2
        rings.append(base + delta * (1.0, 1.0, 0.0) * (1 - math.cos(a)) + delta * (0.0, 0.0, 1.0) * math.sin(a))
    inset = _TL_BEZEL_C + (bezel - _TL_BEZEL_C) * 0.90 - ez * 0.0045
    housing = core.loft("tl.housing", rings + [inset], M(TAILLIGHT_HOUSING_MATERIAL), closed_v=True, cap=True, sharp_angle=50.0)
    bezel_path = _TL_BEZEL_C + (bezel - _TL_BEZEL_C) * 0.990 + ez * 0.0012
    bezel_ring = core.pipe("tl.bezel", bezel_path, 0.0030, M("chrome"), 8, closed=True)
    gasket = prism("tl.gasket", ellipse(_TL_BASE[0] + 0.0038, _TL_BASE[1] + 0.0038, 48), -0.0006, 0.0024, M("rubber_seal"))
    # --- lens: a dome over the opening, split into the amber indicator on top and the red lamp below
    ax, ay, high, gauge = _TL_BEZEL[0] * 0.915, _TL_BEZEL[1] * 0.935, 0.0240, 0.0028
    split = 0.014
    theta = np.linspace(-math.pi / 2, math.pi / 2, 15)
    ys = np.sort(np.append(ay * np.sin(theta), split))
    psi = np.linspace(-math.pi / 2, math.pi / 2, 13)

    def surface(y_rows, shrink, drop):
        grid = np.empty((len(y_rows), len(psi), 3))
        for i, y in enumerate(y_rows):
            half = ax * math.sqrt(max(1.0 - (y / ay) ** 2, 0.0))
            x = np.sin(psi) * half
            rho2 = np.clip((x / ax) ** 2 + (y / ay) ** 2, 0.0, 1.0)
            z = high * np.sqrt(1.0 - rho2) ** 0.85 - drop
            local = np.column_stack([x * shrink, np.full_like(x, y * shrink), z])
            grid[i] = _TL_BEZEL_C + np.outer(local[:, 0], ex) + np.outer(local[:, 1], ey) + np.outer(local[:, 2], ez)
        return grid

    low_rows, top_rows = ys[ys <= split + 1e-9], ys[ys >= split - 1e-9]
    red = shell("tl.red", surface(low_rows, 1.0, 0.0), surface(low_rows, 0.93, gauge), M("lens_red"), 40.0)
    amber = shell("tl.amber", surface(top_rows, 1.0, 0.0), surface(top_rows, 0.93, gauge), M("lens_amber"), 40.0)
    screws = []
    for x, y in ((-0.021, -0.006), (0.023, 0.000)):
        z = high * math.sqrt(1.0 - (x / ax) ** 2 - (y / ay) ** 2) ** 0.85
        screws.append(dome_screw("tl.screw", 0.0030, _TL_BEZEL_C + x * ex + y * ey + (z + 0.0002) * ez, ez))
    lens = place(core.join("tl.lens", [red, amber]), m)
    body = place(core.join("tl.body", [housing, bezel_ring, gasket] + screws), m)
    center = tuple(float(v) for v in world(m, _TL_BEZEL_C + ez * 0.010))
    both_sides(reg, "taillight", "trim", "Lente da lanterna {}", "{0} tail light lens", [lens], pivot=center, masculine=False,
               info_pt="Lente de 1962 a 1967: seta âmbar em cima, lanterna e freio vermelhos embaixo.",
               info_en="Lens of 1962 to 1967: amber indicator on top, red tail and brake lamp below.")
    both_sides(reg, "taillight_housing", "trim", "Carcaça da lanterna {}", "{0} tail light housing", [body], masculine=False,
               info_pt="Carcaça pintada na cor do carro, assentada no para-lama traseiro, com aro cromado em volta da lente.",
               info_en="Housing painted with the body, seated on the rear fender, with a chrome bezel around the lens.")


# ----------------------------------------------------------------------------------------------------------------------
# licence plates (the web app draws the text on them) and the lamp pod over the rear one
# ----------------------------------------------------------------------------------------------------------------------
def _plate(name):
    """Pressed plate with a raised rim. Local +X = reader's right, +Y = up, +Z = towards the reader. UV 0..1 on the face."""
    w, h = PLATE_SIZE
    loops = [   # (inset from the edge, height)
        (0.0000, 0.0000), (0.0012, 0.0014), (0.0062, 0.0014), (0.0074, 0.0003)]
    n = 6
    rings = [np.column_stack([core.rounded_rect(w - 2 * i, h - 2 * i, max(0.0090 - i, 0.002), n), np.full(4 * n, z)]) for i, z in loops]
    back = np.column_stack([core.rounded_rect(w, h, 0.0090, n), np.full(4 * n, -0.0012)])
    verts = np.concatenate(rings + [back])
    count = 4 * n
    faces = []
    for r in range(len(rings) - 1):
        faces += [(r * count + i, r * count + (i + 1) % count, (r + 1) * count + (i + 1) % count, (r + 1) * count + i) for i in range(count)]
    faces.append(tuple((len(rings) - 1) * count + i for i in range(count)))                 # the field
    b0 = len(rings) * count
    faces += [(b0 + i, b0 + (i + 1) % count, (i + 1) % count, i) for i in range(count)]       # edge
    faces.append(tuple(b0 + i for i in range(count - 1, -1, -1)))                             # back
    uv = np.column_stack([verts[:, 0] / w + 0.5, verts[:, 1] / h + 0.5])
    uv[b0:] = PLATE_BLANK_UV
    obj = core.mesh_object(name, verts, faces, M("plate"), True, 30.0, uvs=uv)
    return obj


def build_plates(reg):
    front_n = unit(_d("FRONT_PLATE_NORMAL", (0.0, -1.0, 0.0)))
    rear_n = unit(_d("REAR_PLATE_NORMAL", (0.0, 0.905, 0.425)))
    mf = frame(D.FRONT_PLATE_CENTER, front_n)
    mr = frame(np.asarray(D.REAR_PLATE_CENTER, dtype=float) + rear_n * 0.0040, rear_n)      # REAR_PLATE_CENTER is on the lid
    add(reg, "plate_front", "trim", "Placa cenográfica dianteira", "Front display plate", place(_plate("plate_front"), mf),
            info_pt="Placa de enfeite, com o nome do projeto no lugar do número.",
            info_en="Display plate, with the project name instead of a registration number.")
    add(reg, "plate_rear", "trim", "Placa cenográfica traseira", "Rear display plate", place(_plate("plate_rear"), mr),
            info_pt="Placa de enfeite, presa à tampa do motor sob a luz de placa.",
            info_en="Display plate, fixed to the engine lid under the plate lamp.")
    # --- two steel straps that hang the front plate from the back of the bumper blade
    b = _Bumper(D.FRONT_BUMPER_FACE_Y, D.FRONT_BUMPER_HALF_WIDTH, 1.0)
    straps = []
    for side in (-1, 1):
        x = side * PLATE_SIZE[0] * 0.30
        behind = world(mf, (x * (1 if front_n[1] < 0 else -1), 0.0, -0.0030))       # just behind the sheet
        top = b.point(x, 0.0085, -0.004)
        low = np.array([behind[0], behind[1], D.FRONT_PLATE_CENTER[2] - PLATE_SIZE[1] * 0.30])
        knee = np.array([behind[0], behind[1], min(top[2] - 0.030, D.FRONT_PLATE_CENTER[2] + PLATE_SIZE[1] * 0.5 + 0.004)])
        path = core.fillet_polyline(np.array([low, knee, top]), [0.0, 0.014, 0.0], 6)
        straps.append(core.sweep("strap", path, core.rounded_rect(0.0180, 0.0030, 0.0010, 2), M("black_satin"),
                                 up=(1.0, 0.0, 0.0), fixed_up=True, cap=True))
    add(reg, "plate_bracket_front", "trim", "Suporte da placa dianteira", "Front plate bracket", core.join("plate_bracket_front", straps),
            info_pt="Duas tiras de aço que penduram a placa por trás da lâmina do para-choque.",
            info_en="Two steel straps that hang the plate from behind the bumper blade.")
    # --- lamp pod over the rear plate
    default = world(mr, (0.0, PLATE_SIZE[1] / 2 + 0.030, -0.010))
    ml = frame(_d("PLATE_LIGHT_CENTER", tuple(default)), _d("PLATE_LIGHT_NORMAL", tuple(rear_n)))
    section = np.array([(0.0260, 0.0000), (0.0245, 0.0160), (0.0165, 0.0340), (0.0010, 0.0455), (-0.0130, 0.0480), (-0.0188, 0.0425),
                        (-0.0165, 0.0300), (-0.0125, 0.0120), (-0.0120, 0.0000)])     # (up, outwards)
    xs = 0.098 * np.sin(np.linspace(-math.pi / 2, math.pi / 2, 19))
    sections = []
    for x in xs:
        e = max(math.sqrt(max(1.0 - (x / 0.098) ** 2, 0.0)) ** 0.6, 0.10)
        sections.append(np.column_stack([np.full(len(section), x), 0.007 + (section[:, 0] - 0.007) * e, section[:, 1] * e]))
    pod = core.loft("plate_light.pod", sections, M(PLATE_LIGHT_MATERIAL), closed_v=True, cap=True, sharp_angle=50.0)
    glass = core.box("plate_light.lens", (0.112, 0.0060, 0.0190), (0.0, -0.0150, 0.0240), M("lens_white"), bevel_width=0.0012)
    add(reg, "plate_light", "trim", "Luz da placa", "Licence plate lamp", place(core.join("plate_light", [pod, glass]), ml),
            info_pt="Cápsula na cor do carro, sobre a placa traseira, com a lente virada para baixo.",
            info_en="Body-colour pod over the rear plate, with its lens facing down.")


# ----------------------------------------------------------------------------------------------------------------------
# handles
# ----------------------------------------------------------------------------------------------------------------------
def build_handles(reg):
    # --- door handle with push button (1964-66). Local +X = towards the rear on the left door, +Y up, +Z out of the door
    m = frame(D.DOOR_HANDLE_CENTER, _d("DOOR_HANDLE_NORMAL", (0.991, -0.055, 0.120)))
    boss = core.revolve("dh.boss", [(0.0, 0.0275), (0.0125, 0.0275), (0.0152, 0.0250), (0.0172, 0.0040), (0.0200, 0.0015), (0.0200, 0.0), (0.0, 0.0)],
                        28, core.Z, (0.048, 0.0, 0.0), M("chrome"), sharp_angle=40.0)
    button = core.cylinder("dh.button", 0.0098, 0.0080, (0.048, 0.0, 0.0300), core.Z, 24, M("chrome"), chamfer=0.0012)
    key = core.box("dh.key", (0.0016, 0.0080, 0.0006), (0.048, 0.0, 0.0342), M("black_matte"))
    foot = prism("dh.foot", ellipse(0.0115, 0.0080, 32, (-0.066, 0.0)), 0.0, 0.0050, M("chrome"), bevel=0.0012)
    grip_keys = np.array([(-0.0665, 0.0, 0.0030), (-0.0640, 0.0, 0.0130), (-0.0540, 0.0, 0.0240), (-0.0350, 0.0, 0.0292),
                          (0.0000, 0.0, 0.0305), (0.0300, 0.0, 0.0292), (0.0465, 0.0, 0.0235)])
    grip_path = core.catmull_rom(grip_keys, 5)
    u = np.linspace(0.0, 1.0, len(grip_path))
    grip = core.sweep("dh.grip", grip_path, core.rounded_rect(0.0150, 0.0086, 0.0040, 3), M("chrome"), up=(0.0, 1.0, 0.0), fixed_up=True,
                      scales=np.column_stack([0.62 + 0.38 * np.clip(u * 5, 0, 1), 0.80 + 0.20 * np.clip(u * 5, 0, 1)]), cap=True)
    pads = [prism("dh.pad", ellipse(0.0130, 0.0095, 32, (-0.066, 0.0)), -0.0004, 0.0010, M("rubber_seal")),
            prism("dh.pad", ellipse(0.0214, 0.0214, 40, (0.048, 0.0)), -0.0004, 0.0010, M("rubber_seal"))]
    handle = place(core.join("door_handle", [boss, button, key, foot, grip] + pads), m)
    both_sides(reg, "door_handle", "trim", "Maçaneta da porta {}", "{0} door handle", [handle], masculine=False,
               info_pt="Maçaneta fixa cromada: aperta-se o botão da ponta para soltar o trinco.",
               info_en="Fixed chrome handle: the button at its end is pressed to release the latch.")

    # --- hood handle: a chrome bow on the centre line of the nose. Local +Y = up the hood, +Z out
    m = frame(D.HOOD_HANDLE_CENTER, _d("HOOD_HANDLE_NORMAL", (0.0, -0.915, 0.403)))
    keys = np.array([(0.0, 0.0480, 0.0030), (0.0, 0.0462, 0.0160), (0.0, 0.0340, 0.0282), (0.0, 0.0080, 0.0335),
                     (0.0, -0.0220, 0.0302), (0.0, -0.0410, 0.0180), (0.0, -0.0462, 0.0030)])
    path = core.catmull_rom(keys, 5)
    u = np.linspace(0.0, 1.0, len(path))
    bow = core.sweep("hh.bow", path, core.rounded_rect(0.0170, 0.0105, 0.0050, 3), M("chrome"), up=(1.0, 0.0, 0.0), fixed_up=True,
                     scales=0.84 + 0.22 * np.sin(math.pi * u), cap=True)
    feet = [prism("hh.foot", ellipse(0.0115, 0.0140, 32, (0.0, 0.0490)), 0.0, 0.0062, M("chrome"), bevel=0.0015),
            prism("hh.foot", ellipse(0.0130, 0.0165, 32, (0.0, -0.0470)), 0.0, 0.0062, M("chrome"), bevel=0.0015),
            prism("hh.pad", ellipse(0.0130, 0.0155, 32, (0.0, 0.0490)), -0.0004, 0.0010, M("rubber_seal")),
            prism("hh.pad", ellipse(0.0145, 0.0180, 32, (0.0, -0.0470)), -0.0004, 0.0010, M("rubber_seal"))]
    add(reg, "hood_handle", "trim", "Puxador do capô", "Hood handle", place(core.join("hood_handle", [bow] + feet), m),
            info_pt="Alça cromada em arco no bico do capô; o trinco é solto por um cabo dentro do carro.",
            info_en="Chrome bow handle on the nose of the hood; the latch is released by a cable inside the car.")

    # --- engine lid handle with lock. Local +Y = up the lid, +Z out
    m = frame(D.ENGINE_LID_HANDLE_CENTER, _d("ENGINE_LID_HANDLE_NORMAL", (0.0, 0.930, 0.360)))
    plate = prism("lh.plate", core.rounded_rect(0.0300, 0.0520, 0.0120, 5), 0.0, 0.0050, M("chrome"), bevel=0.0014)
    lock = core.cylinder("lh.lock", 0.0095, 0.0120, (0.0, 0.0100, 0.0100), core.Z, 24, M("chrome"), chamfer=0.0014)
    slot = core.box("lh.slot", (0.0016, 0.0085, 0.0006), (0.0, 0.0100, 0.0162), M("black_matte"))
    section = np.array([(-0.0120, 0.0040), (-0.0135, 0.0200), (-0.0240, 0.0262), (-0.0302, 0.0222), (-0.0262, 0.0160),
                        (-0.0200, 0.0120), (-0.0180, 0.0040)])       # (up, outwards): a lip to pull with the fingers
    xs = 0.036 * np.sin(np.linspace(-math.pi / 2, math.pi / 2, 13))
    sections = []
    for x in xs:
        e = max(math.sqrt(max(1.0 - (x / 0.036) ** 2, 0.0)) ** 0.5, 0.16)
        sections.append(np.column_stack([np.full(len(section), x), -0.018 + (section[:, 0] + 0.018) * e, 0.008 + (section[:, 1] - 0.008) * e]))
    pull = core.loft("lh.pull", sections, M("chrome"), closed_v=True, cap=True, sharp_angle=50.0)
    pad = prism("lh.pad", core.rounded_rect(0.0330, 0.0550, 0.0135, 5), -0.0004, 0.0010, M("rubber_seal"))
    add(reg, "engine_lid_handle", "trim", "Maçaneta da tampa do motor", "Engine lid handle",
            place(core.join("engine_lid_handle", [plate, lock, slot, pull, pad]), m),
            info_pt="Fechadura de botão com aba para os dedos, na base da tampa do motor.",
            info_en="Push-button lock with a finger lip, at the bottom of the engine lid.")


# ----------------------------------------------------------------------------------------------------------------------
# wipers: both park pointing to the driver's side, as on the 1965 left-hand-drive car
# ----------------------------------------------------------------------------------------------------------------------
BLADE_LENGTH = 0.236
ARM_REACH = 0.172                    # from the spindle to the middle of the blade, along the glass


def _wiper(name, pivot, park_sign):
    n = unit(D.WINDSHIELD_NORMAL)
    p = np.asarray(pivot, dtype=float)
    park = np.array([park_sign, 0.0, 0.0])
    x = unit(park - n * float(park @ n))
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, np.cross(n, x), n, p        # +X park direction, +Y up the glass, +Z spindle
    glass = np.asarray(D.WINDSHIELD_BASE, dtype=float) - p
    d_glass = float(glass @ n)                                              # glass plane, measured along the spindle
    v_blade = max(float(glass @ m[:3, 1]) + 0.030, 0.012)                    # the blade rests 3 cm above the lower edge
    limit = _d("WINDSHIELD_HALF_WIDTH", 0.495) - 0.010
    reach = float(np.clip(limit - park_sign * p[0] - BLADE_LENGTH / 2, 0.095, ARM_REACH))
    metal, rubber = M("aluminium"), M("rubber_seal")
    # spindle and nut along the glass normal; the rubber grommet lies flat on the cowl (added after the arm is placed)
    parts = [core.cylinder(name + ".spindle", 0.0040, 0.0150, (0, 0, 0.0060), core.Z, 12, M("steel")),
             core.tube(name + ".nut", 0.0088, 0.0048, 0.0045, (0, 0, 0.0095), core.Z, 6, M("chrome"), chamfer=0.0008)]
    # arm: a tapered head on the spindle, a dog-leg up to the blade line, then along it
    top = np.array([0.0, 0.0, 0.0200])
    joint = np.array([reach, v_blade, d_glass + 0.0185])
    knee = np.array([max(reach - 0.080, reach * 0.42), v_blade * 0.96, d_glass + 0.0200])
    head_dir = unit(knee - top)
    head_end = top + head_dir * 0.036
    head = core.revolve(name + ".head", [(0.0, -0.0090), (0.0070, -0.0072), (0.0086, 0.0), (0.0074, 0.0180), (0.0050, 0.0350), (0.0, 0.0368)],
                        18, tuple(head_dir), tuple(top), M("chrome"), sharp_angle=40.0)
    arm_path = core.catmull_rom(np.array([head_end - head_dir * 0.010, head_end, knee, joint]), 6)
    arm = core.sweep(name + ".arm", arm_path, core.rounded_rect(0.0034, 0.0086, 0.0015, 2), metal, up=(0.0, 0.0, 1.0), fixed_up=True,
                     scales=np.linspace(1.0, 0.72, len(arm_path)), cap=True)
    parts += [head, arm]
    # blade: rubber on the glass, its metal spine, the bridge and the saddle under the arm
    parts.append(core.box(name + ".rubber", (BLADE_LENGTH, 0.0042, 0.0086), (reach, v_blade, d_glass + 0.0046), rubber, bevel_width=0.0008))
    parts.append(core.box(name + ".spine", (BLADE_LENGTH, 0.0064, 0.0014), (reach, v_blade, d_glass + 0.0096), metal))
    bridge = np.array([(reach + a * BLADE_LENGTH, v_blade, d_glass + h) for a, h in
                       ((-0.37, 0.0106), (-0.20, 0.0148), (0.0, 0.0164), (0.20, 0.0148), (0.37, 0.0106))])
    parts.append(core.sweep(name + ".bridge", core.catmull_rom(bridge, 5), core.rounded_rect(0.0030, 0.0052, 0.0012, 2), metal,
                            up=(0.0, 0.0, 1.0), fixed_up=True, cap=True))
    parts.append(core.box(name + ".saddle", (0.0140, 0.0086, 0.0052), (reach, v_blade, d_glass + 0.0172), metal, bevel_width=0.0010))
    for a in (-0.37, 0.37):
        parts.append(core.box(name + ".claw", (0.0060, 0.0072, 0.0030), (reach + a * BLADE_LENGTH, v_blade, d_glass + 0.0100), metal))
    arm_and_blade = place(core.join(name + ".arm_blade", parts), m)
    cowl = unit(_d("WIPER_PIVOT_NORMAL", tuple(n)))
    grommet = core.revolve(name + ".grommet", [(0.0, 0.0085), (0.0062, 0.0085), (0.0104, 0.0050), (0.0128, 0.0012), (0.0128, -0.0006), (0.0, -0.0006)],
                           24, core.Z, (0, 0, 0), rubber, sharp_angle=50.0)
    return core.join(name, [arm_and_blade, place(grommet, frame(p, cowl))])


def build_wipers(reg):
    sign = _d("WIPER_PARK_SIGN", 1.0)           # +1: blades rest pointing to the car's left (driver side, LHD 1965)
    axis = tuple(float(v) for v in unit(D.WINDSHIELD_NORMAL))
    for key, pt, en, pivot in (("left", "esquerdo", "Left", D.WIPER_PIVOTS[0]), ("right", "direito", "Right", D.WIPER_PIVOTS[1])):
        add(reg, f"wiper_{key}", "trim", f"Limpador {pt}", f"{en} wiper", _wiper(f"wiper_{key}", pivot, sign), tuple(pivot), axis,
                "Braço com mola e palheta de borracha; gira no eixo que atravessa o capô de ventilação.",
                "Spring-loaded arm and rubber blade; it turns on the spindle that comes through the cowl.")


# ----------------------------------------------------------------------------------------------------------------------
# door mirror, aerial, horn grilles
# ----------------------------------------------------------------------------------------------------------------------
def build_mirror(reg):
    """Round chrome mirror on a short curved arm. MIRROR_BASE is where its foot sits on the door (on the shoulder
    by the vent window); the arm and the head are set by the car's own directions, whatever the skin does there."""
    base = np.asarray(D.MIRROR_BASE, dtype=float)
    n = unit(_d("MIRROR_NORMAL", (0.600, -0.210, 0.780)))
    up = np.array([0.0, 0.0, 1.0])
    out = unit((n[0], n[1], 0.0)) if math.hypot(n[0], n[1]) > 1e-3 else np.array([math.copysign(1.0, base[0]), 0.0, 0.0])
    rear = np.cross(up, out)                                   # along the car, towards the rear on the left side
    mf = frame(base, n, rear)                                  # foot: +Y along the car, +Z out of the skin
    foot = prism("mirror.foot", core.rounded_rect(0.0200, 0.0440, 0.0090, 5), 0.0, 0.0070, M("chrome"), bevel=0.0020)
    boss = core.sphere("mirror.boss", 0.0105, (0.0, 0.0, 0.0068), 16, 8, M("chrome"), scale=(1.0, 1.25, 0.85))
    pad = prism("mirror.pad", core.rounded_rect(0.0226, 0.0466, 0.0100, 5), -0.0004, 0.0012, M("rubber_seal"))
    foot = place(core.join("mirror.foot", [foot, boss, pad]), mf)
    keys = np.array([base + n * 0.0080, base + n * 0.0300 + out * 0.0060, base + out * 0.0500 + up * 0.0460 + rear * 0.0040,
                     base + out * 0.0740 + up * 0.0580 + rear * 0.0100])
    arm = core.pipe("mirror.arm", core.catmull_rom(keys, 6), 0.0046, M("chrome"), 10)
    ball = core.sphere("mirror.ball", 0.0072, keys[-1], 14, 8, M("chrome"))
    facing = unit(0.930 * rear - 0.360 * out + 0.050 * up)     # the glass looks back and in towards the driver
    center = keys[-1] + facing * 0.0190 + up * 0.0100
    head = core.revolve("mirror.head", [(0.0, -0.0210), (0.0200, -0.0195), (0.0380, -0.0140), (0.0490, -0.0060), (0.0530, 0.0),
                                        (0.0526, 0.0026), (0.0496, 0.0036), (0.0484, 0.0016), (0.0, 0.0016)],
                        48, tuple(facing), tuple(center), M("chrome"), sharp_angle=38.0)
    stem = core.pipe("mirror.stem", np.array([keys[-1], center - facing * 0.0170]), 0.0040, M("chrome"), 8)
    add(reg, "door_mirror_left", "trim", "Retrovisor externo", "Door mirror", core.join("door_mirror_left", [foot, arm, ball, head, stem]),
        info_pt="Espelho redondo cromado, num braço curto preso à porta do motorista, junto ao quebra-vento.",
        info_en="Round chrome mirror on a short arm fixed to the driver's door, by the vent window.")


def build_antenna(reg):
    m = frame(D.ANTENNA_BASE, _d("ANTENNA_NORMAL", (0.960, -0.210, 0.170)))
    drop = np.concatenate([core.arc(0.0200, -0.42, math.pi + 0.42, 18, (0.0, 0.0120)), [(-0.0045, -0.0405), (0.0, -0.0460), (0.0045, -0.0405)]])
    c = np.array([0.0, 0.0040])
    foot = core.loft("antenna.foot", [np.column_stack([c + (drop - c) * s, np.full(len(drop), z)]) for s, z in
                                      ((1.0, 0.0), (0.985, 0.0050), (0.90, 0.0095), (0.70, 0.0122))],
                     M("plastic_black"), closed_v=True, cap=True, sharp_angle=50.0)
    foot = place(foot, m)
    start = world(m, (0.0, 0.0150, 0.0090))
    mast = unit(_d("ANTENNA_MAST", (-0.070, 0.200, 0.975)))
    lengths = [0.022, 0.250, 0.190, 0.150]
    room = (D.HEIGHT - 0.045 - start[2]) / max(mast[2], 0.2)            # the tip stays under the roof line
    if sum(lengths) > room:
        k = max((room - lengths[0]) / sum(lengths[1:]), 0.3)
        lengths = [lengths[0]] + [v * k for v in lengths[1:]]
    parts, at = [foot], np.array(start)
    for radius, length, mat in zip((0.0058, 0.0030, 0.0022, 0.0015), lengths, ("chrome", "chrome", "chrome", "chrome")):
        parts.append(core.cylinder("antenna.tube", radius, length, at + mast * length / 2, tuple(mast), 10, M(mat), chamfer=min(0.0006, radius * 0.3)))
        at = at + mast * length
    parts.append(core.sphere("antenna.tip", 0.0030, at, 10, 6, M("chrome")))
    add(reg, "antenna", "trim", "Antena", "Aerial", core.join("antenna", parts),
            info_pt="Antena telescópica do rádio, com pé de borracha preta no painel lateral dianteiro.",
            info_en="Telescopic radio aerial, with a black rubber foot on the front quarter panel.")


def build_horn_grilles(reg):
    """Oval chrome grille that covers the opening in the fender: frame on the paint, slats and a dark cup inside."""
    m = frame(D.HORN_GRILLE_CENTER, _d("HORN_GRILLE_NORMAL", (0.100, -0.935, 0.340)))
    w, h = _d("HORN_GRILLE_SIZE", (0.072, 0.054))            # the opening: major (across) x minor (up)
    a, b = w / 2, h / 2
    rim_path = np.column_stack([ellipse(a + 0.0015, b + 0.0015, 48), np.full(48, 0.0024)])
    rim = core.sweep("horn.rim", rim_path, core.rounded_rect(0.0046, 0.0064, 0.0020, 3), M("chrome"), closed_path=True,
                     up=(0.0, 0.0, 1.0), fixed_up=True)
    ring = lambda k, z, f=1.0: np.column_stack([ellipse((a - k) * f, (b - k) * f, 40), np.full(40, z)])
    cup = core.loft("horn.cup", [ring(0.0020, -0.0070, 0.03), ring(0.0020, -0.0070), ring(0.0020, 0.0006), ring(0.0004, 0.0006),
                                 ring(0.0004, -0.0150), ring(0.0004, -0.0150, 0.03)], M("black_matte"), closed_v=True, cap=True, sharp_angle=50.0)
    parts = [rim, cup]
    count = max(int(round((w - 0.020) / 0.0102)) // 2, 1)
    for k in range(-count, count + 1):
        x = k * 0.0102
        half = (b - 0.0024) * math.sqrt(max(1.0 - (x / (a - 0.0024)) ** 2, 0.0))
        parts.append(core.box("horn.slat", (0.0038, 2 * half, 0.0034), (x, 0.0, -0.0015), M("chrome"), bevel_width=0.0009))
    grille = place(core.join("horn_grille", parts), m)
    both_sides(reg, "horn_grille", "trim", "Grade da buzina {}", "{0} horn grille", [grille], masculine=False,
               info_pt="Grade oval cromada que cobre a abertura sob o farol; a buzina fica atrás da do lado esquerdo.",
               info_en="Oval chrome grille over the opening under the headlight; the horn sits behind the left-hand one.")


# ----------------------------------------------------------------------------------------------------------------------
def build(reg: core.Registry):
    CHECKS.clear()
    build_bumpers(reg)
    build_headlights(reg)
    build_indicators(reg)
    build_taillights(reg)
    build_plates(reg)
    build_handles(reg)
    build_wipers(reg)
    build_mirror(reg)
    build_antenna(reg)
    build_horn_grilles(reg)
    turned, loose, tris = sum(c[2] for c in CHECKS), sum(c[3] for c in CHECKS), sum(c[4] for c in CHECKS)
    for part, shells, t, l, n in CHECKS:
        if t or l:
            print(f"TRIM_CHECK {part}: {shells} shells, {t} turned outwards, {l} open edges")
    print(f"TRIM_CHECK total: {len(CHECKS)} parts, {tris} triangles, {turned} shells turned outwards, {loose} open edges", flush=True)
