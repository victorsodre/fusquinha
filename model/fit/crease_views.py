"""Curvature shading of the scanned skin in orthographic views (side, top, front, rear) with a metric grid:
the working drawings from which the panel outlines are traced."""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fanmap import Fan  # noqa: E402

fit = os.environ.get("FUSCA_FIT", ".")
out = os.environ.get("FUSCA_OUT", ".")
d = np.load(os.path.join(fit, "body_sym.npz"), allow_pickle=True)
rho, have, theta, phi = d["rho"].astype(float), d["have"], d["theta"], d["phi"]
fan = Fan(d["pivot"], theta, d["r_c"])
TH, PH = np.meshgrid(theta, phi, indexing="ij")
filled = np.where(have, rho, ndimage.median_filter(np.nan_to_num(rho, nan=1.0), 5))
P = fan.point(TH, PH, filled)
du, dv = np.gradient(P, axis=0), np.gradient(P, axis=1)
n = np.cross(du, dv)
n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-12
if (n[..., 0] * np.sin(PH)).mean() < 0:
    n = -n
kU = (np.gradient(n, axis=0) * du).sum(2) / ((du * du).sum(2) + 1e-12)
kV = (np.gradient(n, axis=1) * dv).sum(2) / ((dv * dv).sum(2) + 1e-12)
H = ndimage.gaussian_filter(kU + kV, 0.7)
PX = 600                                                   # pixels per metre


def view(name, a, b, a_range, b_range, select, flip_a=False):
    """a, b: arrays of the horizontal and vertical coordinate; ranges in metres."""
    w, h = int((a_range[1] - a_range[0]) * PX), int((b_range[1] - b_range[0]) * PX)
    acc = np.zeros((h, w)); cnt = np.zeros((h, w))
    m = select & have
    aa = (a[m] - a_range[0]) * PX if not flip_a else (a_range[1] - a[m]) * PX
    bb = (b_range[1] - b[m]) * PX
    hh = H[m]
    for ox in (-1, 0, 1):
        for oy in (-1, 0, 1):
            xi = np.clip(np.round(aa + ox).astype(int), 0, w - 1); yi = np.clip(np.round(bb + oy).astype(int), 0, h - 1)
            np.add.at(acc, (yi, xi), hh); np.add.at(cnt, (yi, xi), 1)
    v = np.clip(np.where(cnt > 0, acc / np.maximum(cnt, 1), 0) / 30.0, -1, 1)
    rgb = np.stack([np.clip(1 - np.maximum(-v, 0), 0, 1), np.clip(1 - np.abs(v), 0, 1), np.clip(1 - np.maximum(v, 0), 0, 1)], axis=2)
    rgb = (rgb * 235).astype(np.uint8); rgb[cnt == 0] = (45, 45, 62)
    img = Image.fromarray(rgb); dr = ImageDraw.Draw(img)
    step = 0.05
    k = int(np.ceil(a_range[0] / step))
    while k * step <= a_range[1]:
        val = k * step; x = (val - a_range[0]) * PX if not flip_a else (a_range[1] - val) * PX
        major = k % 4 == 0
        dr.line([(x, 0), (x, h)], fill=(0, 140, 0) if major else (200, 228, 200))
        if major:
            for yy in range(0, h, 300): dr.text((x + 2, yy + 2), f"{val:+.1f}", fill=(0, 100, 0))
        k += 1
    k = int(np.ceil(b_range[0] / step))
    while k * step <= b_range[1]:
        val = k * step; y = (b_range[1] - val) * PX
        major = k % 4 == 0
        dr.line([(0, y), (w, y)], fill=(0, 140, 0) if major else (200, 228, 200))
        if major:
            for xx in range(0, w, 400): dr.text((xx + 2, y + 2), f"{val:.1f}", fill=(0, 100, 0))
        k += 1
    img.save(os.path.join(out, f"vista-{name}.png"))
    return img


X, Y, Z = P[..., 0], P[..., 1], P[..., 2]
side = view("lado", Y, Z, (-1.9, 2.05), (0.2, 1.55), n[..., 0] > 0.25)
top = view("topo", Y, X, (-1.9, 2.05), (0.0, 0.8), n[..., 2] > 0.2)
front = view("frente", X, Z, (0.0, 0.8), (0.25, 1.55), (n[..., 1] < -0.25), flip_a=False)
rear = view("traseira", X, Z, (0.0, 0.8), (0.25, 1.55), (n[..., 1] > 0.25), flip_a=False)
for name, img, boxes in (("lado", side, [(0, 0, 1250, 810), (1120, 0, 2370, 810)]), ("topo", top, [(0, 0, 1250, 480), (1120, 0, 2370, 480)])):
    for i, box in enumerate(boxes):
        img.crop(box).save(os.path.join(out, f"vista-{name}-{i}.png"))
print("views written")
