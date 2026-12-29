import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from fusca import core, panels, body
core.reset_scene()
shape = body.Shape()
rim = shape.rim()
P, _ = shape.main.evaluate(rim[:, 0], rim[:, 1])
print("rim points", len(rim))
for k in range(0, len(rim), 12):
    print(f"  theta {np.degrees(rim[k,0]):6.1f} phi {np.degrees(rim[k,1]):6.1f}   x {P[k,0]:+.3f} y {P[k,1]:+.3f} z {P[k,2]:.3f}")
hood = shape.hood
Ph, _ = shape.hood_s.evaluate(hood[:, 0], hood[:, 1])
Pm, _ = shape.main.evaluate(hood[:, 0], hood[:, 1])
gap = np.linalg.norm(Ph - Pm, axis=1)
i = np.argsort(Ph[:, 1])
print("hood edge above the body under it (mm): min %.1f median %.1f max %.1f" % (gap.min()*1000, np.median(gap)*1000, gap.max()*1000))
for k in i[::40]:
    if Ph[k, 0] > 0:
        print(f"  hood edge x {Ph[k,0]:.3f} y {Ph[k,1]:+.3f} z {Ph[k,2]:.3f}   body under it z {Pm[k,2]:.3f}  gap {gap[k]*1000:.1f} mm")
seam = shape.front_seam
Ps, _ = shape.main.evaluate(seam[:, 0], seam[:, 1])
for k in range(0, len(seam), 25):
    print(f"  front seam x {Ps[k,0]:.3f} y {Ps[k,1]:+.3f} z {Ps[k,2]:.3f}")
