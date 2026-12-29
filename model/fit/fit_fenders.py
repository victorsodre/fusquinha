"""Smooth spline surfaces of the front and rear fenders (same method as fit_body.py, in the wheel-axle fan).

    python model/fit/fit_fenders.py     -> adds "fender_front" and "fender_rear" to model/data/body_surface.json
"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage, sparse
from scipy.sparse.linalg import spsolve

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
from fanmap import inside_polygon  # noqa: E402
from fusca.surface import FanSurface, _basis, clamped_knots  # noqa: E402

fit = os.environ.get("FUSCA_FIT", ".")
out = os.environ.get("FUSCA_OUT", ".")
d = np.load(os.path.join(fit, "fender_maps.npz"), allow_pickle=True)
alpha, psi = d["alpha"], d["psi"]
names = [str(n) for n in d["names"]]
X_C, S_C = float(d["x_c"]), float(d["s_c"])
path = os.path.join(HERE, "..", "data", "body_surface.json")
surfaces = json.load(open(path))
main = FanSurface(surfaces["main"])
outl = json.load(open(os.path.join(HERE, "..", "data", "outlines.json")))
AL, PS = np.meshgrid(alpha, psi, indexing="ij")


def points(axle, rho, side=1.0):
    es_y, es_z = -np.cos(AL), np.sin(AL)
    x = side * (X_C + rho * np.sin(PS))
    y = axle[0] + (S_C + rho * np.cos(PS)) * es_y
    z = axle[1] + (S_C + rho * np.cos(PS)) * es_z
    return np.stack([x, y, z], axis=-1)


def fit_pspline(a_s, b_s, r_s, a_rng, b_rng, n_a, n_b, lam):
    ka, kb = clamped_knots(a_rng[0], a_rng[1], n_a), clamped_knots(b_rng[0], b_rng[1], n_b)
    Ba, Bb = _basis(a_s, ka), _basis(b_s, kb)
    oa, ob = np.argsort(-Ba, axis=1)[:, :4], np.argsort(-Bb, axis=1)[:, :4]
    va, vb = np.take_along_axis(Ba, oa, axis=1), np.take_along_axis(Bb, ob, axis=1)
    col = (oa[:, :, None] * n_b + ob[:, None, :]).reshape(len(r_s), -1)
    val = (va[:, :, None] * vb[:, None, :]).reshape(len(r_s), -1)
    A = sparse.csr_matrix((val.ravel(), (np.repeat(np.arange(len(r_s)), 16), col.ravel())), shape=(len(r_s), n_a * n_b))
    d2 = lambda n: sparse.diags([np.ones(n - 2), -2 * np.ones(n - 2), np.ones(n - 2)], [0, 1, 2], shape=(n - 2, n))
    Da, Db = sparse.kron(d2(n_a), sparse.eye(n_b)), sparse.kron(sparse.eye(n_a), d2(n_b))
    ha, hb = (a_rng[1] - a_rng[0]) / (n_a - 3), (b_rng[1] - b_rng[0]) / (n_b - 3)
    Pm = len(r_s) / (n_a * n_b) * lam * (Da.T @ Da / ha ** 4 + Db.T @ Db / hb ** 4) + 1e-9 * sparse.eye(n_a * n_b)
    w = np.ones(len(r_s))
    for it in range(8):
        c = spsolve((A.T @ A.multiply(w[:, None]).tocsr() + Pm).tocsc(), A.T @ (w * r_s))
        res = r_s - A @ c
        w = (1 - np.clip(res / (0.004 if it >= 2 else 0.02), -1, 1) ** 2) ** 2
    return ka, kb, c.reshape(n_a, n_b), res, w


for which in ("front", "rear"):
    axle = d[f"axle_{which}"]
    rho, label, facing = d[f"{which}_rho"].astype(float), d[f"{which}_label"], d[f"{which}_facing"]
    ok = np.isfinite(rho) & (facing > 0.2)
    if which == "front":
        skin = [ok[0] & (label[0] == names.index("fender_front_left")), ok[1] & (label[1] == names.index("fender_front_right"))]
    else:
        # the rear fender belongs to the body object: keep what lies under the traced seam with the body
        seam = np.array(outl["rear_fender_seam"]["points"])
        poly = np.concatenate([seam, [[seam[-1, 0] + 0.03, np.radians(150)], [seam[0, 0] - 0.01, np.radians(150)]]])
        skin = []
        for side, sx in ((0, 1.0), (1, -1.0)):
            P = points(axle, np.nan_to_num(rho[side], nan=0.3), 1.0)
            th, ph = main.locate(P.reshape(-1, 3))
            under = inside_polygon(th, ph, poly).reshape(rho[side].shape)
            skin.append(ok[side] & (label[side] == names.index("body_shell")) & under)
    both = skin[0] & skin[1] & (np.abs(rho[0] - rho[1]) < 0.01)
    sym = np.where(both, (rho[0] + rho[1]) / 2, np.where(skin[0], rho[0], np.where(skin[1], rho[1], np.nan)))
    have = np.isfinite(sym)
    _, (ni, nj) = ndimage.distance_transform_edt(~have, return_indices=True)
    filled = sym[ni, nj]
    P = points(axle, filled)
    du, dv = np.gradient(P, axis=0), np.gradient(P, axis=1)
    n = np.cross(du, dv)
    n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-12
    kk = (np.gradient(n, axis=0) * du).sum(2) / ((du * du).sum(2) + 1e-12) + (np.gradient(n, axis=1) * dv).sum(2) / ((dv * dv).sum(2) + 1e-12)
    curv = np.abs(ndimage.gaussian_filter(kk, 0.8))
    feature = ndimage.binary_dilation((curv > 30.0) & have, structure=np.ones((7, 7)))
    edge = ndimage.binary_dilation(~have, structure=np.ones((11, 11)))
    smooth = have & ~feature & ~edge
    a_rng, b_rng = (np.radians(-12.0), np.radians(194.0)), (np.radians(-76.0), np.radians(124.0))
    ka, kb, coef, res, w = fit_pspline(AL[smooth], PS[smooth], sym[smooth], a_rng, b_rng, 44, 24, 2.0e-9)
    kept = w > 0.5
    print(f"fender_{which}: skin {have.sum()}, smooth {smooth.sum()}; kept {kept.mean()*100:.0f} %; residual rms {np.sqrt((res[kept]**2).mean())*1000:.2f} mm, "
          f"p95 {np.percentile(np.abs(res[kept]), 95)*1000:.2f} mm", flush=True)
    surfaces[f"fender_{which}"] = {"pivot": [X_C, float(axle[0]), float(axle[1])], "theta_range": list(a_rng), "phi_range": list(b_rng),
                                    "phi_max": b_rng[1], "rc_chebyshev": [S_C], "rc_domain": list(a_rng), "knots_theta": ka.tolist(),
                                    "knots_phi": kb.tolist(), "coef": coef.tolist()}
    np.savez_compressed(os.path.join(fit, f"fender_{which}_sym.npz"), rho=sym.astype(np.float32), have=have, curv=curv.astype(np.float32),
                        alpha=alpha, psi=psi, axle=axle, x_c=X_C, s_c=S_C)
    # pictures: curvature of the scan and residual of the fit
    S = FanSurface(surfaces[f"fender_{which}"])
    full = np.zeros(sym.shape)
    full[have] = sym[have] - S.rho(AL[have], PS[have])
    for tag, v in (("residuo", np.clip(full / 0.006, -1, 1)), ("dobras", np.clip(np.where(have, kk, 0) / 30.0, -1, 1))):
        rgb = np.stack([np.clip(1 + np.minimum(v, 0), 0, 1), 1 - np.abs(v), np.clip(1 - np.maximum(v, 0), 0, 1)], axis=2)
        rgb = (rgb * 240).astype(np.uint8)
        rgb[~have] = (40, 40, 60)
        if tag == "residuo":
            rgb[have & ~smooth] = (rgb[have & ~smooth] * 0.6).astype(np.uint8)
        Image.fromarray(rgb.transpose(1, 0, 2)).resize((len(alpha) * 2, len(psi) * 2), Image.BICUBIC).save(os.path.join(out, f"paralama-{which}-{tag}.png"))
json.dump(surfaces, open(path, "w"))
print("written", os.path.normpath(path), "->", ", ".join(surfaces))
