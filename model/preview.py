"""Build one module of the car on its own and render check pictures.

    blender -b --factory-startup --python-exit-code 1 --python model/preview.py -- <module> [options]

    <module>          name of a file in model/fusca/ that has build(reg) (wheels, engine, chassis, ...); several
                      names separated by commas build them together.
    --out DIR         where the pictures go (default model/out/<module>)
    --views a,b,c     named views from fusca/studio.py (default fl,rr,left,top)
    --ghost FILE      reference body shape (.blend) shown as a faint shell to check the fit
    --samples N       Cycles samples (default 48)
    --size WxH        picture size (default 1600x1000)
    --only id,id      render only these part ids (close-ups); the rest is still built
    --explode F       move every part away from the car centre by this factor (0 = assembled)
    --cam LIST        extra close-ups: px,py,pz,tx,ty,tz,lens (camera position, target, lens in mm); several separated by "_"
                      (--views none skips the named views)
    --save FILE       also save the scene as a .blend
"""
import importlib
import os
import sys

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from fusca import core, materials, studio  # noqa: E402


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not argv:
        raise SystemExit(__doc__)
    modules = argv[0].split(",")
    opts = {"out": os.path.join(HERE, "out", modules[0]), "views": "fl,rr,left,top", "ghost": "", "samples": "48",
            "size": "1600x1000", "only": "", "explode": "0", "save": "", "cam": ""}
    i = 1
    while i < len(argv):
        key = argv[i].lstrip("-")
        opts[key] = argv[i + 1]
        i += 2

    core.reset_scene()
    materials.reset()
    reg = core.Registry()
    for name in modules:
        module = importlib.import_module(f"fusca.{name}")
        module.build(reg)

    total = 0
    print(f"{'part':34s} {'group':10s} {'tris':>8s}  size (x, y, z) m")
    for part in reg:
        tris = sum(core.triangle_count(o) for o in part.objects)
        total += tris
        lo, hi = studio.subject_bounds(part.objects)
        print(f"{part.id:34s} {part.group:10s} {tris:8d}  {hi[0]-lo[0]:.3f} {hi[1]-lo[1]:.3f} {hi[2]-lo[2]:.3f}   "
              f"x {lo[0]:+.3f}..{hi[0]:+.3f} y {lo[1]:+.3f}..{hi[1]:+.3f} z {lo[2]:+.3f}..{hi[2]:+.3f}")
    print(f"TOTAL {len(reg)} parts, {total} triangles", flush=True)

    explode = float(opts["explode"])
    if explode:
        for part in reg:
            lo, hi = studio.subject_bounds(part.objects)
            c = (lo + hi) / 2
            offset = np.array([c[0] * 1.0, c[1] * 0.6, max(c[2] - 0.35, 0.0) * 0.9]) * explode
            for o in part.objects:
                o.location = o.location + core.Vector(offset)
        bpy.context.view_layer.update()

    only = [s for s in opts["only"].split(",") if s]
    if only:
        keep = {o.name for pid in only for o in reg.parts[pid].objects}
        for part in reg:
            for o in part.objects:
                o.hide_render = o.name not in keep

    width, height = (int(v) for v in opts["size"].split("x"))
    device = studio.setup(int(opts["samples"]), width, height)
    print("render device:", device, flush=True)
    studio.world()
    studio.floor()
    studio.key_light()
    subject = [o for part in reg for o in part.objects if not o.hide_render]
    bounds = studio.subject_bounds(subject)
    if opts["ghost"]:
        studio.ghost(opts["ghost"])
    if opts["save"]:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(opts["save"]))
    studio.shots(opts["out"], "-".join(modules), [v for v in opts["views"].split(",") if v and v != "none"], subject, bounds=bounds)
    for k, spec in enumerate(c for c in opts["cam"].split("_") if c):
        v = [float(x) for x in spec.split(",")]
        studio.look(v[0:3], v[3:6], v[6] if len(v) > 6 else 50.0)
        studio.render(os.path.join(opts["out"], f"{'-'.join(modules)}-cam{k + 1}.png"))
    print("PREVIEW_DONE", flush=True)


main()
