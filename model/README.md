# Model generator

The car in `public/models/fusca.glb` is built by code. The body shape was captured from a Tripo H3.5
generation of an official 1965 photo; its surfaces were then refitted as clean splines, and every other part
(wheels, lamps, chrome, glass, platform, running gear, engine, interior) is modelled from dimensions.
Nothing here needs packages beyond what Blender 5.x ships.

## Run

```sh
# one module on its own, with check pictures in model/out/<module>/
blender -b --factory-startup --python-exit-code 1 --python model/preview.py -- wheels --views fl,left

# the whole car: raw GLB and parts list in model/out/build/, plus check pictures
blender -b --factory-startup --python-exit-code 1 --python model/build.py

# into the web app: compressed GLB and manifest in public/models/ (needs Node for gltfpack)
python3 model/tools/publish.py model/out/build
```

`model/build.py --help` is the docstring at the top of the file: views, extra cameras, an exploded picture, parts to hide.

## Where the body comes from

`model/data/body_surface.json` holds five spline surfaces (body, front hood, engine lid, front fender, rear fender) and
`model/data/outlines.json` the panel outlines on them. Both are written by the scripts in `model/fit/`, which need the
reference mesh (not in git) and numpy, scipy and Pillow:

| Step | Script | What it does |
|---|---|---|
| 1 | `sample_scan.py`, `sample_fenders.py` | sample the skin of the reference in the "fan" chart (see `fusca/surface.py`) |
| 2 | `crease_map.py`, `crease_views.py` | curvature maps: where the creases and trims are |
| 3 | `fit_body.py`, `fit_fenders.py` | fit the surfaces to the smooth skin only; `fit_body.py` also draws the rear apron |
| 4 | `trace.py`, `outlines.py`, `fender_outlines.py` | trace the panel outlines and snap them to the creases |
| 5 | `profile.py`, `sections.py`, `check_surface.py` | pictures to check the result |

`fit_body.py` rewrites `body_surface.json` with the three body surfaces; run `fit_fenders.py` and `fender_outlines.py`
after it to put the fenders back.

## Conventions

- Blender axes, metres: **+X car left (driver, LHD), -Y front, +Z up**. Ground is z = 0, the middle of the
  wheelbase is y = 0, the car is symmetric about x = 0. The glTF export gives +Y up, +Z front, +X left.
- `fusca/datums.py` holds every shared dimension and anchor point. Modules read positions from it and never
  hard-code a position that another module also needs.
- `fusca/core.py` builds meshes (lathe, sweep, loft, extrude, primitives), `fusca/materials.py` is the one
  palette (`M("chrome")`). A module that needs one more material adds it to `materials.PALETTE` at import time.
- A module is a file `fusca/<name>.py` with `build(reg)`. It creates mesh objects and registers **parts**:

  ```python
  reg.add("gear_lever", "interior", "Alavanca de câmbio", "Gear lever", objects, pivot=(x, y, z), axis=(0, 1, 0),
          info_pt="…uma ou duas frases sobre a peça real…", info_en="…same in English…")
  ```

  `id` is English snake_case and becomes the node name in the GLB. `group` is one of `body, doors, glass,
  interior, engine, mechanical, wheels, chassis, trim`. A part is one real component that a person would
  name and take off the car; left/right pairs end in `_left` / `_right`.
- Parts are seen alone and from every side in the exploded view: give sheet metal a thickness, close solids,
  keep normals pointing out, round the edges a real part would have rounded (`core.bevel`).
- Colours come only from the palette; no textures except where the README of a module says so.

## Triangle budget (whole car about 600 thousand)

| Module | Budget |
|---|---|
| body, doors, glass | 170 k |
| wheels | 130 k |
| trim and lamps | 70 k |
| chassis and running gear | 70 k |
| engine and exhaust | 90 k |
| interior | 80 k |
