"""Step 3 of the body fit: panel and window outlines, read from the scan and drawn on the fitted surface.

Windows are the see-through areas of the scan; the hood and the front fender come from the scan's own part labels;
door, engine lid and rear fender seams start from a rough trace and snap to the crease of the scan.
Everything is stored as smooth polylines in the (theta, phi) chart of the body surface, left half of the car.

    python model/fit/outlines.py      -> model/data/outlines.json + check pictures
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import interpolate, ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
from fanmap import Fan  # noqa: E402
from fusca.surface import FanSurface  # noqa: E402

fit = os.environ.get("FUSCA_FIT", ".")
out = os.environ.get("FUSCA_OUT", ".")
maps = np.load(os.path.join(fit, "body_maps.npz"), allow_pickle=True)
sym = np.load(os.path.join(fit, "body_sym.npz"), allow_pickle=True)
theta, phi = maps["theta"], maps["phi"]
names = [str(n) for n in maps["names"]]
is_body = maps["is_body"]
label = maps["label"][0]
facing = maps["facing"][0]
rho_l = maps["rho"][0].astype(float)
have = sym["have"]
rho = sym["rho"].astype(float)
fan = Fan(maps["pivot"], theta, maps["r_c"])
surfaces = {k: FanSurface(v) for k, v in json.load(open(os.path.join(HERE, "..", "data", "body_surface.json"))).items()}
S = surfaces["main"]
NT, NP = len(theta), len(phi)
dth, dph = theta[1] - theta[0], phi[1] - phi[0]
TH, PH = np.meshgrid(theta, phi, indexing="ij")
deg = np.degrees


def idx(th_deg, ph_deg):
    return int(round((np.radians(th_deg) - theta[0]) / dth)), int(round(np.radians(ph_deg) / dph))


def to_chart(ij):
    ij = np.asarray(ij, dtype=float)
    return np.stack([theta[0] + ij[:, 0] * dth, ij[:, 1] * dph], axis=1)


# ----------------------------------------------------------------------------------------------------------------------
def marching_squares(field, level=0.5):
    """Iso-lines of a 2D field as polylines in fractional index coordinates (list of (N, 2) arrays, closed when the
    first point equals the last)."""
    f = np.asarray(field, dtype=float) - level
    n, m = f.shape
    segs = {}

    def cross(a, b, pa, pb):
        t = a / (a - b) if a != b else 0.5
        return (pa[0] + t * (pb[0] - pa[0]), pa[1] + t * (pb[1] - pa[1]))

    inside = f > 0
    code = inside[:-1, :-1] * 1 + inside[1:, :-1] * 2 + inside[1:, 1:] * 4 + inside[:-1, 1:] * 8
    cells = np.argwhere((code > 0) & (code < 15))
    table = {1: [(3, 0)], 2: [(0, 1)], 3: [(3, 1)], 4: [(1, 2)], 5: [(3, 0), (1, 2)], 6: [(0, 2)], 7: [(3, 2)],
             8: [(2, 3)], 9: [(2, 0)], 10: [(0, 1), (2, 3)], 11: [(2, 1)], 12: [(1, 3)], 13: [(1, 0)], 14: [(0, 3)]}
    edges = []
    for i, j in cells:
        c = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
        v = [f[p] for p in c]
        pts = {0: cross(v[0], v[1], c[0], c[1]), 1: cross(v[1], v[2], c[1], c[2]), 2: cross(v[2], v[3], c[2], c[3]), 3: cross(v[3], v[0], c[3], c[0])}
        for a, b in table[int(code[i, j])]:
            edges.append((pts[a], pts[b]))
    # link segments
    key = lambda p: (round(p[0] * 4096), round(p[1] * 4096))
    nxt = {}
    for a, b in edges:
        nxt.setdefault(key(a), []).append((a, b))
        nxt.setdefault(key(b), []).append((b, a))
    used = set()
    lines = []
    for a, b in edges:
        if (key(a), key(b)) in used or (key(b), key(a)) in used:
            continue
        line = [a, b]
        used.add((key(a), key(b)))
        for direction in (1, -1):
            while True:
                tip = line[-1] if direction == 1 else line[0]
                prev = line[-2] if direction == 1 else line[1]
                cand = [q for p, q in nxt.get(key(tip), []) if key(q) != key(prev) and (key(tip), key(q)) not in used and (key(q), key(tip)) not in used]
                if not cand:
                    break
                q = cand[0]
                used.add((key(tip), key(q)))
                if direction == 1:
                    line.append(q)
                else:
                    line.insert(0, q)
                if key(line[0]) == key(line[-1]):
                    break
            if key(line[0]) == key(line[-1]):
                break
        lines.append(np.array(line))
    return sorted(lines, key=len, reverse=True)


def smooth_closed(points3d, spacing=0.008, smooth=1.5e-6, closed=True):
    """Periodic smoothing spline through 3D points, resampled at a constant spacing."""
    p = np.asarray(points3d, dtype=float)
    if closed and np.allclose(p[0], p[-1]):
        p = p[:-1]
    keep = np.concatenate([[True], np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-6])
    p = p[keep]
    if closed:
        p = np.concatenate([p, p[:1]])
    length = np.linalg.norm(np.diff(p, axis=0), axis=1).sum()
    tck, _ = interpolate.splprep(p.T, s=smooth * len(p), per=closed, k=3)
    u = np.linspace(0, 1, max(int(length / spacing), 12), endpoint=not closed)
    return np.array(interpolate.splev(u, tck)).T


def chart_to_3d(tp, surface=S, side=1.0):
    P, _ = surface.evaluate(tp[:, 0], tp[:, 1], side)
    return P


def to_surface(points3d, surface=S):
    """Drop 3D points onto the surface along the rays of the chart: returns (theta, phi)."""
    th, ph = surface.locate(points3d)
    return np.stack([th, ph], axis=1)


def offset_on_surface(tp, distance, surface=S, closed=True):
    """Move a curve sideways on the surface by `distance` metres (positive = to the left of the travel direction,
    seen from outside)."""
    P, N = surface.evaluate(tp[:, 0], tp[:, 1])
    t = (np.roll(P, -1, axis=0) - np.roll(P, 1, axis=0)) if closed else np.gradient(P, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-12
    b = np.cross(N, t)
    return to_surface(P + b * distance, surface)


# ----------------------------------------------------------------------------------------------------------------------
# 1. windows: connected see-through areas of the left side
COVER = [i for i, n in enumerate(names) if n.startswith(("fender", "wheel", "bumper", "headlight", "taillight", "indicator"))]
# skin = a body hit that lies on the fitted surface (rays through a window meet the dashboard or the seats instead)
_gap = np.full(rho_l.shape, np.inf)
for _s in surfaces.values():
    _in = (TH >= _s.theta_range[0]) & (TH <= _s.theta_range[1]) & (PH <= _s.phi_max) & np.isfinite(rho_l)
    _gap[_in] = np.minimum(_gap[_in], np.abs(rho_l[_in] - _s.rho(TH[_in], PH[_in])))
skin_l = np.isfinite(rho_l) & (label >= 0) & is_body[np.clip(label, 0, None)] & (facing > 0.2) & (_gap < 0.03)


def mirror_loop(mask):
    """Close a half mask (phi >= 0) into a full one across the centre line."""
    full = np.concatenate([mask[:, :0:-1], mask], axis=1)
    full = ndimage.binary_closing(full, structure=np.ones((1, 15)))
    return ndimage.binary_fill_holes(full)


covered = np.isin(label, COVER)
see = ~skin_l & ~covered
see = ndimage.binary_opening(see, structure=np.ones((3, 3)))
comp, ncomp = ndimage.label(see)
outlines = {}
SEEDS = {"windshield": (75.0, 20.0), "rear_window": (117.5, 15.0), "door_window": (90.0, 60.0), "quarter_window": (107.0, 62.0)}
for name, seed in SEEDS.items():
    i, j = idx(*seed)
    c = comp[i, j]
    if c == 0:
        print("WINDOW NOT FOUND", name, seed)
        continue
    mask = ndimage.binary_fill_holes(comp == c)
    mask = ndimage.binary_closing(mask, structure=np.ones((5, 5)))
    if name in ("windshield", "rear_window"):
        mask = mirror_loop(mask)
        lines = marching_squares(ndimage.gaussian_filter(mask.astype(float), 1.2))
        ij = lines[0] - [0, NP - 1]
    else:
        lines = marching_squares(ndimage.gaussian_filter(np.pad(mask, 2).astype(float), 1.2))
        ij = lines[0] - 2
    tp = to_chart(ij)
    P = chart_to_3d(np.stack([tp[:, 0], np.abs(tp[:, 1])], axis=1))
    P[:, 0] *= np.sign(tp[:, 1] + 1e-12)
    Ps = smooth_closed(P, 0.006, 4e-7)
    outlines[name + "_glass"] = Ps                                       # edge of the visible glass, 3D
    print(f"{name}: visible glass outline {len(Ps)} pts, x {Ps[:,0].min():+.3f}..{Ps[:,0].max():+.3f} y {Ps[:,1].min():+.3f}..{Ps[:,1].max():+.3f} z {Ps[:,2].min():.3f}..{Ps[:,2].max():.3f}")

# 2. hood: the scan's own label (both the panel and its chrome strip)
hood = label == names.index("hood_front")
hood = ndimage.binary_closing(hood, structure=np.ones((7, 7)))
hood = mirror_loop(hood)
lines = marching_squares(ndimage.gaussian_filter(hood.astype(float), 1.5))
ij = lines[0] - [0, NP - 1]
tp = to_chart(ij)
P = chart_to_3d(np.stack([tp[:, 0], np.abs(tp[:, 1])], axis=1), surfaces["hood"])
P[:, 0] *= np.sign(tp[:, 1] + 1e-12)
outlines["hood_edge"] = smooth_closed(P, 0.008, 1.5e-6)
h = outlines["hood_edge"]
print(f"hood: edge {len(h)} pts, half width {h[:,0].max():.3f}, y {h[:,1].min():+.3f}..{h[:,1].max():+.3f}, z {h[:,2].min():.3f}..{h[:,2].max():.3f}")

# 3. front fender seam: border between the body skin and what the fender (with wheel, lamp...) hides
cover_front = covered & (TH < np.radians(80))
cover_front = ndimage.binary_closing(cover_front, structure=np.ones((9, 9)))
cover_front = ndimage.binary_fill_holes(cover_front)
lines = marching_squares(ndimage.gaussian_filter(np.pad(cover_front, 2).astype(float), 1.5))
tp = to_chart(lines[0] - 2)
outlines["front_cover"] = chart_to_3d(tp)
cover_rear = covered & (TH > np.radians(100))
cover_rear = ndimage.binary_fill_holes(ndimage.binary_closing(cover_rear, structure=np.ones((9, 9))))
lines = marching_squares(ndimage.gaussian_filter(np.pad(cover_rear, 2).astype(float), 1.5))
outlines["rear_cover"] = chart_to_3d(to_chart(lines[0] - 2))

np.savez_compressed(os.path.join(fit, "outlines_raw.npz"), **outlines)

# ----------------------------------------------------------------------------------------------------------------------
# check pictures: the outlines over the curvature views
VIEW = {"lado": (1, 2, (-1.9, 2.05), (0.2, 1.55)), "topo": (1, 0, (-1.9, 2.05), (0.0, 0.8)), "frente": (0, 2, (0.0, 0.8), (0.25, 1.55)),
        "traseira": (0, 2, (0.0, 0.8), (0.25, 1.55))}
PX = 600
COLORS = {"windshield_glass": (0, 170, 0), "rear_window_glass": (0, 170, 0), "door_window_glass": (0, 170, 0), "vent_window_glass": (0, 170, 0),
          "quarter_window_glass": (0, 170, 0), "hood_edge": (230, 120, 0), "front_cover": (150, 0, 200), "rear_cover": (150, 0, 200)}
vistas = os.path.join(os.path.dirname(out), "vistas")
for vname, (a, b, ra, rb) in VIEW.items():
    path = os.path.join(vistas, f"vista-{vname}.png")
    if not os.path.exists(path):
        continue
    img = Image.open(path).convert("RGB")
    dr = ImageDraw.Draw(img)
    for name, P in outlines.items():
        if vname == "frente" and P[:, 1].mean() > 0.3 or vname == "traseira" and P[:, 1].mean() < 0.3:
            continue
        Q = P.copy()
        Q[:, 0] = np.abs(Q[:, 0])
        pts = [((q[a] - ra[0]) * PX, (rb[1] - q[b]) * PX) for q in Q]
        dr.line(pts + pts[:1], fill=COLORS.get(name, (0, 0, 0)), width=2)
    img.save(os.path.join(out, f"contornos-{vname}.png"))
print("outlines:", ", ".join(outlines))
