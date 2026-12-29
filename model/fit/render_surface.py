"""Gloss test of the fitted body surfaces: builds them as plain grids with exact normals and renders studio views.

    blender -b --python model/fit/render_surface.py -- [out_dir] [ghost.blend]
"""
import json
import math
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from fusca import core, materials, studio  # noqa: E402
from fusca.surface import FanSurface  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = argv[0] if argv else os.path.join(HERE, "..", "out", "superficie")
ghost = argv[1] if len(argv) > 1 else ""
core.reset_scene()
materials.reset()
data = json.load(open(os.path.join(HERE, "..", "data", "body_surface.json")))
PAINT = materials.M("paint")
objs = []
RANGES = {"main": (33.5, 149.5, 0.0, 124.0, 420, 200), "hood": (34.5, 70.0, 0.0, 62.0, 160, 110), "lid": (119.0, 149.0, 0.0, 50.0, 140, 90)}
for name, (t0, t1, p0, p1, nt, npn) in RANGES.items():
    if name not in data or (os.environ.get("ONLY") and name not in os.environ["ONLY"].split(",")):
        continue
    S = FanSurface(data[name])
    th, ph = np.meshgrid(np.radians(np.linspace(t0, t1, nt)), np.radians(np.linspace(p0, p1, npn)), indexing="ij")
    for side in (1.0, -1.0):
        P, N = S.evaluate(th, ph, side)
        objs.append(core.grid(f"{name}_{'L' if side > 0 else 'R'}", P, PAINT, normals=N, flip=side > 0))
studio.setup(96, 1700, 1050)
studio.world()
studio.floor(z=0.0)
studio.key_light()
bounds = studio.subject_bounds(objs)
if ghost:
    studio.ghost(ghost, 0.25)
for view in (os.environ.get("VIEWS") or "fl,rl,left,top").split(","):
    studio.frame(view, objs, bounds=bounds)
    studio.render(os.path.join(out, f"superficie-{view}.png"))
print("SURFACE_RENDER_DONE")
