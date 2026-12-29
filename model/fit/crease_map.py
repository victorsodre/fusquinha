"""Curvature picture of the scanned body skin in the (theta, phi) chart: creases, panel gaps and window edges show
up as lines, which is what the panel outlines are traced from."""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fanmap import Fan  # noqa: E402

fit = os.environ.get("FUSCA_FIT", ".")
out = os.environ.get("FUSCA_OUT", ".")
d = np.load(os.path.join(fit, "body_maps.npz"), allow_pickle=True)
rho, label, facing, theta, phi = d["rho"].astype(float), d["label"], d["facing"], d["theta"], d["phi"]
is_body = d["is_body"]
fan = Fan(d["pivot"], theta, d["r_c"])
ok = np.isfinite(rho) & (label >= 0)
skin = ok & is_body[np.clip(label, 0, None)] & (facing > 0.2)
# symmetric skin: mean of both sides where both exist
both = skin[0] & skin[1] & (np.abs(rho[0] - rho[1]) < 0.01)
sym = np.where(both, (rho[0] + rho[1]) / 2, np.where(skin[0], rho[0], np.where(skin[1], rho[1], np.nan)))
have = np.isfinite(sym)
np.savez_compressed(os.path.join(fit, "body_sym.npz"), rho=sym.astype(np.float32), have=have, any_hit=(ok[0] | ok[1]),
                    label=label[0], theta=theta, phi=phi, r_c=d["r_c"], pivot=d["pivot"], names=d["names"], is_body=is_body)

TH, PH = np.meshgrid(theta, phi, indexing="ij")
filled = np.where(have, sym, ndimage.median_filter(np.nan_to_num(sym, nan=1.0), 5))
P = fan.point(TH, PH, filled)
du = np.gradient(P, axis=0)
dv = np.gradient(P, axis=1)
n = np.cross(du, dv)
n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-12
if (n[..., 0] * np.sin(PH)).mean() < 0:
    n = -n
kU = (np.gradient(n, axis=0) * du).sum(2) / ((du * du).sum(2) + 1e-12)
kV = (np.gradient(n, axis=1) * dv).sum(2) / ((dv * dv).sum(2) + 1e-12)
H = ndimage.gaussian_filter(kU + kV, 0.8)            # > 0 convex (ridge), < 0 concave (crease)
H[~have] = 0.0
v = np.clip(H / 30.0, -1, 1)
rgb = np.stack([np.clip(1 - np.maximum(-v, 0) * 1.0, 0, 1), np.clip(1 - np.abs(v), 0, 1), np.clip(1 - np.maximum(v, 0), 0, 1)], axis=2)
rgb = (rgb * 235).astype(np.uint8)
rgb[~have] = (40, 40, 60)
rgb[~have & (ok[0] | ok[1])] = (90, 70, 90)
SCALE_PHI = 3
img = Image.fromarray(rgb.transpose(1, 0, 2)).resize((len(theta), len(phi) * SCALE_PHI), Image.BICUBIC)
dr = ImageDraw.Draw(img)
deg = np.degrees
for t in range(32, 152, 2):
    x = (np.radians(t) - theta[0]) / (theta[-1] - theta[0]) * (len(theta) - 1)
    dr.line([(x, 0), (x, img.height)], fill=(0, 150, 0) if t % 10 == 0 else (190, 225, 190))
    if t % 10 == 0:
        for yy in range(0, img.height, 400):
            dr.text((x + 2, yy + 2), str(t), fill=(0, 110, 0))
for p in range(0, 168, 5):
    y = np.radians(p) / phi[-1] * (len(phi) - 1) * SCALE_PHI
    dr.line([(0, y), (img.width, y)], fill=(0, 150, 0) if p % 10 == 0 else (190, 225, 190))
    if p % 10 == 0:
        for xx in range(0, img.width, 300):
            dr.text((xx + 2, y + 2), str(p), fill=(0, 110, 0))
img.save(os.path.join(out, "dobras.png"))
# crops for reading
W = img.width
img.crop((0, 0, W // 2 + 60, 900)).save(os.path.join(out, "dobras-frente-cima.png"))
img.crop((W // 2 - 60, 0, W, 900)).save(os.path.join(out, "dobras-tras-cima.png"))
img.crop((0, 780, W // 2 + 60, 1680)).save(os.path.join(out, "dobras-frente-baixo.png"))
img.crop((W // 2 - 60, 780, W, 1680)).save(os.path.join(out, "dobras-tras-baixo.png"))
print("skin samples", int(have.sum()), "of", have.size, "image", img.size)
