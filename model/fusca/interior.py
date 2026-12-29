"""Interior of the 1965 VW 1200: seats, dashboard and instruments, steering wheel and column, levers, pedals,
rear-view mirror, sun visors, rubber mats and the lining of the luggage well behind the rear seat.

Reference photos looked at before modelling (Wikimedia Commons, kept in the lab tools folder): the 1963 brochure
dashboard, a 1966 and a 1967 dashboard, a 1962 cabin seen from the rear seat. What identifies this interior:
a full-width painted steel dashboard with one big round speedometer behind the wheel, slotted grille panels on both
sides of it (the right one carries the square fuel gauge), a chrome strip running to the glovebox, ivory pull knobs,
a thin ivory two-spoke wheel with a chrome half horn ring, a long cranked gear lever with an ivory ball, low-back
seats on tubular frames and a roller accelerator pedal.

Everything is positioned from fusca/datums.py. Headliner, door cards and the body itself are not made here.
"""
from __future__ import annotations

import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

from . import core, datums as D, materials
from .materials import M

materials.PALETTE.setdefault("gauge_grey", ("#8E9189", 0.50, 0.0, {}))      # lighter centre disc of the speedometer
materials.PALETTE.setdefault("mirror_glass", ("#F8F8F8", 0.00, 1.0, {}))    # silvered glass of the rear-view mirror

X, Y, Z = np.array(core.X), np.array(core.Y), np.array(core.Z)
FLOOR_TOP = D.FLOOR_Z + 0.0065           # upper face of the rubber mat
TUNNEL_MAT = 0.0042                      # rubber thickness over the tunnel: the lever boots sit on it
MAT_REAR_Y = D.REAR_SEAT_Y[0] - 0.025    # the mats stop just short of the rear seat


# ----------------------------------------------------------------------------------------------------------------------
# small helpers
# ----------------------------------------------------------------------------------------------------------------------
def _unit(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


def _smooth(a, b, t):
    t = np.clip((np.asarray(t, dtype=float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _fillet(d, r):
    """How far a rounded edge of radius r has receded at distance d from the end of a solid."""
    if r <= 0.0 or d >= r:
        return 0.0
    return r - math.sqrt(max(r * r - (r - d) ** 2, 0.0))


def _place(obj, origin, ex, ey, ez):
    """Move a locally built object so that its local X, Y, Z axes become ex, ey, ez and its origin lands on `origin`."""
    m = Matrix(((ex[0], ey[0], ez[0], origin[0]), (ex[1], ey[1], ez[1], origin[1]), (ex[2], ey[2], ez[2], origin[2]),
                (0.0, 0.0, 0.0, 1.0)))
    return core.transform(obj, matrix=m)


def _to_world(points, origin, ex, ey, ez):
    p = np.asarray(points, dtype=float)
    return np.asarray(origin, dtype=float) + np.outer(p[:, 0], ex) + np.outer(p[:, 1], ey) + np.outer(p[:, 2], ez)


def _coords(obj):
    co = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def _set_coords(obj, co):
    obj.data.vertices.foreach_set("co", np.asarray(co, dtype=float).ravel())
    obj.data.update()
    return obj


def _solid(obj, sharp=35.0):
    core.recalc_outside(obj)
    return core.shade(obj, True, sharp)


def _lathe(name, profile, axis, origin, material, segments=32, sharp=35.0):
    """Closed solid of revolution with its normals fixed (profile = (radius, along axis), starts and ends on the axis
    or is a closed loop)."""
    return _solid(core.revolve(name, profile, segments, axis, origin, material, sharp_angle=sharp), sharp)


def _plate(name, outline, z0, z1, material, bevel=0.0):
    """Flat plate in the local XY plane (outline = (x, y) points) between z0 and z1."""
    return core.extrude(name, [(-y, x) for x, y in outline], z1 - z0, core.Z, (0.0, 0.0, (z0 + z1) / 2.0), material,
                        bevel_width=bevel)


def _text(name, body, size, material):
    """Flat lettering as a mesh, in the XY plane facing +Z (X to the right, Y up), centred on the origin."""
    curve = bpy.data.curves.new(name + ".font", "FONT")
    curve.body = body
    curve.size = size
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    curve.extrude = 0.00025
    curve.resolution_u = 2
    holder = bpy.data.objects.new(name + ".font", curve)
    bpy.context.scene.collection.objects.link(holder)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(holder.evaluated_get(depsgraph))
    bpy.data.objects.remove(holder, do_unlink=True)
    bpy.data.curves.remove(curve)
    mesh.name = name
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    mesh.materials.append(material)
    bm = bmesh.new()                     # the font comes as loose faces: weld it into closed letters
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bm.to_mesh(mesh)
    bm.free()
    _orient_shells(obj)
    core.shade(obj, False)
    return obj


def _orient_shells(obj):
    """Make every closed shell of a mesh face outwards (signed volume, shell by shell): letters with a hole such
    as 0 come out inside-out from the automatic recalculation."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.faces.index_update()
    seen = set()
    for face in bm.faces:
        if face.index in seen:
            continue
        seen.add(face.index)
        island, stack, volume = [], [face], 0.0
        while stack:
            g = stack.pop()
            island.append(g)
            co = [v.co for v in g.verts]
            for i in range(1, len(co) - 1):
                volume += co[0].dot(co[i].cross(co[i + 1])) / 6.0
            for edge in g.edges:
                for other in edge.link_faces:
                    if other.index not in seen:
                        seen.add(other.index)
                        stack.append(other)
        if volume < 0.0:
            bmesh.ops.reverse_faces(bm, faces=island)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


# ----------------------------------------------------------------------------------------------------------------------
# upholstery: a cushion is a loft of rounded cross-sections with pleats, a raised border and piping
# ----------------------------------------------------------------------------------------------------------------------
class Pad:
    """Upholstered pad in a local frame: X across, Y along (0..length), Z through; the dressed face is +Z.

    half_width and thickness may be numbers or functions of y. `insert` = (half width, y start, y end) of the pleated
    centre panel; the rest of the face is a raised smooth border. Edges are rounded like a real cushion.
    """
    ARC = 4

    def __init__(self, length, half_width, thickness, r_top=0.030, r_bot=0.012, plan=(0.030, 0.050), insert=None, pleats=7,
                 crown=0.006, bolster=0.008, recess=0.004, pleat_h=0.006, knots=()):
        self.L = float(length)
        self.half_width = half_width if callable(half_width) else (lambda y, v=float(half_width): v)
        self.thickness = thickness if callable(thickness) else (lambda y, v=float(thickness): v)
        self.r_top, self.r_bot, self.plan = r_top, r_bot, plan
        self.insert, self.pleats = insert, pleats
        self.crown, self.bolster, self.recess, self.pleat_h = crown, bolster, recess, pleat_h
        self.knots = tuple(knots)
        if insert:
            base = []
            for k in range(pleats):
                base += [(k + p) / pleats * 2.0 - 1.0 for p in (0.0, 0.18, 0.5, 0.82)]
            self._insert_u = np.array(base + [1.0])
        self.sections, self.ys = [], []

    # --- shape along the length
    def _end(self, y):
        return min(y, self.L - y)

    def a(self, y):
        """Outer half width of the cross-section at y (plan corners and edge rounding included)."""
        cut = _fillet(y, self.plan[0]) + _fillet(self.L - y, self.plan[1]) + _fillet(self._end(y), self.r_top)
        return max(self.half_width(y) - cut, 0.02)

    def zt(self, y):
        return self.thickness(y) - _fillet(self._end(y), self.r_top)

    def zb(self, y):
        return _fillet(self._end(y), self.r_bot)

    def radii(self, y):
        a, height = self.a(y), self.zt(y) - self.zb(y)
        rt = max(min(self.r_top, 0.62 * height, a - 0.004), 0.002)
        rb = max(min(self.r_bot, height - rt - 0.001, a - 0.004), 0.001)
        return rt, rb

    def w(self, y):
        """Half width of the flat (dressed) part of the face."""
        return self.a(y) - self.radii(y)[0]

    # --- relief of the dressed face
    def detail(self, x, y):
        x = np.asarray(x, dtype=float)
        w = self.w(y)
        fade = float(_smooth(0.3 * self.r_top, 1.7 * self.r_top, self._end(y)))
        out = self.crown * np.clip(1.0 - (x / max(w, 1e-6)) ** 2, 0.0, 1.0)
        if not self.insert:
            return out * fade
        xi, y0, y1 = self.insert
        xi = self._xi(y)
        dx = np.abs(x) - xi
        dy = max(y0 - y, y - y1)
        pitch = 2.0 * xi / self.pleats
        ridge = np.abs(np.sin(np.pi * ((x + xi) / pitch))) ** 0.55
        along = float(_smooth(0.0, 0.022, min(y - y0, y1 - y)))
        inside = -self.recess + self.pleat_h * ridge * along
        ty = dy / max(y0 if y < y0 else self.L - y1, 1e-6) if dy > 0 else 0.0
        t = np.clip(np.maximum(dx / max(w - xi, 1e-6), ty), 0.0, 1.0)
        border = self.bolster * np.sin(np.pi * t) ** 0.75 - self.recess * (1.0 - _smooth(0.0, 0.25, t))
        return (out + np.where((dx <= 0.0) & (dy <= 0.0), inside, border)) * fade

    def _xi(self, y):
        return max(min(self.insert[0], self.w(y) - 0.012), 0.01)

    def top(self, x, y):
        """Height of the dressed face at (x, y)."""
        return self.zt(y) + float(self.detail(np.array([x]), y)[0])

    # --- cross-section and mesh
    def columns(self, y):
        w = self.w(y)
        if not self.insert:
            return np.linspace(-w, w, 9)
        xi = self._xi(y)
        right = xi + np.array([0.25, 0.5, 0.75, 1.0]) * (w - xi)
        return np.concatenate([-right[::-1], self._insert_u * xi, right])

    def section(self, y):
        a, zt, zb = self.a(y), self.zt(y), self.zb(y)
        rt, rb = self.radii(y)
        w = a - rt
        xs = self.columns(y)
        pts = [(x, zt + dz) for x, dz in zip(xs, self.detail(xs, y))]
        arc = [math.radians(90.0 * (1 - k / self.ARC)) for k in range(1, self.ARC + 1)]
        pts += [(w + rt * math.cos(t), zt - rt + rt * math.sin(t)) for t in arc]
        pts += [(a, zb + rb), (a - rb + rb * math.cos(-math.pi / 4), zb + rb + rb * math.sin(-math.pi / 4)), (a - rb, zb)]
        pts += [((a - rb) * 0.5, zb), (0.0, zb), (-(a - rb) * 0.5, zb)]
        pts += [(-(a - rb), zb), (-(a - rb) - rb * math.cos(math.pi / 4), zb + rb - rb * math.sin(math.pi / 4)), (-a, zb + rb)]
        pts += [(-w - rt * math.cos(t), zt - rt + rt * math.sin(t)) for t in arc[::-1]]
        return np.array(pts)

    def stations(self):
        L, r = self.L, self.r_top
        ys = {0.0, L}
        for phi in (22.5, 45.0, 67.5, 90.0):
            d = r * (1.0 - math.cos(math.radians(phi)))
            ys |= {d, L - d}
        for end, R in ((0, self.plan[0]), (1, self.plan[1])):
            if R > r * 1.2:
                for phi in (35.0, 65.0, 90.0):
                    d = R * (1.0 - math.cos(math.radians(phi)))
                    ys.add(d if end == 0 else L - d)
        if self.insert:
            _, y0, y1 = self.insert
            ys |= {y0, y0 + 0.011, y0 + 0.024, y1 - 0.024, y1 - 0.011, y1}
        ys |= set(self.knots)
        ys = sorted(y for y in ys if 0.0 <= y <= L)
        out = [ys[0]]
        for y in ys[1:]:
            gap = y - out[-1]
            if gap < 0.0015:
                continue
            steps = int(math.ceil(gap / 0.055))
            out += [out[-1] + gap * k / steps for k in range(1, steps + 1)]
        return out

    def build(self, name, material, sharp=38.0):
        self.ys = self.stations()
        self.sections = []
        for y in self.ys:
            s = self.section(y)
            self.sections.append(np.stack([s[:, 0], np.full(len(s), y), s[:, 1]], axis=1))
        return core.loft(name, self.sections, material, closed_u=False, closed_v=True, cap=True, sharp_angle=sharp)

    # --- piping paths (local coordinates)
    def insert_path(self, lift=0.0018):
        xi, y0, y1 = self.insert
        outline = core.rounded_rect(2.0 * xi, y1 - y0, 0.012, 4, (0.0, (y0 + y1) / 2.0))
        outline = core.resample(outline, max(int((4 * xi + 2 * (y1 - y0)) / 0.025), 24), closed=True)
        return np.array([(x, y, self.top(x, min(max(y, y0), y1)) + lift) for x, y in outline])

    def perimeter_path(self, lift=0.0012):
        """Loop along the edge where the dressed face turns into the side band (the 45 degree line of the rounding)."""
        d45 = self.r_top * (1.0 - math.cos(math.radians(45.0)))
        i0 = min(range(len(self.ys)), key=lambda i: abs(self.ys[i] - d45))
        i1 = min(range(len(self.ys)), key=lambda i: abs(self.ys[i] - (self.L - d45)))
        k = len(self.columns(self.L / 2))
        right, left = k + 1, len(self.sections[0]) - 2
        s = 0.7071 * lift
        path = [self.sections[i][right] + (s, 0.0, s) for i in range(i0 + 1, i1)]
        path += [p + (0.0, s, s) for p in self.sections[i1][k - 2:0:-1]]
        path += [self.sections[i][left] + (-s, 0.0, s) for i in range(i1 - 1, i0, -1)]
        path += [p + (0.0, -s, s) for p in self.sections[i0][1:k - 1]]
        path = np.array(path)
        return core.resample(path, max(int(np.linalg.norm(np.diff(path, axis=0), axis=1).sum() / 0.022), 24), closed=True)


def _dressed(pad, name, frame, piping="vinyl_ivory", inner=True):
    """Build a pad with its piping and move it into the car. frame = (origin, ex, ey, ez)."""
    objs = [pad.build(name, M("vinyl_black"))]
    if piping:
        objs.append(core.pipe(name + ".edge", pad.perimeter_path(), 0.0030, M(piping), 5, closed=True))
        if inner and pad.insert:
            objs.append(core.pipe(name + ".seam", pad.insert_path(), 0.0026, M(piping), 5, closed=True))
    for o in objs:
        _place(o, *frame)
    return objs


def _frame_from(ey, ez):
    """Right-handed frame from the length direction and the face normal."""
    ey, ez = _unit(ey), _unit(ez)
    return np.cross(ey, ez), ey, ez


# ----------------------------------------------------------------------------------------------------------------------
# seats
# ----------------------------------------------------------------------------------------------------------------------
def front_seat(name, x_seat):
    """Low-back front seat: cushion and backrest on a tubular frame with two floor rails."""
    half = D.FRONT_SEAT_WIDTH / 2.0
    parts = []
    # cushion, tilted up at the front
    tilt = math.radians(7.0)
    Lc = 0.500
    ey, ez = np.array([0.0, -math.cos(tilt), math.sin(tilt)]), np.array([0.0, math.sin(tilt), math.cos(tilt)])
    ex, ey, ez = _frame_from(ey, ez)
    thick = lambda y: 0.165 + 0.035 * y / Lc
    front_top = np.array([x_seat, D.FRONT_SEAT_Y[0], D.SEAT_CUSHION_TOP_Z + 0.015])
    origin_c = front_top - Lc * ey - thick(Lc) * ez
    cushion = Pad(Lc, lambda y: half - 0.010 * (1.0 - y / Lc), thick, r_top=0.040, r_bot=0.016, plan=(0.030, 0.060),
                  insert=(half - 0.072, 0.085, Lc - 0.085), pleats=7, crown=0.010, bolster=0.011)
    parts += _dressed(cushion, name + ".cushion", (origin_c, ex, ey, ez))
    # backrest, reclined, its top edge at the datum height
    recline = math.radians(20.0)
    Lb = 0.545
    by, bz = np.array([0.0, math.sin(recline), math.cos(recline)]), np.array([0.0, -math.cos(recline), math.sin(recline)])
    bx, by, bz = _frame_from(by, bz)
    bthick = lambda y: 0.095 - 0.025 * y / Lb
    top_rear = np.array([x_seat, D.FRONT_SEAT_Y[1], D.FRONT_BACKREST_TOP_Z - bthick(Lb) * bz[2]])
    origin_b = top_rear - Lb * by
    back = Pad(Lb, lambda y: half - 0.014 * y / Lb, bthick, r_top=0.032, plan=(0.030, 0.080),
               insert=(half - 0.070, 0.075, Lb - 0.090), pleats=7, crown=0.010, bolster=0.010)
    parts += _dressed(back, name + ".back", (origin_b, bx, by, bz))
    # tubular base frame under the cushion
    loop = core.rounded_rect(2 * half - 0.060, Lc - 0.100, 0.045, 5, (0.0, Lc / 2.0 - 0.005))
    loop = np.stack([loop[:, 0], loop[:, 1], np.full(len(loop), -0.013)], axis=1)
    parts.append(core.pipe(name + ".base", _to_world(loop, origin_c, ex, ey, ez), 0.011, M("black_satin"), 8, closed=True))
    # floor rails, and a tube runner each side that comes down from the frame and slides in the rail
    rail_top = FLOOR_TOP + 0.016
    for side in (-1.0, 1.0):
        rx = x_seat + side * 0.170
        parts.append(core.box(f"{name}.rail{side:+.0f}", (0.032, 0.460, 0.016), (rx, -0.065, FLOOR_TOP + 0.008), M("steel"), 0.003))
        front = origin_c + (Lc - 0.090) * ey - 0.013 * ez
        rear = origin_c + 0.075 * ey - 0.013 * ez
        zr = rail_top + 0.0105
        runner = core.fillet_polyline([(rx, front[1], front[2]), (rx, front[1] - 0.012, zr), (rx, rear[1] + 0.012, zr),
                                       (rx, rear[1], rear[2])], [0.0, 0.034, 0.020, 0.0], 6)
        parts.append(core.pipe(f"{name}.runner", runner, 0.0105, M("black_satin"), 10))
    # backrest hinge plates (chrome) with the release knob on the outer side
    pivot = origin_c + 0.040 * ey + 0.125 * ez
    plate = core.rounded_rect(0.044, 0.125, 0.020, 6)
    c, s = math.cos(-recline), math.sin(-recline)
    plate = np.stack([plate[:, 0] * c - (plate[:, 1] + 0.036) * s, plate[:, 0] * s + (plate[:, 1] + 0.036) * c], axis=1)
    outer = 1.0 if x_seat > 0 else -1.0
    for side in (-1.0, 1.0):
        px = x_seat + side * (half + 0.0035)
        parts.append(core.extrude(f"{name}.hinge", plate, 0.004, core.X, (px, pivot[1], pivot[2]), M("chrome"), bevel_width=0.0012))
        if side == outer:
            parts.append(_lathe(f"{name}.knob", [(0.0, 0.011), (0.011, 0.010), (0.016, 0.005), (0.016, 0.0), (0.0, 0.0)],
                                (side, 0.0, 0.0), (px + side * 0.002, pivot[1], pivot[2]), M("chrome"), 20))
    return core.join(name, parts)


def rear_seat():
    """One-piece rear bench: cushion and backrest, both notched at the back corners to clear the wheel housings."""
    # cushion
    tilt = math.radians(5.0)
    Lc = 0.520
    ey, ez = np.array([0.0, -math.cos(tilt), math.sin(tilt)]), np.array([0.0, math.sin(tilt), math.cos(tilt)])
    ex, ey, ez = _frame_from(ey, ez)
    thick = lambda y: 0.135 + 0.035 * y / Lc
    front_top = np.array([0.0, D.REAR_SEAT_Y[0], D.SEAT_CUSHION_TOP_Z - 0.005])
    origin_c = front_top - Lc * ey - thick(Lc) * ez
    wide, narrow = D.REAR_SEAT_HALF_WIDTH, 0.455
    width_c = lambda y: narrow + (wide - narrow) * float(_smooth(0.150, 0.230, y))
    cushion = Pad(Lc, width_c, thick, r_top=0.038, r_bot=0.016, plan=(0.030, 0.060), insert=(narrow - 0.066, 0.075, Lc - 0.085),
                  pleats=15, crown=0.010, bolster=0.010, knots=(0.150, 0.177, 0.203, 0.230))
    cushion_objs = _dressed(cushion, "rear_cushion", (origin_c, ex, ey, ez))
    # backrest: its upper front edge sits on the datum point
    ty, tz = D.REAR_BACKREST_TOP
    base = np.array([0.0, D.REAR_SEAT_Y[1], float(origin_c[2] + thick(0.0) * ez[2] + 0.020)])
    recline = math.atan2(ty - base[1], tz - base[2])
    Lb = 0.555
    by, bz = np.array([0.0, math.sin(recline), math.cos(recline)]), np.array([0.0, -math.cos(recline), math.sin(recline)])
    bx, by, bz = _frame_from(by, bz)
    bthick = lambda y: 0.110 - 0.035 * y / Lb
    origin_b = np.array([0.0, ty, tz]) - Lb * by - bthick(Lb) * bz
    bwide, bnarrow = 0.555, 0.440
    width_b = lambda y: bnarrow + (bwide - bnarrow) * float(_smooth(0.280, 0.370, y))
    back = Pad(Lb, width_b, bthick, r_top=0.032, plan=(0.030, 0.085), insert=(bnarrow - 0.056, 0.070, Lb - 0.095),
               pleats=15, crown=0.010, bolster=0.010, knots=(0.280, 0.310, 0.340, 0.370))
    back_objs = _dressed(back, "rear_backrest", (origin_b, bx, by, bz))
    return core.join("seat_rear_cushion", cushion_objs), core.join("seat_rear_backrest", back_objs), (base, recline)


# ----------------------------------------------------------------------------------------------------------------------
# dashboard
# ----------------------------------------------------------------------------------------------------------------------
DASH_HALF = 0.535        # the panel ends against the door pillars
DASH_BOW = 0.125         # the face curves forward towards the pillars: y = y0 - bow * x^2
DASH_LEAN = 0.05         # the face comes towards the cabin going down (m per m)
DASH_DROP = 0.16         # the top edge follows the windshield and falls towards the pillars: z = top - drop * x^2
DASH_LIP = 0.862         # underside of the rolled lower lip
DASH_TOP = 1.045         # top of the roll under the windshield, on the centre line
COLUMN_BELOW_LIP = 0.034 # steering column axis under the lip where it crosses the face plane
SPEEDO_Z = DASH_LIP + 0.0875


def dash_y(x, z):
    """y of the visible dashboard face at car (x, z)."""
    return D.DASH_FACE_Y - DASH_BOW * np.asarray(x, dtype=float) ** 2 + DASH_LEAN * (1.0 - np.asarray(z, dtype=float))


def dash_top(x):
    return DASH_TOP - DASH_DROP * np.asarray(x, dtype=float) ** 2


def _on_dash(obj):
    """Objects are modelled against a flat face at y = 0 (+y towards the cabin) and then bent onto the real face."""
    co = _coords(obj)
    co[:, 1] += dash_y(co[:, 0], co[:, 2])
    return _set_coords(obj, co)


def dash_prism(name, outline, back, front, material=None, holes=(), bevel=0.0):
    """Prism standing on the dashboard face; outline in car (x, z), from `back` to `front` out of the face."""
    uv = lambda pts: [(-p[0], p[1]) for p in pts]
    obj = core.extrude(name, uv(outline), front - back, core.Y, (0.0, (back + front) / 2.0, 0.0), material,
                       [uv(h) for h in holes], bevel_width=bevel)
    return _on_dash(obj)


def dash_lathe(name, profile, x, z, material, segments=32, sharp=35.0):
    """Solid of revolution whose axis sticks out of the dashboard at (x, z); profile = (radius, height off the face)."""
    return _on_dash(_lathe(name, profile, core.Y, (x, 0.0, z), material, segments, sharp))


def dash_text(name, body, size, x, z, off, material):
    obj = _text(name, body, size, material)
    _place(obj, (x, off, z), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0))
    return _on_dash(obj)


def _rect(x0, x1, z0, z1):
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def _grown(outline, amount):
    p = np.asarray(outline, dtype=float)
    c = p.mean(0)
    d = p - c
    return c + d * (1.0 + amount / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6))


def steering_line():
    """Centre of the steering wheel and the column direction (unit vector towards the driver).

    The shared datum is used as it is when the column passes under the dashboard lip. If it does not, the column is
    re-aimed through the steering box datum so that it does, which lowers the wheel a little.
    """
    c, a = np.array(D.STEERING_WHEEL_CENTER, dtype=float), _unit(D.STEERING_AXIS)
    y_face = float(dash_y(c[0], DASH_LIP))
    limit = DASH_LIP - COLUMN_BELOW_LIP
    z_at_face = c[2] - (c[1] - y_face) * a[2] / a[1]
    if z_at_face <= limit + 1e-4:
        return c, a
    box = np.array(D.STEERING_BOX, dtype=float)
    slope = (limit - box[2]) / (y_face - box[1])
    c = np.array([c[0], c[1], limit + (c[1] - y_face) * slope])
    return c, _unit((0.0, 1.0, slope))


def _dash_section(x):
    zt = float(dash_top(x))
    yf = lambda z: float(dash_y(x, z))
    pts = [(yf(zt) - 0.098, zt + 0.018), (yf(zt) - 0.060, zt + 0.014)]
    cy, cz, r = yf(zt - 0.018) - 0.030, zt - 0.018, 0.030
    pts += [(cy + r * math.cos(math.radians(t)), cz + r * math.sin(math.radians(t))) for t in (90, 68, 46, 24, 0)]
    zl = DASH_LIP + 0.012
    pts.append((yf((cz + zl) / 2.0), (cz + zl) / 2.0))
    ly, lr = yf(zl) - 0.012, 0.012
    pts += [(ly + lr * math.cos(math.radians(t)), zl + lr * math.sin(math.radians(t))) for t in (0, -30, -60, -90)]
    pts.append((ly - 0.030, DASH_LIP - 0.001))
    outer = np.array(pts)
    d = np.gradient(outer, axis=0)
    n = np.stack([-d[:, 1], d[:, 0]], axis=1)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    if n[7, 0] > 0:                      # on the face the hidden side is forward (-y)
        n = -n
    inner = outer + n * 0.004
    loop = np.concatenate([outer, inner[::-1]])
    return np.stack([np.full(len(loop), x), loop[:, 0], loop[:, 1]], axis=1)


def dashboard(reg, wheel_x):
    xs, zs = wheel_x, SPEEDO_Z
    paint, chrome, black = M("paint"), M("chrome"), M("black_matte")
    shell = core.loft("dash_shell", [_dash_section(x) for x in np.linspace(-DASH_HALF, DASH_HALF, 37)], paint,
                      closed_u=False, closed_v=True, cap=True, sharp_angle=35.0)
    zb = DASH_LIP + 0.036
    top = lambda x: float(dash_top(x)) - 0.030
    quad = lambda x0, x1, r=0.010: core.fillet_polyline([(x0, zb), (x1, zb), (x1, top(x1)), (x0, top(x0))], r, 5, closed=True)
    left = quad(xs + 0.0615, xs + 0.2035)                 # speaker grille, towards the driver door
    right = quad(xs - 0.144, xs - 0.0615)                 # grille with the fuel gauge
    radio = core.fillet_polyline(_rect(-0.130, 0.118, zs - 0.028, zs + 0.040), 0.006, 4, closed=True)
    glove = core.fillet_polyline(_rect(-0.470, -0.152, zb - 0.002, 0.976), 0.012, 5, closed=True)
    ash = core.fillet_polyline(_rect(-0.022, 0.058, DASH_LIP + 0.024, DASH_LIP + 0.054), 0.004, 3, closed=True)
    speedo = [(xs + 0.0535 * math.cos(t), zs + 0.0535 * math.sin(t)) for t in np.linspace(0, core.TAU, 48, endpoint=False)]
    cutters = [dash_prism(f"cut{i}", o, -0.030, 0.030) for i, o in enumerate((left, right, radio, glove, ash, speedo))]
    cutter = core.join("dash_cutter", cutters)
    mod = shell.modifiers.new("openings", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter
    core.apply_modifiers(shell)
    bpy.data.objects.remove(cutter, do_unlink=True)
    core.shade(shell, True, 35.0)

    fixed = [shell]
    fixed.append(dash_prism("grille_back_l", _grown(left, 0.005), -0.0085, -0.0065, black))
    fixed.append(dash_prism("grille_back_r", _grown(right, 0.005), -0.0085, -0.0065, black))
    fixed.append(dash_prism("radio_blank", _grown(radio, 0.004), -0.0040, -0.0028, paint))
    # slotted grilles: painted bars over the dark backing, in two rows split by the chrome spear
    gauge_x, gauge_z = xs - 0.111, zs + 0.004
    def bars(x0, x1, rows):
        out = []
        for x in np.arange(x0, x1 + 1e-6, 0.0066):
            for z0, z1 in rows(x):
                if z1 - z0 > 0.006:
                    out.append(dash_prism("bar", _rect(x - 0.0016, x + 0.0016, z0, z1), -0.0066, -0.0004, paint))
        return out
    fixed += bars(xs + 0.0715, xs + 0.1940, lambda x: ((zb + 0.006, zs - 0.0075), (zs + 0.0075, top(x) - 0.006)))
    fixed += bars(xs - 0.1345, xs - 0.0710, lambda x: ((zb + 0.006, gauge_z - 0.0295), (gauge_z + 0.0295, top(x) - 0.006)))
    spear = lambda pts: dash_prism("strip", pts, -0.0006, 0.0028, chrome, bevel=0.0011)
    h = 0.0034
    fixed.append(spear([(xs + 0.199, zs), (xs + 0.191, zs + h), (xs + 0.0645, zs + h), (xs + 0.0645, zs - h), (xs + 0.191, zs - h)]))
    fixed.append(spear(_rect(gauge_x + 0.0262, xs - 0.0590, zs - h, zs + h)))
    fixed.append(spear(_rect(-0.1495, gauge_x - 0.0262, zs - h, zs + h)))
    fixed.append(spear([(-0.474, zs - h), (-0.498, zs - h), (-0.512, zs), (-0.498, zs + h), (-0.474, zs + h)]))
    # glovebox tub behind the door
    tub_out, tub_in = _grown(glove, 0.004), _grown(glove, -0.001)
    fixed.append(dash_prism("glove_tub", tub_out, -0.130, -0.0045, black, holes=[tub_in]))
    fixed.append(dash_prism("glove_tub_back", tub_out, -0.134, -0.130, black))
    reg.add("dashboard", "interior", "Painel", "Dashboard", core.join("dashboard", fixed),
            info_pt="Painel de chapa estampada, pintado na cor do carro, com as grades do alto-falante e o friso cromado.",
            info_en="Pressed-steel dashboard painted in the body colour, with the speaker grilles and the chrome strip.")

    # speedometer
    sp = [dash_lathe("bezel", [(0.0500, 0.0052), (0.0518, 0.0092), (0.0552, 0.0096), (0.0578, 0.0062), (0.0586, 0.0012),
                               (0.0586, 0.0), (0.0490, 0.0), (0.0490, 0.0052), (0.0500, 0.0052)], xs, zs, chrome, 64, 30.0)]
    sp.append(dash_lathe("lens", [(0.0, 0.0054), (0.030, 0.0049), (0.0492, 0.0036), (0.0492, 0.0026), (0.0, 0.0032)], xs, zs, M("glass"), 48))
    sp.append(dash_lathe("dial", [(0.0, -0.0056), (0.0494, -0.0056), (0.0494, -0.0080), (0.0, -0.0080)], xs, zs, M("plastic_black"), 48))
    sp.append(dash_lathe("dial_centre", [(0.0, -0.0050), (0.0262, -0.0050), (0.0268, -0.0056), (0.0, -0.0056)], xs, zs, M("gauge_grey"), 40))
    sp.append(dash_lathe("can", [(0.0, -0.0080), (0.0505, -0.0080), (0.0505, -0.058), (0.040, -0.064), (0.0, -0.064)], xs, zs, M("steel"), 32))
    mark = M("gauge")
    angle = lambda v: math.radians(40.0 + v / 140.0 * 280.0)        # clockwise from six o'clock, as the driver sees it
    spot = lambda v, r: (xs + r * math.sin(angle(v)), zs - r * math.cos(angle(v)))
    for v in range(0, 141, 10):
        major = v % 20 == 0
        r0, half = (0.0395, 0.00085) if major else (0.0425, 0.00050)
        a = angle(v)
        radial, across = np.array([math.sin(a), -math.cos(a)]), np.array([math.cos(a), math.sin(a)])
        centre = np.array([xs, zs])
        quad_pts = [centre + radial * r0 - across * half, centre + radial * 0.0468 - across * half,
                    centre + radial * 0.0468 + across * half, centre + radial * r0 + across * half]
        sp.append(dash_prism("tick", [tuple(p) for p in quad_pts], -0.0056, -0.0051, mark))
    try:
        for v in range(20, 141, 20):
            px, pz = spot(v, 0.0330)
            sp.append(dash_text(f"n{v}", str(v), 0.0072 if v < 100 else 0.0062, px, pz, -0.0053, mark))
        sp.append(dash_text("kmh", "km/h", 0.0040, xs, zs + 0.0150, -0.0047, M("plastic_black")))
    except Exception as error:      # lettering is a bonus: the dial still reads with its ticks
        print("INTERIOR speedometer lettering skipped:", error)
    sp.append(dash_prism("odometer", core.rounded_rect(0.024, 0.0072, 0.0012, 2, (xs, zs - 0.0125)), -0.0050, -0.0046, M("plastic_black")))
    a0 = angle(0.0)
    radial, across = np.array([math.sin(a0), -math.cos(a0)]), np.array([math.cos(a0), math.sin(a0)])
    centre = np.array([xs, zs])
    needle = [centre - radial * 0.008 - across * 0.0013, centre + radial * 0.0400, centre - radial * 0.008 + across * 0.0013]
    sp.append(dash_prism("needle", [tuple(p) for p in needle], -0.0040, -0.0034, mark))
    sp.append(dash_lathe("needle_hub", [(0.0, -0.0022), (0.0040, -0.0024), (0.0058, -0.0034), (0.0058, -0.0046), (0.0, -0.0046)], xs, zs, M("plastic_black"), 20))
    reg.add("speedometer", "interior", "Velocímetro", "Speedometer", core.join("speedometer", sp),
            info_pt="Único instrumento grande do painel: velocímetro até 140 km/h com hodômetro e luzes-espia, atrás do volante.",
            info_en="The only large instrument: a speedometer to 140 km/h with odometer and warning lamps, right behind the wheel.")

    # fuel gauge in the right grille
    frame_out = core.rounded_rect(0.052, 0.046, 0.0065, 4, (gauge_x, gauge_z))
    frame_in = core.rounded_rect(0.043, 0.037, 0.0040, 4, (gauge_x, gauge_z))
    fg = [dash_prism("fg_frame", frame_out, -0.0010, 0.0058, chrome, holes=[frame_in], bevel=0.0012)]
    fg.append(dash_prism("fg_glass", _grown(frame_in, 0.0006), 0.0024, 0.0034, M("glass")))
    fg.append(dash_prism("fg_face", _grown(frame_in, 0.0012), -0.0048, -0.0036, M("plastic_black")))
    fg.append(dash_prism("fg_can", _grown(frame_in, 0.0018), -0.045, -0.0048, M("steel")))
    for frac in (0.0, 0.5, 1.0):
        a = math.radians(-52.0 + 104.0 * frac)
        base = np.array([gauge_x - 0.019 * math.sin(a), gauge_z - 0.013 + 0.019 * math.cos(a)])
        tip = np.array([gauge_x - 0.0245 * math.sin(a), gauge_z - 0.013 + 0.0245 * math.cos(a)])
        side = np.array([math.cos(a), math.sin(a)]) * 0.0008
        fg.append(dash_prism("fg_mark", [tuple(base - side), tuple(tip - side), tuple(tip + side), tuple(base + side)], -0.0036, -0.0032, mark))
    a = math.radians(-20.0)
    tip = np.array([gauge_x - 0.0225 * math.sin(a), gauge_z - 0.013 + 0.0225 * math.cos(a)])
    foot = np.array([gauge_x, gauge_z - 0.013])
    side = np.array([math.cos(a), math.sin(a)]) * 0.0007
    fg.append(dash_prism("fg_needle", [tuple(foot - side), tuple(tip), tuple(foot + side)], -0.0031, -0.0027, M("cable_red")))
    reg.add("fuel_gauge", "interior", "Marcador de combustível", "Fuel gauge", core.join("fuel_gauge", fg),
            info_pt="Marcador mecânico do tanque dianteiro de 40 litros, ligado à boia por um cabo.",
            info_en="Mechanical gauge for the 40-litre front tank, worked by a cable from the float.")

    # glovebox door, hinged along its lower edge
    door = [dash_prism("glove_door", _grown(glove, -0.0012), -0.0032, 0.0, paint, bevel=0.0008)]
    door.append(spear(_rect(-0.466, -0.1555, zs - h, zs + h)))
    door.append(dash_lathe("glove_button", [(0.0, 0.0068), (0.0048, 0.0064), (0.0068, 0.0042), (0.0068, 0.0), (0.0, 0.0)], -0.311, 0.966, chrome, 20))
    hinge = (-0.311, float(dash_y(-0.311, zb)), zb - 0.002)
    reg.add("glovebox_door", "interior", "Tampa do porta-luvas", "Glovebox door", core.join("glovebox_door", door),
            pivot=hinge, axis=core.X,
            info_pt="Tampa de chapa na cor do carro, articulada embaixo, com botão de pressão cromado.",
            info_en="Sheet-metal door in the body colour, hinged at the bottom, with a chrome push button.")

    # ashtray in the middle of the lower edge
    ax, az = 0.018, DASH_LIP + 0.039
    tray = [dash_prism("ash_front", _grown(ash, -0.0010), -0.0020, 0.0010, paint, bevel=0.0008)]
    tray.append(dash_prism("ash_box", _grown(ash, -0.0030), -0.072, -0.0020, M("steel")))
    tray.append(dash_lathe("ash_knob", [(0.0, 0.0165), (0.0050, 0.0158), (0.0078, 0.0125), (0.0070, 0.0090), (0.0030, 0.0070),
                                        (0.0030, 0.0010), (0.0, 0.0010)], ax, az, M("ivory"), 20))
    reg.add("ashtray", "interior", "Cinzeiro", "Ashtray", core.join("ashtray", tray),
            info_pt="Gaveta de aço que corre para fora, com puxador de marfim.",
            info_en="Steel drawer that slides out, with an ivory pull.")

    # ivory pull knobs: lights and wipers
    knob_profile = [(0.0, 0.0245), (0.0070, 0.0238), (0.0108, 0.0200), (0.0100, 0.0155), (0.0042, 0.0125), (0.0034, 0.0030),
                    (0.0, 0.0030)]
    knobs = []
    for kx in (0.085, -0.045):
        kz = min(float(dash_top(kx)) - 0.018 - 0.013, zs + 0.058)
        knobs.append(dash_lathe("knob", knob_profile, kx, kz, M("ivory"), 24))
        knobs.append(dash_lathe("knob_ring", [(0.0, 0.0030), (0.0070, 0.0028), (0.0086, 0.0012), (0.0086, 0.0), (0.0, 0.0)], kx, kz, chrome, 24))
    reg.add("dash_knobs", "interior", "Botões do painel", "Dashboard knobs", core.join("dash_knobs", knobs),
            info_pt="Botões de puxar em marfim: faróis e limpadores de para-brisa.",
            info_en="Ivory pull knobs: headlights and windshield wipers.")

    # passenger grab handle on the upper roll, above the glovebox
    phi = math.radians(38.0)
    normal = np.array([0.0, math.cos(phi), math.sin(phi)])
    def on_roll(x):
        zt = float(dash_top(x))
        return np.array([x, float(dash_y(x, zt - 0.018)) - 0.030 + 0.030 * math.cos(phi), zt - 0.018 + 0.030 * math.sin(phi)])
    a_pt, b_pt = on_roll(-0.238), on_roll(-0.408)
    handle = []
    for p in (a_pt, b_pt):
        handle.append(_lathe("grab_mount", [(0.0, 0.016), (0.0075, 0.0155), (0.0105, 0.0105), (0.0115, 0.0), (0.0, 0.0)],
                             tuple(normal), tuple(p - normal * 0.001), chrome, 24))
    t = np.linspace(0.0, 1.0, 21)
    strap = a_pt[None] * (1 - t)[:, None] + b_pt[None] * t[:, None] + normal[None] * (0.0125 + 0.019 * np.sin(np.pi * t) ** 0.8)[:, None]
    handle.append(core.sweep("grab_strap", strap, core.rounded_rect(0.0075, 0.0150, 0.0034, 3), M("ivory"), up=tuple(normal),
                             fixed_up=True, sharp_angle=50.0))
    reg.add("grab_handle", "interior", "Alça do passageiro", "Passenger grab handle", core.join("grab_handle", handle),
            info_pt="Alça de marfim presa no painel, à frente do passageiro.",
            info_en="Ivory grab handle on the dashboard in front of the passenger.")


# ----------------------------------------------------------------------------------------------------------------------
# steering wheel and column
# ----------------------------------------------------------------------------------------------------------------------
def steering(reg):
    c, a = steering_line()
    ex = np.array([-1.0, 0.0, 0.0])              # to the driver's right
    ey = np.cross(a, ex)                         # up in the plane of the wheel
    ivory, chrome = M("ivory"), M("chrome")
    R = D.STEERING_WHEEL_DIAMETER / 2.0
    tube_r = 0.0112
    parts = [core.transform(core.torus("rim", R - tube_r, tube_r, (0, 0, 0), core.Z, 72, 10, ivory), scale=(1.0, 1.0, 1.18))]
    parts.append(_lathe("hub", [(0.0, -0.046), (0.034, -0.046), (0.041, -0.050), (0.049, -0.060), (0.047, -0.072), (0.035, -0.090),
                                (0.026, -0.104), (0.0, -0.104)], core.Z, (0, 0, 0), ivory, 40))
    parts.append(_lathe("horn_button", [(0.0, -0.0380), (0.016, -0.0390), (0.028, -0.0422), (0.0325, -0.0460), (0.0325, -0.0480),
                                        (0.0, -0.0480)], core.Z, (0, 0, 0), M("plastic_black"), 40))
    parts.append(core.torus("button_ring", 0.0335, 0.0019, (0, 0, -0.0455), core.Z, 40, 8, chrome))
    for s in (1.0, -1.0):
        path = core.catmull_rom([(s * 0.036, -0.004, -0.060), (s * 0.070, -0.009, -0.057), (s * 0.115, -0.019, -0.040),
                                 (s * 0.160, -0.029, -0.014), (s * (R - tube_r - 0.002), -0.034, -0.003)], 6)
        parts.append(core.sweep("spoke", path, core.rounded_rect(0.011, 0.026, 0.0048, 3), ivory, up=(0, 0, 1), fixed_up=True,
                                scales=np.linspace(1.12, 0.78, len(path)), sharp_angle=50.0))
    # chrome horn half ring: two bars lying over the spokes joined by the lower half circle
    rh, zr = 0.130, -0.012
    th0 = -math.asin(0.020 / rh)
    ring = [(rh * math.cos(t), rh * math.sin(t), zr) for t in np.linspace(th0, -math.pi - th0, 41)]
    bar_r = core.catmull_rom([(0.034, -0.006, -0.0400), (0.075, -0.012, -0.0300), ring[0]], 6)
    bar_l = core.catmull_rom([ring[-1], (-0.075, -0.012, -0.0300), (-0.034, -0.006, -0.0400)], 6)
    horn = np.concatenate([bar_r[:-1], np.array(ring), bar_l[1:]])
    parts.append(core.pipe("horn_ring", horn, 0.0036, chrome, 8))
    wheel = core.join("steering_wheel", parts)
    _place(wheel, c, ex, ey, a)
    reg.add("steering_wheel", "interior", "Volante", "Steering wheel", wheel, pivot=tuple(c), axis=tuple(a),
            info_pt="Volante fino de dois raios, 400 mm de diâmetro, com meio aro de buzina cromado. Dá 2,6 voltas de batente a batente.",
            info_en="Thin two-spoke wheel, 400 mm across, with a chrome half horn ring. It turns 2.6 times lock to lock.")

    # column inside the cabin: from the hub to the front bulkhead
    top = c - 0.104 * a
    t_fw = (c[1] - D.FIREWALL_Y) / a[1]
    end = c - t_fw * a
    col = [core.cylinder("column_tube", 0.0185, float(np.linalg.norm(end - top)), tuple((top + end) / 2.0), tuple(a), 24, ivory)]
    col.append(core.cylinder("signal_switch", 0.0260, 0.036, tuple(c - 0.126 * a), tuple(a), 28, ivory, chamfer=0.004))
    stalk0 = c - 0.126 * a + np.array([0.022, 0.0, 0.0])
    stalk_dir = _unit((0.90, 0.10, 0.26))
    stalk1 = stalk0 + stalk_dir * 0.105
    col.append(core.pipe("signal_stalk", np.array([stalk0, stalk0 + stalk_dir * 0.05, stalk1]), 0.0030, chrome, 8))
    knob = core.sphere("signal_knob", 0.0072, (0, 0, 0), 16, 10, ivory, scale=(1.0, 1.0, 1.9))
    sy = _unit(np.cross(stalk_dir, Z))
    _place(knob, stalk1 + stalk_dir * 0.006, np.cross(sy, stalk_dir), sy, stalk_dir)
    col.append(knob)
    y_face = float(dash_y(c[0], DASH_LIP))
    at_face = c - (c[1] - y_face) / a[1] * a
    col.append(core.box("column_clamp", (0.060, 0.022, 0.010), (c[0], y_face - 0.016, at_face[2] + 0.024), M("black_satin"), 0.002))
    col.append(core.tube("bulkhead_grommet", 0.031, 0.0185, 0.010, tuple(end + 0.007 * a), tuple(a), 24, M("rubber_seal"), chamfer=0.002))
    reg.add("steering_column", "interior", "Coluna de direção", "Steering column", core.join("steering_column", col),
            info_pt="Tubo que guia a árvore de direção do volante até a caixa, com a alavanca das setas à esquerda.",
            info_en="Tube that carries the steering shaft from the wheel to the steering box, with the indicator stalk on the left.")
    return c, a


# ----------------------------------------------------------------------------------------------------------------------
# levers and pedals
# ----------------------------------------------------------------------------------------------------------------------
def gear_lever(reg):
    b = np.array(D.GEAR_LEVER_BASE, dtype=float) + (0.0, 0.0, TUNNEL_MAT)
    path = core.catmull_rom([b + (0, 0.000, 0.004), b + (0, 0.008, 0.055), b + (0, 0.032, 0.140), b + (0, 0.076, 0.236),
                             b + (0, 0.108, 0.300)], 8)
    parts = [core.pipe("lever", path, 0.0062, M("chrome"), 12)]
    parts.append(core.sphere("lever_knob", 0.0185, tuple(b + (0, 0.115, 0.315)), 24, 14, M("ivory"), scale=(1.0, 1.0, 1.12)))
    boot = _lathe("lever_boot", [(0.0, 0.068), (0.010, 0.068), (0.012, 0.062), (0.018, 0.056), (0.016, 0.050), (0.026, 0.042),
                                 (0.024, 0.036), (0.035, 0.027), (0.033, 0.021), (0.044, 0.011), (0.046, 0.004), (0.046, 0.0),
                                 (0.0, 0.0)], core.Z, tuple(b), M("rubber_seal"), 28, 60.0)
    k = 0.011 / 0.068                    # lean the boot along the lever, keeping its foot flat on the tunnel
    core.transform(boot, matrix=((1, 0, 0, 0), (0, 1, k, -k * b[2]), (0, 0, 1, 0), (0, 0, 0, 1)))
    parts.append(boot)
    parts.append(core.cylinder("boot_plate", 0.053, 0.004, tuple(b + (0, 0, 0.0022)), core.Z, 32, M("black_satin"), chamfer=0.001))
    reg.add("gear_lever", "interior", "Alavanca de câmbio", "Gear lever", core.join("gear_lever", parts), pivot=tuple(b), axis=core.X,
            info_pt="Alavanca longa no túnel central: quatro marchas à frente, todas sincronizadas, e a ré.",
            info_en="Long lever on the centre tunnel: four forward gears, all with synchromesh, and reverse.")


def handbrake(reg):
    p = np.array(D.HANDBRAKE_BASE, dtype=float) + (0.0, 0.0, TUNNEL_MAT)
    pivot = p + (0.0, 0.030, 0.018)
    rise = math.radians(14.0)
    u = np.array([0.0, -math.cos(rise), math.sin(rise)])
    black = M("black_satin")
    parts = [core.sweep("hb_lever", np.array([pivot - u * 0.02, pivot + u * 0.195]), core.rounded_rect(0.014, 0.020, 0.004, 3), black,
                        up=(0, 0, 1), fixed_up=True)]
    parts.append(core.cylinder("hb_grip", 0.0125, 0.108, tuple(pivot + u * 0.245), tuple(u), 20, M("plastic_black"), chamfer=0.003))
    for k in range(6):
        parts.append(core.torus("hb_rib", 0.0126, 0.0016, tuple(pivot + u * (0.205 + 0.016 * k)), tuple(u), 20, 6, M("plastic_black")))
    parts.append(core.cylinder("hb_button", 0.0055, 0.014, tuple(pivot + u * 0.304), tuple(u), 14, M("chrome"), chamfer=0.0015))
    dome = [(math.sin(t), 0.026 * math.cos(t)) for t in np.linspace(0.0, math.pi / 2, 9)] + [(0.0, 0.0)]
    dome[0] = (0.0, 0.026)
    boot = _lathe("hb_boot", dome, core.Z, (0, 0, 0), M("rubber_seal"), 24, 60.0)
    parts.append(core.transform(boot, scale=(0.030, 0.058, 1.0), location=tuple(p + (0.0, 0.020, 0.004))))
    parts.append(core.box("hb_plate", (0.074, 0.140, 0.004), tuple(p + (0.0, 0.020, 0.0022)), black, 0.0015))
    # the two heater levers that arrived for 1965, one each side of the handbrake
    for side, mat in ((1.0, "plastic_red"), (-1.0, "ivory")):
        foot = p + (side * 0.029, 0.085, 0.002)
        head = foot + (0.0, -0.030, 0.062)
        parts.append(core.pipe("heat_lever", np.array([foot, head]), 0.0030, M("chrome"), 8))
        parts.append(core.sphere("heat_knob", 0.0085, tuple(head + (0.0, -0.003, 0.006)), 16, 10, M(mat)))
    reg.add("handbrake_lever", "interior", "Freio de mão", "Handbrake lever", core.join("handbrake_lever", parts),
            pivot=tuple(pivot), axis=core.X,
            info_pt="Puxa por cabos os freios traseiros. Ao lado ficam as duas alavancas do ar quente, novidade do modelo 1965.",
            info_en="Pulls the rear brakes through cables. Beside it sit the two heater levers, new for the 1965 model.")


def pedals(reg):
    f = D.FLOOR_Z
    yp, zp = D.PEDALS_Y, f + 0.165
    shaft_y, shaft_z = yp - 0.058, f + 0.050
    black, rubber = M("black_satin"), M("rubber")
    parts = [core.cylinder("pedal_shaft", 0.011, 0.246, (0.2200, shaft_y, shaft_z), core.X, 16, M("steel"), chamfer=0.002)]
    tilt = math.atan2(0.57, 0.82)
    normal = np.array([0.0, math.cos(tilt), math.sin(tilt)])
    for px, width in ((0.300, 0.056), (0.215, 0.066)):
        arm = core.catmull_rom([(px, shaft_y, shaft_z), (px, shaft_y + 0.002, f + 0.102), (px, yp - 0.034, f + 0.148),
                                (px, yp - 0.010, zp - 0.004)], 6)
        parts.append(core.sweep("pedal_arm", arm, core.rounded_rect(0.007, 0.022, 0.0025, 2), black, up=(0, 1, 0), fixed_up=True))
        parts.append(core.tube("pedal_eye", 0.017, 0.011, 0.026, (px, shaft_y, shaft_z), core.X, 16, black, chamfer=0.002))
        pad = core.box("pedal_pad", (width, 0.012, 0.064), (0, 0, 0), rubber, 0.004)
        ribs = [core.box("pad_rib", (width - 0.010, 0.003, 0.004), (0, 0.007, z), rubber, 0.001) for z in (-0.020, -0.007, 0.007, 0.020)]
        pad = core.join("pedal_pad", [pad] + ribs)
        core.rotated(pad, core.X, tilt)
        parts.append(core.moved(pad, (px, yp, zp)))
    # roller accelerator close to the tunnel
    ax = 0.130
    roller = np.array([ax, yp, f + 0.105])
    hinge = np.array([ax, yp + 0.062, f + 0.0215])
    parts.append(core.cylinder("accel_roller", 0.015, 0.052, tuple(roller), core.X, 20, M("plastic_black"), chamfer=0.003))
    parts.append(core.sweep("accel_arm", np.array([hinge, (hinge + roller) / 2 + (0, 0.004, 0.0), roller]),
                            core.rounded_rect(0.006, 0.020, 0.002, 2), black, up=(0, 1, 0), fixed_up=True))
    parts.append(core.box("accel_hinge", (0.040, 0.030, 0.012), tuple(hinge + (0, 0, -0.008)), black, 0.003))
    parts.append(core.pipe("accel_rod", np.array([roller + (0.0, -0.010, 0.0), (ax, D.FIREWALL_Y + 0.010, f + 0.150)]), 0.0030, M("steel"), 8))
    reg.add("pedal_cluster", "interior", "Pedais", "Pedals", core.join("pedal_cluster", parts), pivot=(0.2175, shaft_y, shaft_z), axis=core.X,
            info_pt="Embreagem e freio articulados no assoalho, num eixo preso ao túnel; o acelerador é um rolete.",
            info_en="Clutch and brake hinged at the floor on a shaft fixed to the tunnel; the accelerator is a roller.")


# ----------------------------------------------------------------------------------------------------------------------
# mirror, visors, mats, luggage well
# ----------------------------------------------------------------------------------------------------------------------
HEADER = (0.0, -0.362, 1.366)      # lower inner edge of the windshield header on the centre line (read off the body shape)


def rearview_mirror(reg):
    mount = np.array(HEADER) + (0.0, -0.006, 0.004)
    centre = np.array(HEADER) + (0.0, 0.038, -0.052)
    eye = np.array([D.FRONT_SEAT_X, 0.26, 1.17])
    ez = _unit(eye - centre)
    ex = _unit(np.cross(Z, ez))
    ey = np.cross(ez, ex)
    chrome = M("chrome")
    body = _plate("mirror_case", core.rounded_rect(0.205, 0.064, 0.024, 6), -0.012, 0.0, chrome, 0.004)
    glass = _plate("mirror_glass", core.rounded_rect(0.193, 0.052, 0.019, 6), -0.0002, 0.0010, M("mirror_glass"))
    ball = core.sphere("mirror_ball", 0.0085, (0, 0, -0.018), 16, 10, chrome)
    parts = [_place(o, centre, ex, ey, ez) for o in (body, glass, ball)]
    joint = centre - 0.018 * ez
    parts.append(core.pipe("mirror_stem", core.catmull_rom([joint, (joint + mount) / 2 + (0.0, -0.006, 0.004), mount], 6), 0.0045, chrome, 10))
    parts.append(core.cylinder("mirror_foot", 0.013, 0.005, tuple(mount), tuple(_unit((0.0, 0.55, -0.83))), 20, chrome, chamfer=0.0015))
    reg.add("rearview_mirror", "interior", "Retrovisor interno", "Rear-view mirror", core.join("rearview_mirror", parts), pivot=tuple(joint),
            info_pt="Espelho preso por uma haste à travessa acima do para-brisa, com junta de esfera.",
            info_en="Mirror hung on a stem from the header above the windshield, on a ball joint.")


def sun_visor(name):
    """Left visor, folded up against the headliner just behind the windshield header."""
    gap = 0.020
    a = np.array([0.135, -0.346, 1.362 - gap])       # inner end of the hinge edge
    b = np.array([0.445, -0.350, 1.296 - gap])       # outer end, lower: the roof falls towards the door
    c = np.array([0.135, -0.216, 1.409 - gap])       # inner rear corner
    ex = _unit(b - a)
    ez = _unit(np.cross(ex, c - a))
    ey = np.cross(ez, ex)
    length, depth = float(np.linalg.norm(b - a)), 0.128
    pad = _plate(name + ".pad", core.rounded_rect(length, depth, 0.030, 6, (length / 2, depth / 2)), -0.007, 0.007,
                 M("vinyl_ivory"), 0.005)
    rod = core.pipe(name + ".rod", np.array([(length - 0.090, 0.004, 0.0), (length + 0.012, 0.004, 0.0), (length + 0.030, 0.002, 0.016)]),
                    0.0032, M("chrome"), 8)
    foot = core.cylinder(name + ".foot", 0.010, 0.006, (length + 0.030, 0.002, 0.019), core.Z, 16, M("chrome"), chamfer=0.0015)
    clip = core.box(name + ".clip", (0.010, 0.014, 0.012), (0.012, 0.006, 0.010), M("chrome"), 0.002)
    objs = [_place(o, a, ex, ey, ez) for o in (pad, rod, foot, clip)]
    return core.join(name, objs), tuple(a), tuple(ex)


def floor_mats(reg):
    """Ribbed rubber each side of the tunnel, narrowing between the front wheel housings and running up the toe board."""
    rubber = M("rubber")
    f = D.FLOOR_Z
    x0 = D.TUNNEL_HALF_WIDTH_BASE + 0.006
    outer = lambda y: float(np.interp(y, [-0.92, -0.80, -0.52], [0.440, 0.470, 0.615]))     # outer edge of the mat
    line = np.array([(MAT_REAR_Y, f), (0.20, f), (-0.10, f), (-0.40, f), (-0.52, f), (-0.62, f), (-0.72, f),
                     (-0.80, f), (-0.838, f + 0.002), (-0.872, f + 0.012), (-0.900, f + 0.044), (-0.916, f + 0.095)])
    tangent = np.gradient(line, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    normal = np.stack([tangent[:, 1], -tangent[:, 0]], axis=1)                              # up, then towards the cabin
    ribs = 42
    us = np.linspace(0.0, 1.0, 2 * ribs + 1)
    heights = np.where(np.arange(2 * ribs + 1) % 2 == 0, 0.0048, 0.0064)
    sections = []
    for (y, z), n in zip(line, normal):
        xs = x0 + us * (outer(y) - x0)
        top = [(x, y + h * n[0], z + h * n[1]) for x, h in zip(xs, heights)]
        low = [(xs[-1], y + 0.0006 * n[0], z + 0.0006 * n[1]), (xs[0], y + 0.0006 * n[0], z + 0.0006 * n[1])]
        sections.append(np.array(top + low))
    left = core.loft("mat_left", sections, rubber, closed_u=False, closed_v=True, cap=True, sharp_angle=18.0)
    right = core.mirrored(left, "mat_right")
    # the same rubber goes over the tunnel
    tt, bw, tw = D.TUNNEL_TOP_Z + 0.004, D.TUNNEL_HALF_WIDTH_BASE + 0.005, D.TUNNEL_HALF_WIDTH_TOP + 0.004
    outer_u = core.fillet_polyline([(f + 0.001, -bw), (tt, -tw), (tt, tw), (f + 0.001, bw)], [0.0, 0.022, 0.022, 0.0], 5)
    inner_u = outer_u.copy()
    inner_u[:, 0] -= 0.003
    inner_u[:, 1] *= (bw - 0.003) / bw
    hump = np.concatenate([outer_u, inner_u[::-1]])
    tunnel = core.sweep("mat_tunnel", np.array([(0.0, MAT_REAR_Y, 0.0), (0.0, -0.900, 0.0)]), hump, rubber, up=(0, 0, 1),
                        fixed_up=True, sharp_angle=40.0)
    reg.add("floor_mats", "interior", "Tapetes de borracha", "Rubber floor mats", core.join("floor_mats", [left, right, tunnel]),
            info_pt="Borracha frisada sobre o assoalho e o túnel; estreita entre as caixas de roda e sobe pela parede dos pedais.",
            info_en="Ribbed rubber over the floor and the tunnel; it narrows between the wheel housings and runs up the pedal bulkhead.")


def luggage_tray(reg, backrest):
    base, recline = backrest
    carpet = M("carpet")
    zf, half, half_top = 0.655, 0.445, 0.395
    lean = math.tan(recline)
    y_front = base[1] + (zf - base[2]) * lean + 0.130            # just behind the backrest
    y_wall, z_top = 1.400, 0.930
    floor = [(y_front, zf - 0.008), (y_wall + 0.012, zf - 0.008), (y_wall + 0.012, zf), (y_front, zf)]
    parts = [core.extrude("tray_floor", floor, 2 * half, core.X, (0, 0, 0), carpet, bevel_width=0.002)]
    wall = []
    for z in (zf - 0.008, zf + 0.10, z_top):                     # back wall leans back and narrows under the rear window
        t = (z - zf) / (z_top - zf)
        hw, y = half + (half_top - half) * max(t, 0.0), y_wall + 0.030 * max(t, 0.0)
        wall.append(np.array([(-hw, y, z), (hw, y, z), (hw, y + 0.010, z), (-hw, y + 0.010, z)]))
    parts.append(core.loft("tray_wall", wall, carpet, closed_u=False, closed_v=True, cap=True, sharp_angle=30.0))
    side = [(y_front + 0.002, zf), (y_wall + 0.004, zf), (y_wall + 0.022, 0.850), (y_front + 0.002 + (0.850 - zf) * lean, 0.850)]
    for s in (-1.0, 1.0):
        parts.append(core.extrude("tray_side", side, 0.008, core.X, (s * (half - 0.004), 0, 0), carpet, bevel_width=0.002))
    reg.add("rear_luggage_tray", "interior", "Forro do porta-objetos", "Rear luggage well lining", core.join("rear_luggage_tray", parts),
            info_pt="Forro do vão atrás do banco traseiro, o segundo porta-malas do carro, em cima do câmbio.",
            info_en="Lining of the well behind the rear seat, the car's second luggage space, above the gearbox.")


# ----------------------------------------------------------------------------------------------------------------------
def build(reg: core.Registry):
    c, a = steering_line()
    print(f"INTERIOR steering wheel centre {np.round(c, 4).tolist()} axis {np.round(a, 4).tolist()} "
          f"(datum {D.STEERING_WHEEL_CENTER} {D.STEERING_AXIS}); dashboard lip z {DASH_LIP}, speedometer z {SPEEDO_Z:.4f}", flush=True)

    left = front_seat("seat_front_left", D.FRONT_SEAT_X)
    reg.add("seat_front_left", "interior", "Banco dianteiro esquerdo (motorista)", "Left front seat (driver)", left,
            info_pt="Banco individual de encosto baixo, em courvin preto com gomos e vivo claro, sobre armação tubular e dois trilhos.",
            info_en="Low-back bucket seat in black leatherette with pleats and light piping, on a tubular frame and two rails.")
    right = front_seat("seat_front_right", -D.FRONT_SEAT_X)
    reg.add("seat_front_right", "interior", "Banco dianteiro direito (passageiro)", "Right front seat (passenger)", right,
            info_pt="Igual ao do motorista; o encosto tomba para a frente para dar acesso ao banco traseiro.",
            info_en="Same as the driver's; its backrest tips forward to reach the rear seat.")
    cushion, back, backrest = rear_seat()
    reg.add("seat_rear_cushion", "interior", "Assento do banco traseiro", "Rear seat cushion", cushion,
            info_pt="Assento inteiriço, recortado atrás para encaixar entre as caixas de roda; a bateria fica embaixo dele.",
            info_en="One-piece cushion, notched at the back to sit between the wheel housings; the battery lives under it.")
    reg.add("seat_rear_backrest", "interior", "Encosto do banco traseiro", "Rear seat backrest", back,
            info_pt="Encosto inteiriço que rebate para a frente e aumenta o espaço de bagagem.",
            info_en="One-piece backrest that folds forward to enlarge the luggage space.")

    dashboard(reg, float(c[0]))
    steering(reg)
    gear_lever(reg)
    handbrake(reg)
    pedals(reg)
    rearview_mirror(reg)
    visor, hinge, axis = sun_visor("sun_visor_left")
    reg.add("sun_visor_left", "interior", "Para-sol esquerdo", "Left sun visor", visor, pivot=hinge, axis=axis,
            info_pt="Para-sol estofado, preso por uma haste cromada à travessa do teto.",
            info_en="Padded sun visor on a chrome rod fixed to the roof header.")
    mirror_axis = (-axis[0], axis[1], axis[2])
    reg.add("sun_visor_right", "interior", "Para-sol direito", "Right sun visor", core.mirrored(visor, "sun_visor_right"),
            pivot=(-hinge[0], hinge[1], hinge[2]), axis=mirror_axis,
            info_pt="Para-sol do passageiro, igual ao do motorista.",
            info_en="Passenger sun visor, same as the driver's.")
    floor_mats(reg)
    luggage_tray(reg, backrest)
