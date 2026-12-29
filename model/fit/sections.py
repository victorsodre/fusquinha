"""Cross-sections of the scan (dots) against the fitted surfaces (lines), one picture per fan plane."""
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
data = json.load(open(os.path.join(HERE, "..", "data", "body_surface.json")))
S = {k: FanSurface(v) for k, v in data.items()}
stations = [float(v) for v in (os.environ.get("STATIONS") or "40,55,68,80,90,100,108,116,124,134,144").split(",")]
PX = 700; W, Hh = int(0.95 * PX), int(1.5 * PX)
cols = []
for st in stations:
    i = int(np.argmin(np.abs(theta - np.radians(st))))
    img = Image.new("RGB", (W, Hh), "white"); dr = ImageDraw.Draw(img)
    C = fan.centre(np.array([theta[i]]))[0]; er = fan.er(np.array([theta[i]]))[0]
    # in-plane coordinates: u = x (sideways), v = distance along e_r from the pivot
    def uv(P):
        rel = P - fan.pivot
        return P[..., 0], rel[..., 1] * er[1] + rel[..., 2] * er[2]
    v0 = float(d["r_c"][i]) - 0.75
    to_px = lambda u, v: (u * PX + 10, Hh - (v - v0) * PX - 10)
    for k in range(0, 20):
        y = Hh - k * 0.1 * PX - 10; dr.line([(0, y), (W, y)], fill=(225, 225, 225))
        x = k * 0.1 * PX + 10; dr.line([(x, 0), (x, Hh)], fill=(225, 225, 225))
    ok = np.isfinite(rho[i])
    P = fan.point(np.full(ok.sum(), theta[i]), phi[ok], rho[i][ok])
    u, v = uv(P)
    for uu, vv, lab in zip(u, v, label[i][ok]):
        x, y = to_px(uu, vv); c = (60, 60, 60) if is_body[lab] else (200, 160, 160)
        dr.point((x, y), fill=c); dr.point((x + 1, y), fill=c)
    for name, col in (("main", (220, 30, 30)), ("hood", (30, 120, 230)), ("lid", (20, 160, 60))):
        s = S[name]
        if not (s.theta_range[0] <= theta[i] <= s.theta_range[1]): continue
        ph = np.linspace(0, min(s.phi_max, np.radians(128)), 400)
        Pf, _ = s.evaluate(np.full_like(ph, theta[i]), ph)
        uf, vf = uv(Pf); pts = [to_px(a, b) for a, b in zip(uf, vf)]
        dr.line(pts, fill=col, width=1)
    dr.text((14, 6), f"theta {st:.0f}  y={C[1]:+.2f} z={C[2]:.2f}", fill=(0, 0, 0))
    cols.append(img)
sheet = Image.new("RGB", (W * len(cols), Hh), "white")
for k, im in enumerate(cols): sheet.paste(im, (k * W, 0))
sheet.save(os.path.join(out, "secoes.png")); print("sections", sheet.size)
