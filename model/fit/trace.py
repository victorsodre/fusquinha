"""Step 3b of the body fit: panel outlines traced on the scan.

Each outline starts as a few control points read on an orthographic drawing of the scan (side, top, front or rear
view). The points are lifted onto the body, joined by a smooth curve and then every point of the curve slides
sideways on the surface to the middle of the nearest crease of the scan (panel gap, rolled edge or rubber seal).

    python model/fit/trace.py      -> model/data/outlines.json + check pictures
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import interpolate, ndimage
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
from fanmap import Fan  # noqa: E402
from fusca.surface import FanSurface  # noqa: E402

fit = os.environ.get("FUSCA_FIT", ".")
out = os.environ.get("FUSCA_OUT", ".")
sym = np.load(os.path.join(fit, "body_sym.npz"), allow_pickle=True)
theta, phi = sym["theta"], sym["phi"]
have = sym["have"]
rho = sym["rho"].astype(float)
fan = Fan(sym["pivot"], theta, sym["r_c"])
surfaces = {k: FanSurface(v) for k, v in json.load(open(os.path.join(HERE, "..", "data", "body_surface.json"))).items()}
S = surfaces["main"]
NT, NP = len(theta), len(phi)
dth, dph = theta[1] - theta[0], phi[1] - phi[0]
TH, PH = np.meshgrid(theta, phi, indexing="ij")

# scan skin as a filled grid of points, its normals and the crease score (how strongly the surface bends)
# holes take the radius of the nearest skin sample, so the grid stays continuous right up to every edge
_, (ni, nj) = ndimage.distance_transform_edt(~have, return_indices=True)
filled = rho[ni, nj]
Pg = fan.point(TH, PH, filled)
du, dv = np.gradient(Pg, axis=0), np.gradient(Pg, axis=1)
Ng = np.cross(dv, du)
Ng /= np.linalg.norm(Ng, axis=2, keepdims=True) + 1e-12
k = (np.gradient(Ng, axis=0) * du).sum(2) / ((du * du).sum(2) + 1e-12) + (np.gradient(Ng, axis=1) * dv).sum(2) / ((dv * dv).sum(2) + 1e-12)
score = ndimage.gaussian_filter(np.where(have, np.abs(k), 0.0), 1.6)
# fitted surface on the same grid, used to lift drawing coordinates onto the body (it also spans the openings)
inside = (TH >= S.theta_range[0]) & (TH <= S.theta_range[1]) & (PH <= S.phi_max)
Pf = np.full((NT, NP, 3), np.nan)
Nf = np.full((NT, NP, 3), np.nan)
Pf[inside], Nf[inside] = S.evaluate(TH[inside], PH[inside])


def chart_of(points):
    """(theta, phi) of the chart ray through each 3D point (x >= 0 side)."""
    p = np.asarray(points, dtype=float).reshape(-1, 3) - fan.pivot
    th = np.arctan2(p[:, 2], -p[:, 1])
    rc = np.interp(th, theta, sym["r_c"])
    return np.stack([th, np.arctan2(p[:, 0], np.hypot(p[:, 1], p[:, 2]) - rc)], axis=1)


def on_surface(tp, base="fit"):
    """Points and normals for chart coordinates: on the fitted main surface ("fit", it also spans the openings) or
    on the scanned skin itself ("scan", needed where a panel stands proud of the main surface: hood, lid, fenders)."""
    if base == "fit":
        return S.evaluate(tp[:, 0], tp[:, 1])
    i = (tp[:, 0] - theta[0]) / dth
    j = tp[:, 1] / dph
    P = np.stack([ndimage.map_coordinates(Pg[..., c], [i, j], order=1, mode="nearest") for c in range(3)], axis=1)
    N = np.stack([ndimage.map_coordinates(Ng[..., c], [i, j], order=1, mode="nearest") for c in range(3)], axis=1)
    return P, N / (np.linalg.norm(N, axis=1, keepdims=True) + 1e-12)


def sample(field, tp):
    """Bilinear lookup of a grid field at chart coordinates."""
    i = (tp[:, 0] - theta[0]) / dth
    j = tp[:, 1] / dph
    return ndimage.map_coordinates(field, [i, j], order=1, mode="nearest")


VIEWS = {  # drawing plane -> (index of horizontal coordinate, index of vertical coordinate, which samples it can see)
    "side": (1, 2, lambda N: (PH > np.radians(35)) & (PH < np.radians(132))),
    "top": (1, 0, lambda N: N[..., 2] > 0.12),
    "front": (0, 2, lambda N: (N[..., 1] < -0.08) & (TH < np.radians(92))),
    "rear": (0, 2, lambda N: (N[..., 1] > 0.08) & (TH > np.radians(100))),
}
_trees = {}


def lift(view, pts, base="fit", band=None):
    """Drawing coordinates -> chart coordinates of the nearest surface point seen in that view.
    band = (theta_lo, theta_hi) in degrees keeps the search on one stretch of the car: a front or rear drawing shows
    the hood and the windshield (or the lid and the rear window) on top of each other."""
    key = (view, base, band)
    if key not in _trees:
        a, b, sel = VIEWS[view]
        Pb, Nb, ok = (Pf, Nf, inside) if base == "fit" else (Pg, Ng, have)
        m = sel(np.nan_to_num(Nb)) & ok
        if band is not None:
            m &= (TH >= np.radians(band[0])) & (TH <= np.radians(band[1]))
        _trees[key] = (cKDTree(np.stack([Pb[m][:, a], Pb[m][:, b]], axis=1)), np.stack([TH[m], PH[m]], axis=1))
    tree, tp = _trees[key]
    _, idx = tree.query(np.asarray(pts, dtype=float))
    return tp[idx]


def curve_through(tp_ctrl, closed, spacing=0.006, base="fit"):
    """Smooth curve on the surface through lifted control points (returns chart coordinates, about `spacing` apart)."""
    P, _ = on_surface(tp_ctrl, base)
    if closed:
        P = np.concatenate([P, P[:1]])
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    u = np.concatenate([[0], np.cumsum(seg)])
    spline = interpolate.CubicSpline(u, P, bc_type="periodic" if closed else "natural")
    n = max(int(u[-1] / spacing), 8)
    dense = spline(np.linspace(0, u[-1], n, endpoint=not closed))
    return chart_of(dense)


def snap(tp, closed, reach=0.030, step=0.002, prior=0.020, smooth=9, lock=None, base="fit"):
    """Slide every curve point sideways on the surface to the strongest crease within `reach` metres.

    prior: preference for staying put (standard deviation, metres). lock: boolean array, points that must not move."""
    P, N = on_surface(tp, base)
    t = (np.roll(P, -1, axis=0) - np.roll(P, 1, axis=0)) if closed else np.gradient(P, axis=0)
    t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-12
    b = np.cross(N, t)
    offsets = np.arange(-reach, reach + 1e-9, step)
    best = np.zeros(len(tp))
    table = np.zeros((len(tp), len(offsets)))
    for q, d in enumerate(offsets):
        table[:, q] = sample(score, chart_of(P + b * d)) * np.exp(-0.5 * (d / prior) ** 2)
    # dynamic programming along the curve: strong score, small change of offset between neighbours
    cost = -table / (table.max() + 1e-12)
    jump = 1.5 * np.abs(offsets[:, None] - offsets[None, :]) / reach
    acc = cost[0].copy()
    back = np.zeros((len(tp), len(offsets)), dtype=int)
    for i in range(1, len(tp)):
        total = acc[:, None] + jump
        back[i] = np.argmin(total, axis=0)
        acc = total[back[i], np.arange(len(offsets))] + cost[i]
    path = np.zeros(len(tp), dtype=int)
    path[-1] = int(np.argmin(acc))
    for i in range(len(tp) - 1, 0, -1):
        path[i - 1] = back[i, path[i]]
    best = offsets[path]
    if smooth > 1:
        best = ndimage.uniform_filter1d(ndimage.median_filter(best, smooth, mode="wrap" if closed else "nearest"), smooth,
                                        mode="wrap" if closed else "nearest")
    if lock is not None:
        w = ndimage.gaussian_filter1d(lock.astype(float), 6, mode="wrap" if closed else "nearest")
        best = best * (1 - np.clip(w * 1.6, 0, 1))
    return chart_of(P + b[:, :] * best[:, None]), best


def resmooth(tp, closed, spacing=0.006, s=2.5e-7, base="fit"):
    P, _ = on_surface(tp, base)
    if closed:
        P = np.concatenate([P, P[:1]])
    length = np.linalg.norm(np.diff(P, axis=0), axis=1).sum()
    tck, _ = interpolate.splprep(P.T, s=s * len(P), per=closed, k=3)
    u = np.linspace(0, 1, max(int(length / spacing), 12), endpoint=not closed)
    return chart_of(np.array(interpolate.splev(u, tck)).T)


def mirrored_half(view, half):
    """Control points of a symmetric outline given for x >= 0, starting and ending on the centre line."""
    return lift(view, half)


# ----------------------------------------------------------------------------------------------------------------------
# rough traces (metres). Symmetric outlines list the left half from the centre line and back to the centre line.
TRACES = {
    # middle of the rubber seal of the windshield and of the rear window, as points in space (x, y, z): a front or
    # rear drawing cannot place their lower edge, because the cowl and the deck under them are almost level
    "windshield": dict(sym=True, closed=True, reach=0.016, prior=0.008, xyz=[(0.0, -0.355, 1.408), (0.25, -0.347, 1.402), (0.38, -0.348, 1.386),
                       (0.47, -0.377, 1.346), (0.505, -0.430, 1.280), (0.512, -0.500, 1.180), (0.508, -0.555, 1.100), (0.490, -0.592, 1.055),
                       (0.400, -0.628, 1.041), (0.200, -0.668, 1.039), (0.0, -0.690, 1.039)]),
    "rear_window": dict(sym=True, closed=True, reach=0.016, prior=0.008, xyz=[(0.0, 1.075, 1.375), (0.25, 1.080, 1.372), (0.36, 1.100, 1.355),
                        (0.435, 1.135, 1.310), (0.462, 1.220, 1.220), (0.465, 1.310, 1.120), (0.440, 1.385, 1.058), (0.360, 1.415, 1.043),
                        (0.0, 1.435, 1.038)]),
    # door shut line, side view (y, z), clockwise seen from the left side starting at the lower front corner
    "door": dict(view="side", sym=False, closed=True, base="scan", reach=0.012, prior=0.007, pts=[(-0.600, 0.400), (-0.600, 0.60), (-0.600, 0.90), (-0.598, 0.955), (-0.565, 1.03),
                 (-0.50, 1.15), (-0.43, 1.27), (-0.375, 1.352), (-0.31, 1.386), (-0.15, 1.396), (0.0, 1.398), (0.15, 1.392), (0.26, 1.380),
                 (0.315, 1.360), (0.333, 1.30), (0.335, 1.00), (0.335, 0.60), (0.335, 0.41), (0.318, 0.386), (0.0, 0.385), (-0.582, 0.386)]),
    # rear fender seam with the body, side view, front to rear (open)
    "rear_fender_seam": dict(view="side", sym=False, closed=False, base="scan", pts=[(0.725, 0.300), (0.75, 0.517), (0.833, 0.683), (0.967, 0.792),
                             (1.133, 0.850), (1.267, 0.867), (1.383, 0.842), (1.55, 0.767), (1.717, 0.617), (1.80, 0.483), (1.83, 0.40)]),
    # front fender seam, side view, from the sill forwards over the wheel and down beside the hood to the nose (open)
    "front_fender_seam": dict(view="side", sym=False, closed=False, base="scan", pts=[(-0.633, 0.380), (-0.733, 0.55), (-0.833, 0.683), (-1.0, 0.817),
                              (-1.167, 0.853), (-1.342, 0.833), (-1.50, 0.740), (-1.65, 0.600), (-1.74, 0.470)]),
}
# hood: rolled edge of the panel. Rear edge and sides from the top view (y, x), nose from the front view (x, z).
HOOD_TOP = [(-0.712, 0.0), (-0.712, 0.25), (-0.716, 0.40), (-0.742, 0.458), (-0.85, 0.482), (-1.0, 0.468), (-1.2, 0.425), (-1.4, 0.360), (-1.55, 0.290)]
HOOD_FRONT = [(0.20, 0.690), (0.15, 0.610), (0.10, 0.530), (0.06, 0.470), (0.03, 0.440), (0.0, 0.430)]
# engine lid: sides and bottom follow the scan (rear view (x, z)); its top edge is drawn under the louvre panel
LID_REAR = [(0.0, 0.935), (0.30, 0.932), (0.385, 0.915), (0.405, 0.870), (0.37, 0.780), (0.33, 0.690), (0.275, 0.600), (0.20, 0.500),
            (0.165, 0.465), (0.10, 0.455), (0.0, 0.455)]

result = {}
report = []


def finish(name, tp, closed, symmetric, snapped=True, reach=0.030, lock=None, smooth_s=2.5e-7, base="fit", prior=0.020):
    if snapped:
        tp, moved = snap(tp, closed, reach=reach, lock=lock, base=base, prior=prior)
        report.append(f"{name}: moved by median {np.median(np.abs(moved))*1000:.1f} mm, max {np.abs(moved).max()*1000:.1f} mm")
    tp = resmooth(tp, closed, s=smooth_s, base=base)
    result[name] = {"closed": bool(closed), "symmetric": bool(symmetric), "base": base, "points": np.round(tp, 6).tolist()}
    return tp


def sym_loop(tp_half):
    """Full closed loop (chart coordinates with signed phi) from a half that runs centre line -> centre line."""
    other = tp_half[::-1].copy()
    other[:, 1] *= -1
    return np.concatenate([tp_half, other[1:-1]])


for name, tr in TRACES.items():
    if tr["sym"]:
        ctrl = chart_of(np.array(tr["xyz"])) if "xyz" in tr else lift(tr["view"], tr["pts"], band=tr.get("band"))
        ctrl[0, 1] = ctrl[-1, 1] = 0.0
        # a closed curve through the points and their mirror images: it crosses the centre plane squarely
        loop = sym_loop(ctrl)
        P = S.evaluate(loop[:, 0], loop[:, 1])[0]
        P = np.concatenate([P, P[:1]])
        u = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
        dense = interpolate.CubicSpline(u, P, bc_type="periodic")(np.linspace(0, u[-1], int(u[-1] / 0.006), endpoint=False))
        half = dense[dense[:, 0] >= 0]
        half = half[np.argsort(np.arctan2(half[:, 2] - half[:, 2].mean(), half[:, 1] - half[:, 1].mean()))] if False else half
        tp = chart_of(half)
        # the half runs from one centre crossing to the other: order it along the curve
        start = int(np.argmax(np.abs(np.diff(np.concatenate([dense[-1:, 0], dense[:, 0]]) >= 0).astype(int)) * (dense[:, 0] >= 0)))
        order = np.roll(np.arange(len(dense)), -start)
        half = dense[order][: int((dense[:, 0] >= 0).sum())]
        tp = chart_of(half)
        lock = np.zeros(len(tp), dtype=bool)
        lock[: max(len(tp) // 12, 4)] = True
        lock[-max(len(tp) // 12, 4):] = True
        tp, moved = snap(tp, closed=False, reach=tr.get("reach", 0.030), prior=tr.get("prior", 0.020), lock=lock)
        report.append(f"{name}: moved by median {np.median(np.abs(moved))*1000:.1f} mm, max {np.abs(moved).max()*1000:.1f} mm")
        full = sym_loop(np.concatenate([[[tp[0, 0], 0.0]], tp, [[tp[-1, 0], 0.0]]]))
        P, _ = on_surface(np.stack([full[:, 0], np.abs(full[:, 1])], axis=1))
        P[:, 0] *= np.where(full[:, 1] < 0, -1.0, 1.0)
        P = np.concatenate([P, P[:1]])
        keep = np.concatenate([[True], np.linalg.norm(np.diff(P, axis=0), axis=1) > 1e-5])
        P = P[keep]
        tck, _ = interpolate.splprep(P.T, s=6.0e-7 * len(P), per=True, k=3)
        length = np.linalg.norm(np.diff(P, axis=0), axis=1).sum()
        dense = np.array(interpolate.splev(np.linspace(0, 1, int(length / 0.006), endpoint=False), tck)).T
        sign = np.where(dense[:, 0] < 0, -1.0, 1.0)
        tpd = chart_of(dense * np.stack([sign, np.ones_like(sign), np.ones_like(sign)], axis=1))
        tpd[:, 1] *= sign
        result[name] = {"closed": True, "symmetric": True, "base": "fit", "points": np.round(tpd, 6).tolist()}
    else:
        base = tr.get("base", "fit")
        ctrl = lift(tr["view"], tr["pts"], base)
        tp = curve_through(ctrl, closed=tr["closed"], base=base)
        finish(name, tp, tr["closed"], False, base=base, reach=tr.get("reach", 0.030), prior=tr.get("prior", 0.020))

# hood
ctrl = np.concatenate([lift("top", HOOD_TOP, "scan", band=(40.0, 74.0)), lift("front", HOOD_FRONT, "scan", band=(33.0, 56.0))])
ctrl[0, 1] = ctrl[-1, 1] = 0.0
tp = curve_through(ctrl, closed=False, base="scan")
tp, moved = snap(tp, closed=False, reach=0.035, base="scan")
report.append(f"hood: moved by median {np.median(np.abs(moved))*1000:.1f} mm, max {np.abs(moved).max()*1000:.1f} mm")
tp = resmooth(tp, False, base="scan")
tp[0, 1] = tp[-1, 1] = 0.0
result["hood"] = {"closed": True, "symmetric": True, "base": "scan", "points": np.round(sym_loop(tp), 6).tolist()}
# engine lid: the designed top edge (first three points) is not moved
ctrl = lift("rear", LID_REAR, "scan", band=(118.0, 150.0))
ctrl[0, 1] = ctrl[-1, 1] = 0.0
tp = curve_through(ctrl, closed=False, base="scan")
P, _ = on_surface(tp, "scan")
lock = P[:, 2] > 0.86
tp, moved = snap(tp, closed=False, lock=lock, base="scan")
report.append(f"lid: moved by median {np.median(np.abs(moved))*1000:.1f} mm, max {np.abs(moved).max()*1000:.1f} mm")
tp = resmooth(tp, False, base="scan")
tp[0, 1] = tp[-1, 1] = 0.0
result["lid"] = {"closed": True, "symmetric": True, "base": "scan", "points": np.round(sym_loop(tp), 6).tolist()}

# visible glass of the side windows, straight from the see-through areas of the scan (outlines.py)
raw = np.load(os.path.join(fit, "outlines_raw.npz"))
for key, name in (("door_window_glass", "door_glass"), ("quarter_window_glass", "quarter_glass")):
    tp = chart_of(raw[key])
    result[name] = {"closed": True, "symmetric": False, "base": "fit", "points": np.round(resmooth(tp, True, s=6e-7), 6).tolist()}

for _name, _item in result.items():
    _tp = np.array(_item["points"])
    _P, _ = on_surface(np.stack([_tp[:, 0], np.abs(_tp[:, 1])], axis=1), _item.get("base", "fit"))
    report.append(f"  {_name:18s} y {_P[:,1].min():+.3f}..{_P[:,1].max():+.3f}  z {_P[:,2].min():.3f}..{_P[:,2].max():.3f}  x up to {_P[:,0].max():.3f}")
path = os.path.join(HERE, "..", "data", "outlines.json")
# the fender entries are written by fender_outlines.py: keep them
if os.path.exists(path):
    for _k, _v in json.load(open(path)).items():
        if _k.startswith("fender_"):
            result[_k] = _v
json.dump(result, open(path, "w"))
print("\n".join(report))
print("written", os.path.normpath(path), "->", ", ".join(result))

# ----------------------------------------------------------------------------------------------------------------------
# check pictures over the curvature views
DRAW = {"lado": (1, 2, (-1.9, 2.05), (0.2, 1.55)), "topo": (1, 0, (-1.9, 2.05), (0.0, 0.8)), "frente": (0, 2, (0.0, 0.8), (0.25, 1.55)),
        "traseira": (0, 2, (0.0, 0.8), (0.25, 1.55))}
PX = 600
vistas = os.path.join(os.path.dirname(out), "vistas")
for vname, (a, b, ra, rb) in DRAW.items():
    src = os.path.join(vistas, f"vista-{vname}.png")
    if not os.path.exists(src):
        continue
    img = Image.open(src).convert("RGB")
    dr = ImageDraw.Draw(img)
    for name, item in result.items():
        if "points" not in item:
            continue
        tp = np.array(item["points"])
        P, _ = on_surface(np.stack([tp[:, 0], np.abs(tp[:, 1])], axis=1), item.get("base", "fit"))
        if (vname == "frente" and P[:, 1].mean() > 0.2) or (vname == "traseira" and P[:, 1].mean() < 0.2):
            continue
        pts = [((q[a] - ra[0]) * PX, (rb[1] - q[b]) * PX) for q in P]
        dr.line(pts + (pts[:1] if item["closed"] else []), fill=(0, 150, 0), width=2)
    img.save(os.path.join(out, f"tracado-{vname}.png"))
