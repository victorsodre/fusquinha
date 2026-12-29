"""Numeric check of the fitted surfaces: range of rho over the area each one is used in."""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from fusca.surface import FanSurface
data = json.load(open(os.path.join(HERE, "..", "data", "body_surface.json")))
RANGES = {"main": (33.5, 149.5, 0.0, 124.0), "hood": (34.5, 70.0, 0.0, 62.0), "lid": (119.0, 149.0, 0.0, 50.0)}
for name, (t0, t1, p0, p1) in RANGES.items():
    S = FanSurface(data[name])
    th, ph = np.meshgrid(np.radians(np.linspace(t0, t1, 120)), np.radians(np.linspace(p0, p1, 80)), indexing="ij")
    r = S.rho(th, ph).reshape(th.shape)
    P, N = S.evaluate(th, ph)
    i = np.unravel_index(np.argmax(np.abs(r)), r.shape)
    print(f"{name}: rho {r.min():.3f}..{r.max():.3f} m; extreme at theta {np.degrees(th[i]):.1f} phi {np.degrees(ph[i]):.1f}; coef {np.min(S.coef):.3f}..{np.max(S.coef):.3f}; "
          f"x {P[...,0].min():.2f}..{P[...,0].max():.2f} y {P[...,1].min():.2f}..{P[...,1].max():.2f} z {P[...,2].min():.2f}..{P[...,2].max():.2f}; rc {S._rc(th).min():.3f}..{S._rc(th).max():.3f}")
