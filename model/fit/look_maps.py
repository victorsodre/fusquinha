"""Quick-look pictures of the radial maps from sample_scan.py (which object each ray met, the radius, left-right gap)."""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

fit = os.environ.get("FUSCA_FIT", ".")
out = os.environ.get("FUSCA_OUT", ".")
d = np.load(os.path.join(fit, "body_maps.npz"), allow_pickle=True)
rho, label, facing, theta, phi = d["rho"], d["label"], d["facing"], d["theta"], d["phi"]
names = [str(n) for n in d["names"]]
is_body = d["is_body"]
palette = {}
rng = np.random.default_rng(3)
for i, n in enumerate(names):
    palette[i] = tuple(int(v) for v in rng.integers(60, 230, 3))
for n, c in (("body_shell", (235, 200, 60)), ("hood_front", (240, 150, 40)), ("door_left", (120, 200, 120)), ("door_right", (120, 200, 120))):
    palette[names.index(n)] = c


def grid(img, step_theta=10, step_phi=30):
    dr = ImageDraw.Draw(img)
    for t in range(30, 160, step_theta):
        x = int((np.radians(t) - theta[0]) / (theta[-1] - theta[0]) * (len(theta) - 1))
        dr.line([(x, 0), (x, img.height)], fill=(255, 255, 255))
        dr.text((x + 3, 3), f"{t}", fill=(255, 255, 255))
    for p in range(0, 170, step_phi):
        y = int(np.radians(p) / phi[-1] * (len(phi) - 1))
        dr.line([(0, y), (img.width, y)], fill=(255, 255, 255))
        dr.text((3, y + 3), f"phi {p}", fill=(255, 255, 255))
    return img


for side, tag in ((0, "esq"), (1, "dir")):
    lab = label[side]
    img = np.zeros((*lab.shape, 3), dtype=np.uint8)
    for i, c in palette.items():
        img[lab == i] = c
    img[(facing[side] < 0.15) & (lab >= 0)] //= 3          # surfaces seen from behind or edge-on
    grid(Image.fromarray(img.transpose(1, 0, 2))).save(os.path.join(out, f"rotulos-{tag}.png"))
    r = rho[side].copy()
    ok = np.isfinite(r)
    lo, hi = np.nanpercentile(r, 2), np.nanpercentile(r, 98)
    g = np.zeros(r.shape, dtype=np.uint8)
    g[ok] = np.clip((r[ok] - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8)
    grid(Image.fromarray(np.stack([g, g, g], axis=2).transpose(1, 0, 2))).save(os.path.join(out, f"raio-{tag}.png"))
both = np.isfinite(rho[0]) & np.isfinite(rho[1]) & is_body[np.clip(label[0], 0, None)] & is_body[np.clip(label[1], 0, None)]
diff = np.where(both, rho[0] - rho[1], 0.0)
print("left-right difference on body skin: mean %.4f m, rms %.4f m, p95 |d| %.4f m" % (diff[both].mean(), np.sqrt((diff[both] ** 2).mean()), np.percentile(np.abs(diff[both]), 95)))
v = np.clip(diff / 0.02, -1, 1)
rgb = np.stack([np.clip(1 + np.minimum(v, 0), 0, 1) * 255, (1 - np.abs(v)) * 255, np.clip(1 - np.maximum(v, 0), 0, 1) * 255], axis=2).astype(np.uint8)
rgb[~both] = 30
grid(Image.fromarray(rgb.transpose(1, 0, 2))).save(os.path.join(out, "diferenca-esq-dir.png"))
print("objects:", ", ".join(f"{i}:{n}" for i, n in enumerate(names)))
print("r_c range", float(d["r_c"].min()), float(d["r_c"].max()), "r_out range", float(np.nanmin(d["r_out"])), float(np.nanmax(d["r_out"])))
