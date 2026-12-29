"""Step 2 of the body fit: one smooth spline surface over the scanned skin (P-spline, robust to trims and gaps).

    python model/fit/fit_body.py            (needs FUSCA_FIT/body_sym.npz from sample_scan.py + crease_map.py)

Writes model/data/body_surface.json and pictures of the residual (scan minus fit).
"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import sparse
from scipy.sparse.linalg import spsolve

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
from fanmap import Fan, inside_polygon  # noqa: E402
from fusca.surface import FanSurface, _basis, clamped_knots  # noqa: E402

fit = os.environ.get("FUSCA_FIT", ".")
out = os.environ.get("FUSCA_OUT", ".")
d = np.load(os.path.join(fit, "body_sym.npz"), allow_pickle=True)
rho, have, theta, phi = d["rho"].astype(float), d["have"].copy(), d["theta"], d["phi"]
fan = Fan(d["pivot"], theta, d["r_c"])
TH, PH = np.meshgrid(theta, phi, indexing="ij")
P = fan.point(TH, PH, np.nan_to_num(rho, nan=1.0))
Y, Z, X = P[..., 1], P[..., 2], P[..., 0]

# ---- regions (masks on the sampling grid)
label = d["label"]
names = [str(n) for n in d["names"]]
from scipy import ndimage  # noqa: E402

# Only smooth skin goes into the fit. Creases, trims, gutters, seals and gaps (mean curvature beyond what sheet
# metal panels have) are dropped together with a margin around them and around every opening: the frames next
# to a window step inwards to seat the glass, and would drag the surface in with them.
_filled = np.where(have, rho, ndimage.median_filter(np.nan_to_num(rho, nan=1.0), 5))
_P = fan.point(TH, PH, _filled)
_du, _dv = np.gradient(_P, axis=0), np.gradient(_P, axis=1)
_n = np.cross(_du, _dv)
_n /= np.linalg.norm(_n, axis=2, keepdims=True) + 1e-12
_k = (np.gradient(_n, axis=0) * _du).sum(2) / ((_du * _du).sum(2) + 1e-12) + (np.gradient(_n, axis=1) * _dv).sum(2) / ((_dv * _dv).sum(2) + 1e-12)
curv = np.abs(ndimage.gaussian_filter(_k, 0.8))
HCUT = float(os.environ.get("HCUT", 25.0))
feature = ndimage.binary_dilation((curv > HCUT) & have, structure=np.ones((9, 9)))
opening = ndimage.binary_dilation(~have, structure=np.ones((int(os.environ.get("EDGE_TH", 19)), int(os.environ.get("EDGE_PH", 19)))))
smooth = have & ~feature & ~opening
print(f"smooth skin: {smooth.sum()} of {have.sum()} samples", flush=True)
have_all = have.copy()
have = smooth

# rear fender (part of the same scanned object): everything under its seam with the body, seen from the side
SEAM_REAR = np.array([(0.700, 0.20), (0.712, 0.283), (0.737, 0.520), (0.818, 0.693), (0.955, 0.807), (1.130, 0.867), (1.267, 0.884),
                      (1.390, 0.860), (1.560, 0.785), (1.730, 0.633), (1.815, 0.497), (1.850, 0.380), (1.930, 0.20)])
rear_fender = inside_polygon(Y, Z, SEAM_REAR) & (PH > np.radians(50))
low = (Z < 0.345) & (PH > np.radians(60)) & (np.abs(Y) < 1.0)                 # running board and under the sill
# hood: inside its traced edge when the outlines exist (second pass), else the scan label (first pass, which also
# takes in the strips of body beside the hood)
_outlines = os.path.join(HERE, "..", "data", "outlines.json")
if os.path.exists(_outlines):
    _o = json.load(open(_outlines))
    hood_poly = np.array(_o["hood"]["points"])
    hood_lab = inside_polygon(TH, PH, hood_poly)
    seam = np.array(_o["rear_fender_seam"]["points"])
    rear_poly = np.concatenate([seam, [[seam[-1, 0] + 0.03, np.radians(150)], [seam[0, 0] - 0.01, np.radians(150)]]])
    rear_fender = rear_fender | inside_polygon(TH, PH, rear_poly)
    print("masks from traced outlines", flush=True)
else:
    hood_lab = label == names.index("hood_front")
hood_in = hood_lab
hood_out = ndimage.binary_dilation(hood_lab, iterations=4)
# engine lid, traced on the rear view (half outline, x >= 0): top edge under the rear window, sides, bottom
LID = np.array([(0.0, 1.045), (0.36, 1.040), (0.430, 1.020), (0.440, 0.970), (0.405, 0.880), (0.370, 0.780), (0.330, 0.690),
                (0.275, 0.600), (0.200, 0.500), (0.165, 0.465), (0.0, 0.455)])


def lid_mask(grow):
    c = np.array([0.0, 0.78])
    poly = c + (LID - c) * (1.0 + grow / np.maximum(np.linalg.norm(LID - c, axis=1, keepdims=True), 1e-6))
    poly = np.concatenate([poly, poly[::-1] * [-1, 1]])
    return inside_polygon(np.abs(X), Z, poly) & (TH > np.radians(116)) & (PH < np.radians(75))


def fit_surface(tag, mask, th_range, phi_max, n_th, n_ph, lam_th, lam_ph, tukey=0.004, under=(), extra=None):
    """under: [(mask, shift, weight)] extra samples taken from panels that lie over this surface (hood, engine lid),
    moved inwards by `shift` metres: they keep the surface just beneath those panels where it has no data of its own.
    extra: (theta, phi, rho, weight) arrays of designed samples (the rear apron, which the reference does not show)."""
    th_a, th_b = np.radians(th_range[0]), np.radians(th_range[1])
    phi_max = np.radians(phi_max)
    kt = clamped_knots(th_a, th_b, n_th)
    n_unf = 2 * n_ph - 1
    kp = clamped_knots(-phi_max, phi_max, n_unf)
    fold = np.zeros((n_unf, n_ph))
    for j in range(n_unf):
        fold[j, min(j, n_unf - 1 - j)] = 1.0
    m = mask & have & (TH >= th_a) & (TH <= th_b) & (PH <= phi_max)
    th_s, ph_s, r_s = TH[m], PH[m], rho[m]
    base_w = np.ones(len(r_s))
    for extra_mask, shift, weight in under:
        e = extra_mask & have & ~m & (TH >= th_a) & (TH <= th_b) & (PH <= phi_max)
        th_s, ph_s, r_s = np.concatenate([th_s, TH[e]]), np.concatenate([ph_s, PH[e]]), np.concatenate([r_s, rho[e] - shift])
        base_w = np.concatenate([base_w, np.full(int(e.sum()), weight)])
    if extra is not None:
        e_th, e_ph, e_r, e_w = extra
        k = (e_th >= th_a) & (e_th <= th_b) & (e_ph <= phi_max)
        th_s, ph_s, r_s = np.concatenate([th_s, e_th[k]]), np.concatenate([ph_s, e_ph[k]]), np.concatenate([r_s, e_r[k]])
        base_w = np.concatenate([base_w, e_w[k]])
    n_real = int(m.sum())
    Bt = _basis(th_s, kt)
    Bp = _basis(ph_s, kp) @ fold
    order_t = np.argsort(-Bt, axis=1)[:, :4]
    order_p = np.argsort(-Bp, axis=1)[:, :8]
    vt = np.take_along_axis(Bt, order_t, axis=1)
    vp = np.take_along_axis(Bp, order_p, axis=1)
    col = (order_t[:, :, None] * n_ph + order_p[:, None, :]).reshape(len(r_s), -1)
    val = (vt[:, :, None] * vp[:, None, :]).reshape(len(r_s), -1)
    row = np.repeat(np.arange(len(r_s)), col.shape[1])
    A = sparse.csr_matrix((val.ravel(), (row, col.ravel())), shape=(len(r_s), n_th * n_ph))

    def diff3(n):
        # third differences: the penalty leaves constant curvature free, so the surface keeps its arc across the
        # window openings and other gaps instead of flattening (fair in the sense of least variation of curvature)
        return sparse.diags([-np.ones(n - 3), 3 * np.ones(n - 3), -3 * np.ones(n - 3), np.ones(n - 3)], [0, 1, 2, 3], shape=(n - 3, n))

    def diff2(n):
        return sparse.diags([np.ones(n - 2), -2 * np.ones(n - 2), np.ones(n - 2)], [0, 1, 2], shape=(n - 2, n))

    F = sparse.csr_matrix(fold)
    D3_t, D3_p = sparse.kron(diff3(n_th), sparse.eye(n_ph)), sparse.kron(sparse.eye(n_th), diff3(n_unf) @ F)
    D2_t, D2_p = sparse.kron(diff2(n_th), sparse.eye(n_ph)), sparse.kron(sparse.eye(n_th), diff2(n_unf) @ F)
    # penalties per radian so that lambda does not depend on the number of coefficients. The curvature-variation
    # term rules below the scale REACH (radians): gaps keep their arc; beyond it the bending term stops the
    # surface from running away where there is no data at all.
    ht, hp = (th_b - th_a) / (n_th - 3), 2 * phi_max / (n_unf - 3)
    scale = len(r_s) / (n_th * n_ph)
    Pm = scale * (lam_th * (K3 * D3_t.T @ D3_t / ht ** 6 + D2_t.T @ D2_t / (ht ** 4 * REACH ** 2))
                  + lam_ph * (K3 * D3_p.T @ D3_p / hp ** 6 + D2_p.T @ D2_p / (hp ** 4 * REACH ** 2))) + 1e-9 * sparse.eye(n_th * n_ph)
    w = base_w.copy()
    for it_ in range(10):
        c = spsolve((A.T @ A.multiply(w[:, None]).tocsr() + Pm).tocsc(), A.T @ (w * r_s))
        res = r_s - A @ c
        u = np.clip(res / (tukey if it_ >= 2 else 0.02), -1, 1)
        w = (1 - u ** 2) ** 2 * base_w
    kept = (w > 0.5)[:n_real]
    res_real = res[:n_real]
    print(f"{tag}: {n_real} samples (+{len(r_s) - n_real} from panels above), {n_th}x{n_ph} coefficients; kept {kept.mean()*100:.0f} %; residual on kept skin rms "
          f"{np.sqrt((res_real[kept]**2).mean())*1000:.2f} mm, p95 {np.percentile(np.abs(res_real[kept]), 95)*1000:.2f} mm", flush=True)
    a_, b_ = float(theta[0]), float(theta[-1])
    rc_coef = np.polynomial.chebyshev.chebfit((2 * theta - a_ - b_) / (b_ - a_), d["r_c"], 24)
    data = {"pivot": [float(v) for v in d["pivot"]], "theta_range": [th_a, th_b], "phi_max": phi_max, "rc_chebyshev": rc_coef.tolist(),
            "rc_domain": [a_, b_], "knots_theta": kt.tolist(), "knots_phi": kp.tolist(), "coef": (c.reshape(n_th, n_ph) @ fold.T).tolist()}
    # residual picture (scan minus fit, +-6 mm) over the region of this surface
    S = FanSurface(data)
    mm = np.isfinite(rho) & have_all & (TH >= th_a) & (TH <= th_b) & (PH <= phi_max)
    full = np.zeros(rho.shape)
    full[mm] = rho[mm] - S.rho(TH[mm], PH[mm])
    v = np.clip(full / 0.006, -1, 1)
    rgb = np.stack([np.clip(1 + np.minimum(v, 0), 0, 1), 1 - np.abs(v), np.clip(1 - np.maximum(v, 0), 0, 1)], axis=2)
    rgb = (rgb * 240).astype(np.uint8)
    rgb[~mm] = (40, 40, 60)
    rgb[mm & ~m] = (rgb[mm & ~m] * 0.5).astype(np.uint8)
    Image.fromarray(rgb.transpose(1, 0, 2)).resize((len(theta), len(phi) * 2), Image.BICUBIC).save(os.path.join(out, f"residuo-{tag.split(',')[0]}.png"))
    return data


def design_apron(first):
    """Rear apron, the panel under the engine lid. The reference hides it behind the bumper and what it has there is
    not a panel, so the apron is drawn: it leaves the fitted body at z = APRON_TOP with the position and the slope the
    body has there, turns upright about 17 cm further down and tucks under a little, as on the car.
    Returns samples of that surface in the fan chart: (theta, phi, rho, weight)."""
    top, turn = APRON_TOP, 0.17
    xs = np.linspace(0.0, 0.33, 34)
    lo, hi = np.radians(138.0), np.radians(149.0)

    def section(z):
        th, ph = first.locate_xz(xs, np.full(len(xs), z), lo, hi, np.radians(89.0))
        P, _ = first.evaluate(th, ph)
        assert np.abs(P[:, 0] - xs).max() < 1e-4 and np.abs(P[:, 2] - z).max() < 1e-4, "apron section not found"
        return P[:, 1]

    y0, y1 = section(top), section(top + 0.03)
    # Under the lid the first pass runs 9 mm below the lid; the apron shows below the lid edge and belongs a few
    # millimetres below the lid surface, level with the strips of body beside the lid. One smooth plan curve (an
    # even polynomial) does it: it follows the two strips closely, because they are in sight and the apron must
    # leave them without a step, and the lifted middle loosely, because the lid hides the body there. The ramp the
    # first pass has at the lid edge is left out.
    lift = 0.005 / 0.93
    middle, strip_ = xs < 0.150, xs > 0.235
    use = middle | strip_
    yt = np.where(middle, y0 + lift, y0)
    w = np.where(strip_, 1.0, 0.12)[use]
    A = np.stack([np.ones_like(xs), xs ** 2, xs ** 4, xs ** 6], axis=1)
    cy = np.linalg.lstsq(A[use] * w[:, None], yt[use] * w, rcond=None)[0]
    cs = np.linalg.lstsq(A[use][:, :2] * w[:, None], ((y0 - y1) / 0.03)[use] * w, rcond=None)[0]
    res = A @ cy - yt
    X_END = float(xs[-1])
    end = np.array([1.0, X_END ** 2, X_END ** 4, X_END ** 6])
    d_end = float(np.array([0.0, 2 * X_END, 4 * X_END ** 3, 6 * X_END ** 5]) @ cy)
    print(f"apron: at z = {top:.2f} the tail is at y = {cy[0]:.3f} on the centre line and {end @ cy:.3f} at x = {X_END}; it leans "
          f"{np.degrees(np.arctan(cs[0])):.1f} deg in the middle and {np.degrees(np.arctan(end[:2] @ cs)):.1f} deg at x = {X_END}; plan curve to the "
          f"body beside the lid: rms {np.sqrt((res[strip_] ** 2).mean()) * 1000:.2f} mm, worst {np.abs(res[strip_]).max() * 1000:.2f} mm; under the lid "
          f"it runs {(-res[middle].max() + lift) * 930:.1f} to {(-res[middle].min() + lift) * 930:.1f} mm above the first pass (9 = lid surface)", flush=True)

    def y_apron(x, z):
        h = np.maximum(top - z, 0.0)
        ax = np.abs(x)
        xc = np.minimum(ax, X_END)                      # past the fender edge the plan curve runs on straight
        x2 = xc ** 2
        return cy[0] + cy[1] * x2 + cy[2] * x2 ** 2 + cy[3] * x2 ** 3 + d_end * (ax - xc) + (cs[0] + cs[1] * x2) * (h - h ** 2 / (2 * turn))

    zone = (TH > np.radians(139.0)) & (PH < np.radians(125.0))
    th, ph = TH[zone], PH[zone]
    rc = first._rc(th)
    er = np.stack([np.zeros_like(th), -np.cos(th), np.sin(th)], axis=1)
    dirs = er * np.cos(ph)[:, None] + np.array([1.0, 0.0, 0.0]) * np.sin(ph)[:, None]
    C = np.array([0.0, first.pivot[1], first.pivot[2]]) + rc[:, None] * er
    r = first.rho(th, ph)

    def miss(r_):
        Q = C + r_[:, None] * dirs
        return Q[:, 1] - y_apron(Q[:, 0], Q[:, 2])

    for _ in range(40):
        f = miss(r)
        slope = (miss(r + 1e-5) - f) / 1e-5
        r = r - np.clip(f / np.where(np.abs(slope) > 1e-6, slope, 1e-6), -0.05, 0.05)
    Q = C + r[:, None] * dirs
    ok = (np.abs(miss(r)) < 1e-6) & (r > 0.02) & (Q[:, 2] < top - 0.03) & (Q[:, 2] > 0.10) & (np.abs(Q[:, 0]) < 0.37)
    print(f"apron: {int(ok.sum())} designed samples, z {Q[ok, 2].min():.3f}..{Q[ok, 2].max():.3f}, y {Q[ok, 1].min():.3f}..{Q[ok, 1].max():.3f}", flush=True)
    return th[ok], ph[ok], r[ok], np.ones(int(ok.sum()))


APRON_TOP = 0.50
L = float(os.environ.get("LAM", 2.0e-9))
REACH = float(os.environ.get("REACH", 1.0))
K3 = float(os.environ.get("K3", 0.0))                      # weight of the curvature-variation term (0 = plain bending energy)
strip = np.abs(X) < 0.030                                  # chrome strip down the middle of the hood
# rear apron: nothing of the reference is used under z = APRON_TOP at the tail (see design_apron)
apron_zone = (TH > np.radians(138.0)) & (Z < APRON_TOP)
main_mask = ~rear_fender & ~low & ~hood_out & ~lid_mask(0.025) & ~apron_zone
# panels above: only their calm middle. Near the hood tip the real front apron takes over, and the louvres above
# the lid are left to bridge smoothly
main_under = [(hood_in & ~strip & (Z > 0.50), 0.011, 0.15), (lid_mask(-0.02) & (Z < 0.93), 0.009, 0.15)]
main_first = FanSurface(fit_surface("main, first pass", main_mask, (33.0, 152.0), 140.0, 71, 32, L, L, under=main_under))
surfaces = {
    "main": fit_surface("main", main_mask, (33.0, 152.0), 140.0, 71, 32, L, L, under=main_under, extra=design_apron(main_first)),
    "hood": fit_surface("hood", hood_in & ~strip, (33.0, 72.0), 75.0, 26, 16, L, L),
    "lid": fit_surface("lid", lid_mask(-0.02) & (Z < 0.95), (116.0, 150.0), 75.0, 22, 14, L, L),
}
path = os.path.join(HERE, "..", "data", "body_surface.json")
json.dump(surfaces, open(path, "w"))
print("written", os.path.normpath(path))
