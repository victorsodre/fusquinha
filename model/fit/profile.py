"""Side profile on the centre plane: scan samples (grey dots, red where it is not body skin) against the fitted
surfaces main (red line), hood (blue) and lid (green). Second picture: plan view of height contours."""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, ".."))
from fanmap import Fan
from fusca.surface import FanSurface
fit = os.environ.get("FUSCA_FIT", "."); out = os.environ.get("FUSCA_OUT", ".")
d = np.load(os.path.join(fit, "body_maps.npz"), allow_pickle=True)
rho, label, theta, phi = d["rho"][0].astype(float), d["label"][0], d["theta"], d["phi"]
is_body = d["is_body"]; fan = Fan(d["pivot"], theta, d["r_c"])
S = {k: FanSurface(v) for k, v in json.load(open(os.path.join(HERE, "..", "data", "body_surface.json"))).items()}
PX = 500; W, H = int(4.3 * PX), int(1.7 * PX)
img = Image.new("RGB", (W, H), "white"); dr = ImageDraw.Draw(img)
px = lambda y, z: ((y + 2.15) * PX, H - z * PX - 20)
for k in range(-21, 22):
    x = px(k * 0.1, 0)[0]; dr.line([(x, 0), (x, H)], fill=(170, 170, 170) if k % 5 == 0 else (232, 232, 232))
    if k % 5 == 0: dr.text((x + 2, 2), f"y={k*0.1:+.1f}", fill=(90, 90, 90))
for k in range(0, 17):
    y = px(0, k * 0.1)[1]; dr.line([(0, y), (W, y)], fill=(170, 170, 170) if k % 5 == 0 else (232, 232, 232))
    if k % 5 == 0: dr.text((2, y + 2), f"z={k*0.1:.1f}", fill=(90, 90, 90))
for j in (0, 1, 2):
    ok = np.isfinite(rho[:, j])
    P = fan.point(theta[ok], np.full(ok.sum(), phi[j]), rho[ok, j])
    for p, lab in zip(P, label[ok, j]):
        x, y = px(p[1], p[2]); dr.point((x, y), fill=(70, 70, 70) if is_body[lab] else (230, 150, 150))
for name, col in (("main", (220, 30, 30)), ("hood", (30, 110, 230)), ("lid", (20, 160, 60))):
    s = S[name]; th = np.linspace(s.theta_range[0], s.theta_range[1], 900)
    P, _ = s.evaluate(th, np.zeros_like(th))
    dr.line([px(p[1], p[2]) for p in P], fill=col, width=1)
img.save(os.path.join(out, "perfil.png"))
img.crop((0, int(H - 1.25 * PX), int(1.1 * PX), H)).resize((1100, 1250)).save(os.path.join(out, "perfil-frente.png"))
img.crop((W - int(1.1 * PX), int(H - 1.25 * PX), W, H)).resize((1100, 1250)).save(os.path.join(out, "perfil-tras.png"))
print("profile written")
