"""Body: shell, doors, lids, fenders, glass, seals and bright mouldings, all cut from the fitted surfaces.

The surfaces (model/data/body_surface.json) and the outlines (model/data/outlines.json) come from the reference
shape; see model/fit/. Here they become real parts: sheet metal with thickness and rolled edges, glass set into
rubber seals, welting between fenders and body.
"""
from __future__ import annotations

import math

import numpy as np

from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

from . import core, datums as D, panels
from .materials import M

GAP = 0.005                 # half of the distance between the outlines of two neighbouring panels (shut lines)
HEM = 0.0025                # radius of every rolled panel edge
RIM_Z = 0.320               # lower edge of the body sides and aprons
ARCH_R = 0.378              # wheel-arch cut in the body, around each wheel centre
DOOR_GLASS_BOTTOM = 0.990   # lower edge of the visible door glass
DOOR_FRAME = 0.045          # width of the painted window frame of the door, glass edge to shut line
DOOR_BOTTOM = 0.385         # lower shut line of the door
APRON_Z = 0.258             # lower edge of the rear apron between the fender tips (it hides the silencer)
APRON_FLAT_X = 0.245        # half width of that straight edge
APRON_JOIN_X = 0.335        # where the apron edge is back up under the fender tips
REAR_SKIRT_Z = 0.390        # lower edge of the body side behind the rear wheel: hidden above the lower fender edge
WHEEL_HOUSE_X = (0.420, 0.385)   # inner wall of the front and of the rear wheel houses
FLOOR_Z = 0.235             # wheel houses and bulkhead reach down to just under the top of the floor pans
TRUNK_FLOOR_Z = 0.546       # floor of the luggage bay: the tank sits on it
NOTCH_R = 0.050             # round notch in the apron over each tailpipe


class Shape:
    """Surfaces and outlines, with the derived curves every part shares."""

    def __init__(self):
        self.S, self.O = panels.load()
        self.main, self.hood_s, self.lid_s = self.S["main"], self.S["hood"], self.S["lid"]
        g = lambda name: panels.outside_ccw(panels.unknot(np.array(self.O[name]["points"])))
        self.door_glass = self._clean_door_glass(g("door_glass"))
        self.door = self._door_outline(g("door"))
        self.quarter_glass = g("quarter_glass")
        self.windshield = g("windshield")
        self.rear_window = g("rear_window")
        self.hood = g("hood")
        self.lid = g("lid")
        self.front_seam = np.array(self.O["front_fender_seam"]["points"])
        self.rear_seam = np.array(self.O["rear_fender_seam"]["points"])

    # ---- side-view helpers: (y, z) of chart points on the main surface and back
    def side(self, tp):
        P, _ = self.main.evaluate(tp[:, 0], tp[:, 1])
        return P[:, 1:3]

    def lift(self, yz, guess=math.radians(80.0)):
        return panels.chart_from_side_view(self.main, yz, guess)

    def _clean_door_glass(self, tp):
        """Visible glass of the door as traced on the scan, with a straight lower edge (the scan dips at the vent wing)."""
        yz = self.side(tp)
        yz[:, 1] = np.maximum(yz[:, 1], DOOR_GLASS_BOTTOM)
        tp = panels.unknot(self.lift(yz, tp[:, 1]))
        return panels.resample(self.main, tp, 0.005)

    def _door_outline(self, traced):
        """Door shut line: the window frame follows the glass at a constant width, the lower door is a rectangle with
        rounded corners between the measured shut lines (front and rear edge, sill)."""
        frame = panels.offset(self.main, self.door_glass, DOOR_FRAME)
        yz = self.side(frame)
        t_yz = self.side(traced)
        low = t_yz[:, 1] < 0.80
        y_front, y_rear = float(np.median(t_yz[low & (t_yz[:, 0] < -0.5), 0])), float(np.median(t_yz[low & (t_yz[:, 0] > 0.25), 0]))
        z_join = 1.035
        # upper part: from the rear edge, over the top, down the front pillar (the loop is counter-clockwise from outside,
        # which in the side view of the left side means: sill rearwards, rear edge up, top forwards, front edge down)
        up = yz[:, 1] >= z_join
        start = int(np.where(up & ~np.roll(up, 1))[0][0])
        order = np.roll(np.arange(len(yz)), -start)
        upper = yz[order][: int(up.sum())]
        r = 0.030
        lower = core.fillet_polyline(np.array([upper[-1], (y_front, 0.955), (y_front, DOOR_BOTTOM), (y_rear, DOOR_BOTTOM), upper[0]]),
                                     [0.0, 0.060, r, r, 0.0], n=8)
        loop = np.concatenate([upper, lower[1:-1]])
        loop = core.resample(loop, int(np.linalg.norm(np.diff(np.concatenate([loop, loop[:1]]), axis=0), axis=1).sum() / 0.005), closed=True)
        return panels.outside_ccw(panels.unknot(self.lift(loop)))

    @staticmethod
    def mirror(tp):
        """The same loop on the right-hand side of the chart (phi -> -phi), still counter-clockwise from outside."""
        return panels.outside_ccw(np.asarray(tp) * [1.0, -1.0])

    def off(self, tp, distance, surface=None, tol=0.00025):
        s = surface or self.main
        return panels.simplify(s, panels.offset(s, tp, distance), tol)

    # ---- lower edge of the shell: aprons, wheel arches and sills, from the nose to the tail (left half, phi >= 0)
    def rim(self):
        s = self.main

        def target(P):
            y = P[:, 1]
            z = np.full(len(y), RIM_Z)
            for yw in (D.FRONT_AXLE_Y, D.REAR_AXLE_Y):
                inside = np.abs(y - yw) < ARCH_R
                arch = D.WHEEL_Z + np.sqrt(np.maximum(ARCH_R ** 2 - (y - yw) ** 2, 0.0))
                z = np.where(inside, np.maximum(z, arch), z)
            return np.where(y > D.REAR_AXLE_Y, np.maximum(z, REAR_SKIRT_Z), z)

        def g(theta, phi):
            P, _ = s.evaluate(theta, phi)
            return P[:, 2] - target(P)

        # Every fan plane meets the rim once: walking down a plane from the centre line (phi growing), the skin is above
        # the rim line until it drops below the sill or enters a wheel arch. Take that first crossing for each theta.
        t_lo, t_hi = s.theta_range[0] + 1e-4, s.theta_range[1] - 1e-4
        thetas = np.linspace(t_lo, t_hi, 2600)
        phis = np.linspace(0.0, s.phi_max - 1e-3, 520)
        TH, PH = np.meshgrid(thetas, phis, indexing="ij")
        G = g(TH.ravel(), PH.ravel()).reshape(TH.shape)
        below = G <= 0
        first = np.argmax(below, axis=1)                      # index of the first sample under the rim line
        has = below.any(axis=1) & (first > 0)                 # planes that start above the rim and come down to it
        lo = phis[np.maximum(first - 1, 0)]
        hi = phis[first]
        for _ in range(30):
            mid = (lo + hi) / 2
            above = g(thetas, mid) > 0
            lo = np.where(above, mid, lo)
            hi = np.where(above, hi, mid)
        rim = np.stack([thetas, (lo + hi) / 2], axis=1)[has]
        P, _ = s.evaluate(rim[:, 0], rim[:, 1])
        # the rear apron is drawn: between the fender tips its edge drops below the sills and has a round notch over
        # each tailpipe. From x = APRON_JOIN_X in to the centre line the edge is given as z(x).
        cut = int(np.where((P[:, 1] > 1.70) & (P[:, 0] < APRON_JOIN_X))[0][0])
        rim = panels.resample(s, rim[:cut], 0.012, closed=False)
        tip_x, tip_z = D.EXHAUST_TIP_X, D.EXHAUST_TIP_Z
        half = math.sqrt(NOTCH_R ** 2 - (APRON_Z - tip_z) ** 2)          # half width of the notch on the edge line
        a0 = math.asin((APRON_Z - tip_z) / NOTCH_R)
        u = np.linspace(0.0, 1.0, 14)[:-1]
        ramp = np.stack([APRON_JOIN_X + (APRON_FLAT_X - APRON_JOIN_X) * u, REAR_SKIRT_Z + (APRON_Z - REAR_SKIRT_Z) * u * u * (3 - 2 * u)], axis=1)
        flat_out = np.stack([np.linspace(APRON_FLAT_X, tip_x + half, 4)[:-1], np.full(3, APRON_Z)], axis=1)
        ang = np.linspace(a0, math.pi - a0, 19)
        notch = np.stack([tip_x + NOTCH_R * np.cos(ang), tip_z + NOTCH_R * np.sin(ang)], axis=1)
        flat_in = np.stack([np.linspace(tip_x - half, 0.0, 17)[1:], np.full(16, APRON_Z)], axis=1)
        edge = np.concatenate([ramp, flat_out, notch, flat_in])
        th, ph = s.locate_xz(edge[:, 0], edge[:, 1], math.radians(140.0), s.theta_range[1] - 1e-4, math.radians(120.0))
        Pe, _ = s.evaluate(th, ph)
        miss = float(np.abs(Pe[:, [0, 2]] - edge).max())
        assert miss < 2e-4, f"rear apron edge not found on the body surface (off by {miss * 1000:.2f} mm)"
        apron = np.stack([th, ph], axis=1)
        apron[-1, 1] = 0.0
        # close the nose on the centre line: the first plane that still has skin above the rim line
        return np.concatenate([[[rim[0, 0] - 1e-4, 0.0]], rim, apron])


def build(reg: core.Registry):
    shape = Shape()
    main = shape.main
    paint, inner = M("paint"), M("paint_matte")

    # ------------------------------------------------------------------ openings shared by shell and doors
    door_skin = shape.off(shape.door, -GAP)
    door_opening = shape.off(shape.door, GAP)
    door_window = shape.off(shape.door_glass, 0.010)
    quarter_opening = shape.off(shape.quarter_glass, 0.016)
    windshield_opening = shape.off(shape.windshield, 0.009)
    rear_window_opening = shape.off(shape.rear_window, 0.009)
    hood_opening = shape.off(shape.hood, -0.022)
    lid_opening = shape.off(shape.lid, -0.022)

    # ------------------------------------------------------------------ shell
    rim = shape.rim()
    outer = np.concatenate([rim, (rim * [1.0, -1.0])[-2:0:-1]])
    outer = panels.simplify(main, panels.outside_ccw(outer), 0.0003)
    holes = [windshield_opening, rear_window_opening, hood_opening, lid_opening, door_opening, shape.mirror(door_opening),
             quarter_opening, shape.mirror(quarter_opening)]
    shell = panels.sheet("body_shell", main, outer, holes, thickness=0.012, hem=HEM, material=paint, inner_material=inner, chord=0.0005)
    reg.add("body_shell", "body", "Carroceria (monobloco)", "Body shell", shell,
            info_pt="Teto, colunas, laterais traseiras e painéis dianteiro e traseiro numa peça só, aparafusada à plataforma.",
            info_en="Roof, pillars, rear quarters and the front and rear panels in one piece, bolted to the platform.")

    # ------------------------------------------------------------------ doors
    hinge_objects, hinge, hinge_axis = hinges(shape)
    for side, key, pt, en in ((1.0, "left", "Porta esquerda (motorista)", "Left door (driver)"), (-1.0, "right", "Porta direita", "Right door")):
        door = panels.sheet(f"door_{key}", main, door_skin, [door_window], thickness=0.030, hem=HEM, side=side, material=paint, inner_material=inner)
        reg.add(f"door_{key}", "doors", pt, en, door, pivot=(side * hinge[0], hinge[1], hinge[2]),
                axis=(side * hinge_axis[0], hinge_axis[1], hinge_axis[2]),
                info_pt="Porta de 950 mm, com duas dobradiças na coluna dianteira; abre cerca de 80 graus.",
                info_en="950 mm door on two hinges at the front pillar; it opens about 80 degrees.")

    # ------------------------------------------------------------------ hood and engine lid
    hood = panels.sheet("hood_front", shape.hood_s, panels.simplify(shape.hood_s, shape.hood, 0.00025), thickness=0.010, hem=0.004,
                        material=paint, inner_material=inner, chord=0.0005)
    reg.add("hood_front", "body", "Capô dianteiro", "Front hood", hood,
            info_pt="Tampa do porta-malas dianteiro, articulada atrás, junto ao para-brisa.",
            info_en="Lid of the front luggage compartment, hinged at the rear, next to the windshield.")
    lid = panels.sheet("engine_lid", shape.lid_s, panels.simplify(shape.lid_s, shape.lid, 0.00025), thickness=0.010, hem=0.004,
                       material=paint, inner_material=inner)
    reg.add("engine_lid", "body", "Tampa do motor", "Engine lid", lid,
            info_pt="Tampa do compartimento do motor, articulada em cima.",
            info_en="Lid of the engine compartment, hinged at the top.")

    # things that are part of the shell: drip rails, air louvres, wheel houses
    extras = [gutter(shape, side) for side in (1.0, -1.0)] + louvres(shape) + wheel_houses(shape, rim) + hinge_objects + bulkhead(shape)
    reg.parts["body_shell"].objects += extras

    fenders(reg, shape)
    glazing(reg, shape, door_window, quarter_opening, windshield_opening, rear_window_opening)
    brightwork(reg, shape)
    running_boards(reg, shape)
    linings(reg, shape, [windshield_opening, rear_window_opening, quarter_opening, shape.mirror(quarter_opening), door_opening, shape.mirror(door_opening)])
    anchors(reg, shape)


# ----------------------------------------------------------------------------------------------------------------------
def _project_circle(surface, center, normal, radius_a, radius_b=None, major=None, n=72):
    """Chart loop of an ellipse drawn around `center` in the plane across `normal` and dropped onto the surface along it."""
    c = np.asarray(center, dtype=float)
    a = np.asarray(normal, dtype=float)
    a /= np.linalg.norm(a)
    u = np.cross(a, [0.0, 0.0, 1.0]) if major is None else np.asarray(major, dtype=float) - a * np.dot(major, a)
    u /= np.linalg.norm(u)
    v = np.cross(a, u)
    t = np.linspace(0.0, math.tau, n, endpoint=False)
    Q = c + radius_a * np.cos(t)[:, None] * u + (radius_b or radius_a) * np.sin(t)[:, None] * v
    shift = np.zeros(n)
    for _ in range(14):
        X = Q + shift[:, None] * a
        th, ph = surface.locate(X)
        P, _ = surface.evaluate(th, ph)
        shift += (P - X) @ a
    th, ph = surface.locate(Q + shift[:, None] * a)
    return panels.outside_ccw(np.stack([th, ph], axis=1))


def fenders(reg, shape):
    paint, inner = M("paint"), M("paint_matte")
    for which, pt, en in (("front", "dianteiro", "front"), ("rear", "traseiro", "rear")):
        S = shape.S[f"fender_{which}"]
        o = shape.O[f"fender_{which}"]
        alpha, lip, seam = np.array(o["alpha"]), np.array(o["lip"]), np.array(o["seam"])
        # the inboard edge goes a little past the seam, into the body, so that fender and body always meet
        rho = S.rho(alpha, seam)
        tuck = seam - 0.014 / np.maximum(rho, 0.05)
        loop = np.concatenate([np.stack([alpha, lip], axis=1), np.stack([alpha, tuck], axis=1)[::-1]])
        loop = panels.simplify(S, panels.outside_ccw(panels.resample(S, loop, 0.008)), 0.0003)
        holes = []
        if which == "front":
            for h in o["holes"]:
                big = h["r_major"] > 0.09
                r = D.HEADLIGHT_HOLE_DIAMETER / 2 if big else None
                holes.append(_project_circle(S, h["center"], h["normal"], r or h["r_major"] * 0.92, r or h["r_minor"] * 0.92,
                                             None if big else h["major_dir"], 64 if big else 36))
        for side, key, spt, sen in ((1.0, "left", "esquerdo", "left"), (-1.0, "right", "direito", "right")):
            obj = panels.sheet(f"fender_{which}_{key}", S, loop, holes, thickness=0.010, hem=0.004, side=side, material=paint,
                               inner_material=inner, s_max=0.040)
            reg.add(f"fender_{which}_{key}", "body", f"Para-lama {pt} {spt}", f"{sen.capitalize()} {en} fender", obj,
                    info_pt="Para-lama aparafusado à carroceria, com friso de borracha na junta; pode ser trocado sozinho.",
                    info_en="Fender bolted to the body with a rubber welt in the joint; it can be replaced on its own.")
    # welting in the joint between fender and body: it follows the inboard edge of each fender, dropped onto the body
    bead = core.circle(0.0045, 6) + [0.0, 0.0022]
    for name, pt, en in (("front", "dianteiro", "front"), ("rear", "traseiro", "rear")):
        S = shape.S[f"fender_{name}"]
        o = shape.O[f"fender_{name}"]
        Pf, _ = S.evaluate(np.array(o["alpha"]), np.array(o["seam"]))
        th, ph = shape.main.locate(Pf)
        path = np.stack([th, ph], axis=1)
        path = path[(ph > 0.02) & (th > shape.main.theta_range[0] + 0.01) & (th < shape.main.theta_range[1] - 0.01)]
        # the welt stops short of both fender tips; at the tail it runs down to where the bumper hides it
        path = path[max(len(path) // 16, 2): -max(len(path) // (36 if name == "rear" else 16), 2)]
        path = panels.simplify(shape.main, panels.resample(shape.main, path, 0.006, closed=False), 0.0004, 0.040, closed=False)
        for side, key, spt, sen in ((1.0, "left", "esquerdo", "left"), (-1.0, "right", "direito", "right")):
            obj = panels.ribbon(f"fender_welt_{name}_{key}", shape.main, path, bead, closed=False, side=side, material=M("paint"), sharp_angle=None)
            reg.add(f"fender_welt_{name}_{key}", "body", f"Friso de junta do para-lama {pt} {spt}", f"{sen.capitalize()} {en} fender welt", obj,
                    info_pt="Cordão que veda a junta entre o para-lama e a carroceria.",
                    info_en="Beading that seals the joint between fender and body.")


def _seal_profile(width, height, n=7):
    """Cross-section of a rubber seal: a low rounded bead, `width` across and `height` proud of the surface."""
    t = np.linspace(0.0, math.pi, n)
    top = np.stack([-np.cos(t) * width / 2, np.sin(t) * height], axis=1)
    return np.concatenate([top, [[width / 2, -0.004], [-width / 2, -0.004]]])


def glazing(reg, shape, door_window, quarter_opening, windshield_opening, rear_window_opening):
    main = shape.main
    glass, rubber, bright = M("glass"), M("rubber_seal"), M("aluminium")
    info = ("Vidro plano temperado preso por uma borracha de perfil com filete brilhante.",
            "Flat toughened glass held by a profiled rubber seal with a bright insert.")

    def pane(name, loop, depth, side=1.0):
        return panels.sheet(name, main, panels.simplify(main, loop, 0.0005), thickness=0.0045, hem=0.0008, side=side, material=glass,
                            depth=depth, chord=0.0009, s_max=0.060)

    def seal(name, centre, width, height, side=1.0):
        path = panels.simplify(main, panels.resample(main, centre, 0.006), 0.0003, 0.040)
        body = panels.ribbon(name, main, path, _seal_profile(width, height, 5), side=side, material=rubber, sharp_angle=None)
        insert = panels.ribbon(name + ".insert", main, path, _seal_profile(width * 0.28, height + 0.0016, 5) , side=side, material=bright, sharp_angle=None)
        return core.join(name, [body, insert])

    # windshield and rear window: the traced line is the middle of the seal
    for key, loop, pt, en in (("windshield", shape.windshield, "Para-brisa", "Windshield"), ("rear_window", shape.rear_window, "Vidro traseiro", "Rear window")):
        reg.add(key, "glass", pt, en, pane(key, shape.off(loop, -0.004), 0.005), info_pt=info[0], info_en=info[1])
        reg.add(key + "_seal", "glass", f"Borracha do {pt.lower()}", f"{en} seal", seal(key + "_seal", loop, 0.020, 0.007),
                info_pt="Borracha que prende o vidro na carroceria, sem cola.", info_en="Rubber seal that holds the glass in the body, without glue.")
    for side, key, spt, sen in ((1.0, "left", "esquerdo", "left"), (-1.0, "right", "direito", "right")):
        # rear side window, fixed
        reg.add(f"quarter_glass_{key}", "glass", f"Vidro lateral traseiro {spt}", f"{sen.capitalize()} rear side window",
                pane(f"quarter_glass_{key}", shape.off(shape.quarter_glass, 0.006), 0.005, side), info_pt=info[0], info_en=info[1])
        reg.add(f"quarter_seal_{key}", "glass", f"Borracha do vidro lateral traseiro {spt}", f"{sen.capitalize()} rear side window seal",
                seal(f"quarter_seal_{key}", shape.off(shape.quarter_glass, 0.008), 0.018, 0.006, side),
                info_pt="Borracha que prende o vidro lateral traseiro.", info_en="Rubber seal of the rear side window.")
        # door glass: the vent wing in front of the chrome post, the drop glass behind it
        vent, drop, post = _split_door_glass(shape)
        reg.add(f"door_glass_{key}", "glass", f"Vidro da porta {spt}", f"{sen.capitalize()} door window",
                pane(f"door_glass_{key}", drop, 0.009, side),
                info_pt="Vidro de descer, acionado pela manivela da porta.", info_en="Drop glass, wound down by the door crank.")
        wing = pane(f"vent_window_{key}", vent, 0.009, side)
        frame = panels.ribbon(f"vent_frame_{key}", main, panels.simplify(main, panels.resample(main, vent, 0.006), 0.0003, 0.040), core.rounded_rect(0.009, 0.010, 0.003, 2) + [0.0, -0.004],
                              side=side, material=M("chrome"), depth=0.0)
        reg.add(f"vent_window_{key}", "glass", f"Quebra-vento {spt}", f"{sen.capitalize()} vent window", core.join(f"vent_window_{key}", [wing, frame]),
                info_pt="Janelinha triangular giratória, com moldura cromada, que joga ar para dentro da cabine.",
                info_en="Pivoting triangular window in a chrome frame that scoops air into the cabin.")
        channel = panels.ribbon(f"door_channel_{key}", main, panels.simplify(main, panels.resample(main, shape.off(shape.door_glass, 0.005), 0.006), 0.0003, 0.040),
                                _seal_profile(0.011, 0.003, 5), side=side, material=rubber, sharp_angle=None)
        reg.add(f"door_window_channel_{key}", "doors", f"Canaleta do vidro da porta {spt}", f"{sen.capitalize()} door window channel", channel,
                info_pt="Canaleta de borracha e feltro em que o vidro da porta corre.", info_en="Rubber and felt channel in which the door glass slides.")


def _split_door_glass(shape):
    """Vent wing and drop glass of the door (chart loops) and the line of the chrome post between them (side view)."""
    main = shape.main
    loop = shape.off(shape.door_glass, 0.003, tol=0.0002)
    yz = shape.side(loop)
    post = np.array([(-0.268, DOOR_GLASS_BOTTOM), (-0.205, 1.300)])          # foot and head of the post
    d = post[1] - post[0]
    s = (yz[:, 0] - post[0, 0]) * d[1] - (yz[:, 1] - post[0, 1]) * d[0]      # > 0 behind the post (towards the rear)
    behind = s > 0

    def part(mask, shift):
        idx = np.where(mask)[0]
        # the points of one side are contiguous around the loop once it is rolled to start at a crossing
        start = int(np.where(mask & ~np.roll(mask, 1))[0][0])
        order = np.roll(np.arange(len(loop)), -start)[: int(mask.sum())]
        pts = yz[order]
        # close the piece along a line parallel to the post, `shift` metres to its side
        n = np.array([d[1], -d[0]]) / np.linalg.norm(d)
        a, b = pts[-1], pts[0]
        cut = [a + (post[0] + n * shift - a) * 0.0, b]
        line0 = post[0] + n * shift
        ta = np.dot(a - line0, d) / np.dot(d, d)
        tb = np.dot(b - line0, d) / np.dot(d, d)
        seg = np.array([line0 + d * t for t in np.linspace(ta, tb, 8)])
        piece = np.concatenate([pts, seg])
        return panels.outside_ccw(panels.unknot(shape.lift(piece)))

    drop = part(behind, 0.006)
    vent = part(~behind, -0.006)
    return vent, drop, post


def brightwork(reg, shape):
    """Bright mouldings: hood centre strip and the waist mouldings on front quarter, door and rear quarter."""
    main, hood_s = shape.main, shape.hood_s
    alu = M("aluminium")
    strip = _seal_profile(0.016, 0.005, 7)
    # hood centre strip, from behind the handle to the rear edge
    hood_yz = shape.side(shape.hood)
    th = np.linspace(shape.hood[:, 0].min() + math.radians(4.0), shape.hood[:, 0].max() - math.radians(0.6), 90)
    path = np.stack([th, np.zeros_like(th)], axis=1)
    obj = panels.ribbon("molding_hood", hood_s, path, strip, closed=False, material=alu, sharp_angle=None)
    reg.add("molding_hood", "trim", "Friso central do capô", "Hood centre moulding", obj,
            info_pt="Friso de alumínio polido ao longo do centro do capô.", info_en="Polished aluminium moulding along the middle of the hood.")
    waist = 0.925
    runs = {
        "front": ("dianteiro", "front", [(-1.330, 0.842), (-1.200, 0.866), (-1.000, 0.893), (-0.800, 0.912), (-0.622, waist)]),
        "door": ("da porta", "door", [(-0.578, waist), (0.312, waist)]),
        "quarter": ("traseiro", "rear", [(0.358, waist), (0.800, waist), (1.050, 0.918), (1.165, 0.905)]),
    }
    for name, (pt, en, pts) in runs.items():
        dense = core.catmull_rom(np.array(pts), 24) if len(pts) > 2 else np.linspace(pts[0], pts[1], 60)
        path = panels.resample(main, shape.lift(dense), 0.012, closed=False)
        for side, key, spt, sen in ((1.0, "left", "esquerdo", "left"), (-1.0, "right", "direito", "right")):
            obj = panels.ribbon(f"molding_{name}_{key}", main, path, strip, closed=False, side=side, material=alu, sharp_angle=None)
            group = "doors" if name == "door" else "trim"
            reg.add(f"molding_{name}_{key}", group, f"Friso lateral {pt} {spt}", f"{sen.capitalize()} {en} waist moulding", obj,
                    info_pt="Friso de alumínio polido na linha de cintura.", info_en="Polished aluminium moulding on the waist line.")


def running_boards(reg, shape):
    """Running boards between the fenders: steel board, ribbed rubber mat, bright strip on the outer edge."""
    ys = np.linspace(-0.705, 0.765, 40)
    x_out = 0.758 + 0.010 * np.cos((ys - 0.02) / 0.80 * math.pi / 2) ** 2
    width = 0.105
    ribs = []
    for k in range(9):
        u0 = -width + 0.012 + k * 0.0092
        ribs += [(u0, 0.0045), (u0 + 0.0022, 0.0075), (u0 + 0.0052, 0.0075), (u0 + 0.0074, 0.0045)]
    mat_profile = np.array([(-width, 0.0), (-width, 0.0045)] + ribs + [(-0.011, 0.0045), (-0.011, 0.0)])
    board_profile = np.array([(-width - 0.004, -0.022), (-width - 0.004, 0.0), (-0.004, 0.0), (0.0, -0.004), (0.0, -0.018), (-0.004, -0.022)])
    trim_profile = np.array([(-0.012, 0.0), (-0.012, 0.006), (-0.004, 0.0075), (0.0015, 0.004), (0.0020, -0.016), (-0.002, -0.016), (-0.002, 0.0)])
    for side, key, spt, sen in ((1.0, "left", "esquerdo", "left"), (-1.0, "right", "direito", "right")):
        path = np.stack([side * x_out, ys, np.full_like(ys, 0.296)], axis=1)
        frame = lambda prof: np.stack([prof[:, 1], side * prof[:, 0]], axis=1)       # sweep frame: (up, towards +x)
        parts = [core.sweep(f"rb_board_{key}", path, frame(board_profile), M("black_satin"), up=(0, 0, 1), fixed_up=True),
                 core.sweep(f"rb_mat_{key}", path, frame(mat_profile), M("rubber"), up=(0, 0, 1), fixed_up=True, sharp_angle=50.0),
                 core.sweep(f"rb_trim_{key}", path, frame(trim_profile), M("aluminium"), up=(0, 0, 1), fixed_up=True)]
        reg.add(f"running_board_{key}", "body", f"Estribo {spt}", f"{sen.capitalize()} running board", core.join(f"running_board_{key}", parts),
                info_pt="Estribo de aço com tapete de borracha frisado e friso brilhante, entre os dois para-lamas.",
                info_en="Steel running board with a ribbed rubber mat and a bright strip, between the two fenders.")


# ----------------------------------------------------------------------------------------------------------------------
HINGE_Z = (0.535, 0.885)    # the two outside hinges of each door, on the front shut line


def hinges(shape):
    """Outside door hinges: a pin barrel on the shut line and a leaf on the body ahead of it, two per door.
    Returns the objects (both sides), a point on the hinge line of the left door and the direction of that line."""
    main = shape.main
    y_front = float(shape.side(shape.door)[:, 0].min())
    proud = 0.0035                                           # the pins sit just outside the skin
    pins = []
    objects = []
    leaf = np.array([(0.004, -0.024), (0.022, -0.023), (0.040, -0.015), (0.050, -0.005), (0.050, 0.005), (0.040, 0.015), (0.022, 0.023), (0.004, 0.024)])
    for k, z in enumerate(HINGE_Z):
        tp = shape.lift(np.array([[y_front, z - 0.03], [y_front, z], [y_front, z + 0.03]]))
        P, N = main.evaluate(tp[:, 0], tp[:, 1])
        up = P[2] - P[0]
        up /= np.linalg.norm(up)
        n = N[1] - up * float(N[1] @ up)
        n /= np.linalg.norm(n)
        fwd = np.cross(n, up)
        fwd = fwd if fwd[1] < 0 else -fwd                    # towards the nose
        pins.append(P[1] + n * proud)
        for side in (1.0, -1.0):
            flip = np.array([side, 1.0, 1.0])
            centre = pins[-1] * flip
            barrel = core.cylinder(f"hinge_pin_{k}_{int(side)}", 0.0075, 0.058, tuple(centre), tuple(up * flip), 14, M("paint"), 0.0025)
            core.recalc_outside(barrel)
            base = [(P[1] + fwd * f + up * v - n * 0.004) * flip for f, v in leaf]
            crown = [(P[1] + fwd * (0.004 + (f - 0.004) * 0.86) + up * v * 0.84 + n * 0.0065) * flip for f, v in leaf]
            plate = core.loft(f"hinge_leaf_{k}_{int(side)}", [base, crown], M("paint"), closed_v=True, cap=True, sharp_angle=50.0)
            objects += [barrel, plate]
    axis = pins[1] - pins[0]
    axis /= np.linalg.norm(axis)
    return objects, (pins[0] + pins[1]) / 2, axis


def gutter(shape, side):
    """Drip rail: a small lip that runs up the windshield pillar, over the door and down behind the rear side window.
    It follows the two side windows at a constant distance."""
    main = shape.main
    reach = 0.066

    def arc(glass, a_from, a_to):
        yz = shape.side(panels.offset(main, glass, reach))
        c = shape.side(glass).mean(axis=0)
        ang = np.degrees(np.arctan2(yz[:, 1] - c[1], yz[:, 0] - c[0])) % 360.0
        lo, hi = a_to % 360.0, a_from % 360.0
        keep = (ang >= lo) & (ang <= hi) if lo < hi else (ang >= lo) | (ang <= hi)
        key = (hi - ang[keep]) % 360.0                    # travel from a_from down to a_to
        return yz[keep][np.argsort(key)]

    door = arc(shape.door_glass, 197.0, 38.0)             # from the foot of the windshield pillar, over the top
    quarter = arc(shape.quarter_glass, 140.0, -28.0)      # on over the rear side window and down behind it
    quarter = quarter[quarter[:, 0] > door[-1, 0] + 0.03]
    pts = np.concatenate([door, quarter])
    pts = core.resample(pts, 60)
    path = panels.resample(main, shape.lift(core.catmull_rom(pts, 4)), 0.010, closed=False)
    path = panels.simplify(main, path, 0.0003, 0.040, closed=False)
    profile = np.array([(-0.005, -0.002), (-0.005, 0.003), (-0.002, 0.0065), (0.002, 0.0070), (0.005, 0.004), (0.006, -0.002)])
    return panels.ribbon(f"gutter_{'L' if side > 0 else 'R'}", main, path, profile, closed=False, side=side, material=M("paint"), sharp_angle=None)


def louvres(shape):
    """Air intake for the engine: two banks of slots in the panel between the rear window and the engine lid."""
    main = shape.main
    slots = []
    z_top, z_bottom = 1.006, 0.958
    profile = np.array([(-0.0032, 0.0007), (0.0032, 0.0007), (0.0032, -0.0015), (-0.0032, -0.0015)])
    for bank in (1.0, -1.0):
        for k in range(12):
            x = bank * (0.050 + 0.0125 * k)
            pts = np.array([[x, 1.40, z] for z in np.linspace(z_top, z_bottom, 7)])
            # drop the points onto the body along the chart rays: only x and z are prescribed
            th = np.full(len(pts), np.radians(121.5))
            ph = np.full(len(pts), np.arctan2(x, 0.35))
            for _ in range(30):                      # Newton on (theta, phi) to match x and z
                P, _ = main.evaluate(th, ph)
                e = 1e-4
                Pt, _ = main.evaluate(th + e, ph)
                Pp, _ = main.evaluate(th, ph + e)
                J = np.stack([np.stack([(Pt[:, 0] - P[:, 0]) / e, (Pp[:, 0] - P[:, 0]) / e], axis=1),
                              np.stack([(Pt[:, 2] - P[:, 2]) / e, (Pp[:, 2] - P[:, 2]) / e], axis=1)], axis=1)
                r = np.stack([pts[:, 0] - P[:, 0], pts[:, 2] - P[:, 2]], axis=1)
                d = np.linalg.solve(J, r[..., None])[..., 0]
                th, ph = th + d[:, 0], ph + d[:, 1]
            slots.append(panels.ribbon(f"louvre_{k}_{int(bank)}", main, np.stack([th, ph], axis=1), profile, closed=False, material=M("black_matte"),
                                       sharp_angle=60.0))
    return [core.join("louvres", slots)]


def _two_sided(name, verts, faces, towards, outer, inner, gap=0.003, sharp_angle=40.0):
    """A thin wall seen from both sides: `faces` are turned to look at the point `towards` and get the material
    `outer`; a second skin `gap` metres further away from that point looks the other way and gets `inner`."""
    verts = np.asarray(verts, dtype=float)
    towards = np.asarray(towards, dtype=float)
    turned = []
    for f in faces:
        q = verts[list(f)]
        normal = np.cross(q[1] - q[0], q[2] - q[0])
        turned.append(tuple(f) if float(normal @ (towards - q.mean(axis=0))) > 0 else tuple(f[::-1]))
    away = verts - towards
    away /= np.linalg.norm(away, axis=1, keepdims=True) + 1e-12
    n = len(verts)
    obj = core.mesh_object(name, np.concatenate([verts, verts + away * gap]), turned + [tuple(i + n for i in f[::-1]) for f in turned],
                           outer, True, sharp_angle)
    obj.data.materials.append(inner)
    index = np.zeros(2 * len(turned), dtype=np.int32)
    index[len(turned):] = 1
    obj.data.polygons.foreach_set("material_index", index)
    obj.data.update()
    return obj


def wheel_houses(shape, rim):
    """Inner wheel houses: the arch cut of the shell closed towards the middle of the car. Each is a tunnel over the
    wheel with a wall on its inner side, seen from the wheel and from the cabin or the luggage bay (satin black).
    In the footwell the front ones go down to the floor pans."""
    main = shape.main
    P, _ = main.evaluate(rim[:, 0], rim[:, 1])
    out = []
    black = M("black_satin")
    for yw, x_in, front in zip((D.FRONT_AXLE_Y, D.REAR_AXLE_Y), WHEEL_HOUSE_X, (True, False)):
        on_arch = (np.abs(P[:, 1] - yw) < ARCH_R + 0.002) & (P[:, 2] > RIM_Z + 0.0015)
        arch = P[on_arch]
        arch = arch[np.argsort(arch[:, 1])]
        arch = core.resample(arch, 40)
        n = len(arch)
        # lower edge of the inner wall, from the rear end of the arch back to its front end
        if front:
            under = [(arch[-1, 1], FLOOR_Z), (D.FIREWALL_Y, FLOOR_Z), (D.FIREWALL_Y, arch[0, 2])]
        else:
            under = []
        wall_outline = np.concatenate([arch[:, 1:3], under]) if under else arch[:, 1:3]
        for side in (1.0, -1.0):
            edge = arch * [side, 1.0, 1.0]
            inner = edge.copy()
            inner[:, 0] = side * x_in
            verts = [edge, inner]
            faces = [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]                    # tunnel
            if front:                                                                       # its rear end, in the footwell
                verts.append(np.array([[side * x_in, edge[-1, 1], FLOOR_Z], [edge[-1, 0], edge[-1, 1], FLOOR_Z]]))
                faces.append((n - 1, 2 * n - 1, 2 * n, 2 * n + 1))
            wheel = (side * D.WHEEL_FRONT_X, yw, D.WHEEL_Z)
            name = f"wheel_house_{'front' if front else 'rear'}_{'L' if side > 0 else 'R'}"
            out.append(_two_sided(name, np.concatenate(verts), faces, wheel, black, black))
            wall = _plate(name + "_wall", wall_outline, "yz", x_in, 0.003, (black, black))
            if side < 0:
                core.transform(wall, scale=(-1.0, 1.0, 1.0))
            out.append(wall)
    return out


def _plate(name, outline, plane, level, thickness, materials):
    """A flat panel with a 2D outline (N, 2): plane "xz" stands across the car at y = level, plane "xy" lies at
    z = level, plane "yz" stands along the car at x = level. materials = (first face, second face): the first face
    looks to -y (forwards), to +z (up) or to +x (to the left)."""
    outline = np.asarray(outline, dtype=float)
    n = len(outline)
    edges = [(i, (i + 1) % n) for i in range(n)]
    out_v, _, out_f, _, _, _ = delaunay_2d_cdt([Vector((float(p[0]), float(p[1]))) for p in outline], edges, [], 0, 1e-7)
    pts = np.array([(v.x, v.y) for v in out_v])
    tris = np.array([f for f in out_f if len(f) == 3], dtype=int)
    tris = tris[panels.inside(pts[tris].mean(axis=1), outline)]
    h = thickness / 2

    def lift(p2, d):
        if plane == "xz":
            return np.stack([p2[:, 0], np.full(len(p2), level + d), p2[:, 1]], axis=1)
        if plane == "yz":
            return np.stack([np.full(len(p2), level + d), p2[:, 0], p2[:, 1]], axis=1)
        return np.stack([p2[:, 0], p2[:, 1], np.full(len(p2), level + d)], axis=1)

    d_first = -h if plane == "xz" else h
    out_dir = {"xz": np.array([0.0, -1.0, 0.0]), "xy": np.array([0.0, 0.0, 1.0]), "yz": np.array([1.0, 0.0, 0.0])}[plane]
    m = len(pts)
    verts = np.concatenate([lift(pts, d_first), lift(pts, -d_first), lift(outline, d_first), lift(outline, -d_first)])
    faces, index = [], []
    for t in tris:
        q = verts[t]
        t = tuple(int(i) for i in (t if float(np.cross(q[1] - q[0], q[2] - q[0]) @ out_dir) > 0 else t[::-1]))
        faces += [t, tuple(i + m for i in t[::-1])]
        index += [0, 1]
    # the edge of the panel, turned outwards
    ccw = panels.signed_area(outline) > 0
    for i in range(n):
        j = (i + 1) % n
        d = outline[j] - outline[i]
        o2 = np.array([d[1], -d[0]]) if ccw else np.array([-d[1], d[0]])
        o3 = {"xz": np.array([o2[0], 0.0, o2[1]]), "xy": np.array([o2[0], o2[1], 0.0]), "yz": np.array([0.0, o2[0], o2[1]])}[plane]
        quad = (2 * m + i, 2 * m + j, 2 * m + n + j, 2 * m + n + i)
        q = verts[list(quad)]
        faces.append(quad if float(np.cross(q[1] - q[0], q[3] - q[0]) @ o3) > 0 else quad[::-1])
        index.append(0)
    obj = core.mesh_object(name, verts, faces, materials[0], True, 30.0)
    obj.data.materials.append(materials[1])
    obj.data.polygons.foreach_set("material_index", np.array(index, dtype=np.int32))
    obj.data.update()
    return obj


def _thin(points, spacing):
    """Drop points of a polyline that are closer than `spacing` to the last one kept; both ends stay."""
    keep = [0]
    for i in range(1, len(points) - 1):
        if np.linalg.norm(points[i] - points[keep[-1]]) >= spacing:
            keep.append(i)
    return points[keep + [len(points) - 1]]


def _cut(shape, fixed, value, phi_hi=118.0, n=260):
    """Where the body surface meets a plane, from the centre line down the left side: fixed = 1 for the plane across
    the car at y = value, fixed = 2 for the level plane at z = value (front half of the car). Returns points and
    unit normals, (n, 3) each."""
    main = shape.main
    phis = np.linspace(0.0, math.radians(phi_hi), n)
    lo = np.full(n, main.theta_range[0] + 1e-4)
    hi = np.full(n, math.radians(92.0))
    for _ in range(50):
        mid = (lo + hi) / 2
        Pm, _ = main.evaluate(mid, phis)
        under = Pm[:, fixed] < value                    # both y and z grow with theta in the front half
        lo = np.where(under, mid, lo)
        hi = np.where(under, hi, mid)
    Pc, Nc = main.evaluate((lo + hi) / 2, phis)
    ok = np.abs(Pc[:, fixed] - value) < 2e-4
    return Pc[ok], Nc[ok]


def bulkhead(shape):
    """Front bulkhead between cabin and luggage bay, and the floor of the luggage bay ahead of it. Both follow the
    inside of the body and step around the wheel houses."""
    inset = 0.010                                        # the shell is 12 mm thick: the edges end inside it
    x_in = WHEEL_HOUSE_X[0] - 0.0015
    y0 = D.FIREWALL_Y
    # ---- bulkhead: the section of the body at y0, moved inwards
    Pc, Nc = _cut(shape, 1, y0)
    n2 = Nc[:, [0, 2]] / (np.linalg.norm(Nc[:, [0, 2]], axis=1, keepdims=True) + 1e-12)
    sec = Pc[:, [0, 2]] - n2 * inset
    z_house = D.WHEEL_Z + math.sqrt(ARCH_R ** 2 - (y0 - D.FRONT_AXLE_Y) ** 2) + 0.0015     # top of the wheel house at y0
    upper = sec[: int(np.argmax(sec[:, 1] < z_house))] if (sec[:, 1] < z_house).any() else sec
    upper = _thin(upper, 0.012)
    upper[0, 0] = 0.0
    x_edge = float(np.interp(z_house, sec[::-1, 1], sec[::-1, 0]))
    # above the floor of the luggage bay the bulkhead shows in body colour; under it, it is part of the underbody
    half = np.concatenate([upper, [[x_edge, z_house], [x_in, z_house], [x_in, TRUNK_FLOOR_Z]]])
    outline = np.concatenate([half, (half * [-1.0, 1.0])[:0:-1]])
    wall = _plate("front_bulkhead", outline, "xz", y0, 0.006, (M("paint_matte"), M("black_matte")))
    low = np.array([[-x_in, FLOOR_Z], [x_in, FLOOR_Z], [x_in, TRUNK_FLOOR_Z], [-x_in, TRUNK_FLOOR_Z]])
    wall_low = _plate("front_bulkhead_low", low, "xz", y0, 0.006, (M("black_satin"), M("black_matte")))
    # ---- floor of the luggage bay: the outline of the body at that height, between the wheel houses
    Pf, Nf = _cut(shape, 2, TRUNK_FLOOR_Z)
    n2 = Nf[:, [0, 1]] / (np.linalg.norm(Nf[:, [0, 1]], axis=1, keepdims=True) + 1e-12)
    plan = Pf[:, [0, 1]] - n2 * inset
    # beside the wheels the shell is cut away below the arch, and the bay reaches out to the wall of the wheel house
    reach = math.sqrt(ARCH_R ** 2 - (TRUNK_FLOOR_Z - D.WHEEL_Z) ** 2)
    y_house = D.FRONT_AXLE_Y - reach
    plan = plan[plan[:, 1] < y_house]
    plan[:, 0] = np.minimum(plan[:, 0], x_in)
    plan = _thin(plan, 0.012)
    plan[0, 0] = 0.0
    half = np.concatenate([plan, [[plan[-1, 0], y_house], [x_in, y_house], [x_in, y0 - 0.004]]])
    outline = np.concatenate([half, (half * [-1.0, 1.0])[:0:-1]])
    floor = _plate("trunk_floor", outline, "xy", TRUNK_FLOOR_Z, 0.004, (M("paint_matte"), M("black_satin")))
    return [wall, wall_low, floor]


def linings(reg, shape, openings):
    """What you see through the glass: headliner, door cards and the trim panels beside the rear seat."""
    main = shape.main
    # headliner: everything above the waist between the windshield base and the rear window base
    waist = 0.972
    ys = np.linspace(-0.585, 1.20, 140)
    left = shape.lift(np.stack([ys, np.full_like(ys, waist)], axis=1), np.radians(78.0))
    outer = np.concatenate([left, (left * [1.0, -1.0])[::-1]])
    outer = panels.simplify(main, panels.outside_ccw(panels.unknot(outer)), 0.0005, 0.06)
    grown = [panels.simplify(main, panels.offset(main, o, 0.004), 0.0005) for o in openings]
    liner = panels.skin("headliner", main, outer, grown, material=M("vinyl_ivory"), depth=0.0135, chord=0.0012, s_min=0.02, s_max=0.07, flip=True)
    reg.add("headliner", "interior", "Forro do teto", "Headliner", liner,
            info_pt="Forro de courvin claro que reveste o teto e as colunas por dentro.",
            info_en="Light leatherette lining that covers the roof and the pillars inside.")
    door_yz = shape.side(shape.door)
    y0, y1 = door_yz[:, 0].min(), door_yz[:, 0].max()
    card_yz = core.fillet_polyline(np.array([(y0 + 0.045, 0.445), (y1 - 0.045, 0.445), (y1 - 0.045, 0.950), (y0 + 0.045, 0.950)]), 0.025, 5, closed=True)
    card_loop = panels.outside_ccw(shape.lift(core.resample(card_yz, 90, closed=True)))
    quarter_yz = core.fillet_polyline(np.array([(y1 + 0.030, 0.430), (0.800, 0.430), (0.930, 0.700), (1.060, 0.962), (y1 + 0.030, 0.962)]), 0.025, 5, closed=True)
    quarter_loop = panels.outside_ccw(shape.lift(core.resample(quarter_yz, 90, closed=True)))
    strip = np.array([(-0.004, 0.0), (-0.004, 0.004), (0.004, 0.004), (0.004, 0.0)])
    for side, key, spt, sen in ((1.0, "left", "esquerda", "left"), (-1.0, "right", "direita", "right")):
        # the card stands 4 mm clear of the inner skin of the door (30 mm under the surface)
        card = panels.sheet(f"door_card_{key}", main, card_loop, thickness=0.006, hem=0.002, side=side, material=M("vinyl_black"), depth=0.034,
                            chord=0.001, s_min=0.02, s_max=0.06)
        card.data.flip_normals()                         # the visible face is the one towards the cabin
        card.data.update()
        # bright strip across the card, an armrest and the two handles (inside the cabin, so pushed further in)
        rail_yz = np.stack([np.linspace(y0 + 0.05, y1 - 0.05, 12), np.full(12, 0.80)], axis=1)
        Pr, Nr = main.evaluate(*shape.lift(rail_yz).T)
        inside = (Pr - Nr * 0.0425) * [side, 1.0, 1.0]
        rail = core.pipe(f"door_card_rail_{key}", inside, 0.004, M("aluminium"), 6)
        arm_c = (Pr[6] - Nr[6] * 0.064) * [side, 1.0, 1.0]
        arm = core.box(f"door_armrest_{key}", (0.050, 0.240, 0.035), (arm_c[0], arm_c[1], 0.700), M("vinyl_black"), 0.008)
        crank_c = (Pr[3] - Nr[3] * 0.054) * [side, 1.0, 1.0]
        crank = core.cylinder(f"door_crank_{key}", 0.014, 0.022, (crank_c[0], crank_c[1], 0.660), core.X, 14, M("chrome"), 0.003)
        knob_c = (Pr[9] - Nr[9] * 0.054) * [side, 1.0, 1.0]
        latch = core.box(f"door_latch_{key}", (0.018, 0.085, 0.016), (knob_c[0], knob_c[1], 0.845), M("chrome"), 0.005)
        reg.add(f"door_card_{key}", "doors", f"Forração da porta {spt}", f"{sen.capitalize()} door card", [card, rail, arm, crank, latch],
                info_pt="Lateral interna da porta em courvin, com descansa-braço, manivela do vidro e maçaneta interna.",
                info_en="Leatherette inner door panel with armrest, window crank and inner handle.")
        trim = panels.skin(f"quarter_trim_{key}", main, quarter_loop, side=side, material=M("vinyl_black"), depth=0.0135, chord=0.002, s_min=0.03, s_max=0.09, flip=True)
        reg.add(f"quarter_trim_{key}", "interior", f"Forração lateral traseira {spt}", f"{sen.capitalize()} rear side trim", trim,
                info_pt="Painel de courvin ao lado do banco traseiro.", info_en="Leatherette panel beside the rear seat.")


def anchors(reg, shape):
    """Where the bolted-on trim sits on the real surfaces: written into the shared datums for the trim module."""
    main, hood_s, lid_s = shape.main, shape.hood_s, shape.lid_s
    A = {}

    def on(surface, point):
        th, ph = surface.locate(np.array([point], dtype=float))
        P, N = surface.evaluate(th, ph)
        return tuple(float(v) for v in P[0]), tuple(float(v) for v in N[0])

    def side_point(y, z):
        P, N = main.evaluate(*shape.lift(np.array([[y, z]])).T)
        return tuple(float(v) for v in P[0]), tuple(float(v) for v in N[0])

    A["FRONT_INDICATOR_CENTER"], A["FRONT_INDICATOR_NORMAL"] = on(shape.S["fender_front"], D.FRONT_INDICATOR_CENTER)
    A["TAILLIGHT_CENTER"], A["TAILLIGHT_NORMAL"] = on(shape.S["fender_rear"], D.TAILLIGHT_CENTER)
    A["DOOR_HANDLE_CENTER"], A["DOOR_HANDLE_NORMAL"] = side_point(0.270, 0.872)
    A["MIRROR_BASE"], A["MIRROR_NORMAL"] = side_point(-0.552, 0.992)
    A["ANTENNA_BASE"], A["ANTENNA_NORMAL"] = side_point(-0.690, 0.985)
    left, n_l = on(main, (0.190, -0.722, 1.040))
    right, _ = on(main, (-0.190, -0.722, 1.040))
    ws = main.evaluate(shape.windshield[:, 0], shape.windshield[:, 1])[0]
    A["WINDSHIELD_HALF_WIDTH"] = float(np.abs(ws[ws[:, 2] < ws[:, 2].min() + 0.06][:, 0]).max())
    A["WIPER_PIVOTS"] = (left, right)
    A["WIPER_PIVOT_NORMAL"] = n_l
    _, A["WINDSHIELD_NORMAL"] = on(main, (0.0, -0.520, 1.220))
    A["WINDSHIELD_BASE"], _ = on(main, (0.0, -0.690, 1.040))
    A["REAR_WINDOW_BASE"], _ = on(main, (0.0, 1.435, 1.040))
    A["HOOD_HANDLE_CENTER"], A["HOOD_HANDLE_NORMAL"] = on(hood_s, (0.0, -1.730, 0.600))
    A["ENGINE_LID_HANDLE_CENTER"], A["ENGINE_LID_HANDLE_NORMAL"] = on(lid_s, (0.0, 1.930, 0.520))
    A["REAR_PLATE_CENTER"], A["REAR_PLATE_NORMAL"] = on(lid_s, (0.0, 1.870, 0.665))
    A["PLATE_LIGHT_CENTER"], A["PLATE_LIGHT_NORMAL"] = on(lid_s, (0.0, 1.800, 0.775))
    for key, value in A.items():
        setattr(D, key, value)
    try:
        import json, os
        json.dump(A, open(os.path.join(panels.DATA, "anchors.json"), "w"), indent=1)
    except OSError:
        pass
    return A
