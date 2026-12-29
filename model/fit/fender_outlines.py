"""Edges and openings of the fenders, read from the scan in the wheel-axle chart.

For each fender: the outer lip and the seam with the body as smooth curves psi(alpha), the ends, and every opening
(headlight, horn grille, indicator, tail light) with its centre, outward normal and size.

    python model/fit/fender_outlines.py    -> adds "fender_front" / "fender_rear" entries to model/data/outlines.json
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import interpolate, ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from fusca.surface import FanSurface  # noqa: E402

fit = os.environ.get("FUSCA_FIT", ".")
out = os.environ.get("FUSCA_OUT", ".")
surfaces = json.load(open(os.path.join(HERE, "..", "data", "body_surface.json")))
opath = os.path.join(HERE, "..", "data", "outlines.json")
outlines = json.load(open(opath))
deg = np.degrees

for which in ("front", "rear"):
    d = np.load(os.path.join(fit, f"fender_{which}_sym.npz"))
    alpha, psi, have = d["alpha"], d["psi"], d["have"]
    S = FanSurface(surfaces[f"fender_{which}"])
    comp, n = ndimage.label(have)
    sizes = ndimage.sum(have, comp, range(1, n + 1))
    body = comp == (1 + int(np.argmax(sizes)))
    solid = ndimage.binary_fill_holes(ndimage.binary_closing(body, structure=np.ones((5, 5))))
    cols = np.where(solid.any(axis=1))[0]
    lo = np.array([psi[np.argmax(solid[i])] for i in cols])                       # inboard edge: seam with the body
    hi = np.array([psi[len(psi) - 1 - np.argmax(solid[i][::-1])] for i in cols])  # outboard edge: wheel-arch lip
    a = alpha[cols]
    keep = slice(6, -6)
    def smooth(v, s, envelope=0):
        """Smoothing spline; envelope = -1 follows the lower side of the data (bites taken out of the edge by a lamp
        or another opening are bridged), +1 the upper side."""
        v = ndimage.median_filter(v, 9, mode="nearest")
        w = np.ones(len(a[keep]))
        for _ in range(12 if envelope else 1):
            tck = interpolate.splrep(a[keep], v[keep], w=w, s=s * len(a))
            fit_ = interpolate.splev(a[keep], tck)
            if envelope:
                dev = (v[keep] - fit_) * -envelope
                w = np.where(dev > np.radians(1.2), 0.02, 1.0)
        return fit_
    lip = smooth(hi, 2.0e-5)
    seam = smooth(lo, 2.5e-4, envelope=-1)
    item = {"alpha": np.round(a[keep], 6).tolist(), "lip": np.round(lip, 6).tolist(), "seam": np.round(seam, 6).tolist(), "holes": []}
    # openings: holes of the main skin region
    holes, nh = ndimage.label(solid & ~ndimage.binary_closing(body, structure=np.ones((3, 3))))
    AL, PS = np.meshgrid(alpha, psi, indexing="ij")
    for h in range(1, nh + 1):
        m = holes == h
        if m.sum() < 120:
            continue
        P, N = S.evaluate(AL[m], PS[m])
        c = P.mean(axis=0)
        nrm = N.mean(axis=0)
        nrm /= np.linalg.norm(nrm)
        # size in the plane of the opening
        q = P - c
        q -= np.outer(q @ nrm, nrm)
        w, v = np.linalg.eigh(q.T @ q / len(q))
        r_major, r_minor = 2 * np.sqrt(w[2]), 2 * np.sqrt(w[1])
        edge = ndimage.binary_dilation(m) & ~m
        item["holes"].append({"center": np.round(c, 4).tolist(), "normal": np.round(nrm, 4).tolist(), "r_major": round(float(r_major), 4),
                              "r_minor": round(float(r_minor), 4), "major_dir": np.round(v[:, 2], 4).tolist(),
                              "alpha_psi": [round(float(AL[m].mean()), 5), round(float(PS[m].mean()), 5)]})
        print(f"fender_{which} opening: centre ({c[0]:+.3f}, {c[1]:+.3f}, {c[2]:.3f})  normal ({nrm[0]:+.3f}, {nrm[1]:+.3f}, {nrm[2]:+.3f})  "
              f"radii {r_major*1000:.0f} x {r_minor*1000:.0f} mm  at alpha {deg(AL[m].mean()):.0f} psi {deg(PS[m].mean()):.0f}")
    outlines[f"fender_{which}"] = item
    Pl, _ = S.evaluate(a[keep], lip)
    Ps, _ = S.evaluate(a[keep], seam)
    print(f"fender_{which}: alpha {deg(a[keep][0]):.0f}..{deg(a[keep][-1]):.0f} deg; lip from ({Pl[0,0]:.3f}, {Pl[0,1]:+.3f}, {Pl[0,2]:.3f}) to "
          f"({Pl[-1,0]:.3f}, {Pl[-1,1]:+.3f}, {Pl[-1,2]:.3f}); widest x {Pl[:,0].max():.3f}; seam top z {Ps[:,2].max():.3f}")
    # check picture
    img = Image.fromarray((np.stack([solid, body, body], axis=2) * 200).astype(np.uint8).transpose(1, 0, 2)).resize((len(alpha) * 2, len(psi) * 2))
    dr = ImageDraw.Draw(img)
    px = lambda aa, pp: [((x - alpha[0]) / (alpha[-1] - alpha[0]) * (len(alpha) * 2 - 1), (y - psi[0]) / (psi[-1] - psi[0]) * (len(psi) * 2 - 1)) for x, y in zip(aa, pp)]
    dr.line(px(a[keep], lip), fill=(255, 60, 60), width=2)
    dr.line(px(a[keep], seam), fill=(60, 255, 60), width=2)
    img.save(os.path.join(out, f"paralama-{which}-bordas.png"))
json.dump(outlines, open(opath, "w"))
print("written", os.path.normpath(opath))
