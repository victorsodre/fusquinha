# Asset provenance and use

## Beetle model (code-built, since 29 December 2026)

The car is a **1965 VW 1200 Sedan (Typ 11)** built by code: 184 named parts in nine groups. It replaces the Tripo-generated model of 21 December 2026 (28 parts), which in turn had replaced the BlenderKit model by Rodrigo Marini. Neither earlier model is shipped.

### Official measurements

| Source | Used for | Link | Read on |
|---|---|---|---|
| Volkswagen Newsroom (Volkswagen AG), "Vehicle data Beetle (Käfer) 1200/1200L profile" | wheelbase 2,400 mm; length / width / height 4,070 / 1,540 / 1,500 mm | https://www.volkswagen-newsroom.com/en/vehicle-data-beetle-kaefer-12001200l-profile-19585 | 2026-12-20 |
| Volkswagen 1200 workshop manual, types 11/14/15, 1961–1965 (Volkswagen service information reprinted by Robert Bentley), "Technical Data" T-1 to T-6 | track 1,305 / 1,288 mm; 4J × 15 wheels, 5.60-15 tyres, rolling radius 309 mm; steering lock 34° inside / 28° outside, ratio 14.34, 2.6 turns; door opening ~80°; front lid rear-hinged, engine lid top-hinged; 230 mm brake drums; 1,192 cc engine, 77 × 64 mm, 34 hp | https://archive.org/details/robert-bentley-workshop-manual-volkswagen-1200-types-11-14-15 | 2026-12-20 |
| US patent 2,183,940, F. Porsche, "Vehicle wheel suspension" | torsion-bar trailing-arm principle (description only) | https://patents.google.com/patent/US2183940 | 2026-12-20 |

A copyrighted blueprint (getoutlines.com, 1965 Beetle 1300) was used **only to read relative positions**; it is not shipped and was not used as an image reference.

### Shape reference (not shipped)

The shape of the body comes from one Tripo H3.5 image-to-model generation (Tripo Studio, private model on a paid plan) of the official Volkswagen press photo "Käfer 1300 (1965)", image DB2007AU00446, © Volkswagen AG, "use for editorial purposes free of charge" (https://www.volkswagen-newsroom.com/en/images/detail/kaefer-1300-1965-12208). The 1965 body is the same for the 1200 and the 1300.

That generation is used as a measuring reference only. Its mesh and its textures are **not** in this repository or in the published model:

- `model/fit/` samples the body skin of the reference (131 thousand samples on the body, about 80 thousand on each fender, mirrored left to right) and fits smooth spline surfaces to it. Residual on the smooth skin: 0.25 mm rms for the body, 0.18 mm for the front hood, 0.24 mm for the engine lid, 0.07 mm for the fenders.
- Panel outlines (doors, hood, engine lid, windows, fender seams, headlamp and horn openings) are traced on the creases of the reference.
- The source photo shows the car from the front, so the rear of the reference is inferred, and its bumper hides the panel under the engine lid: the **rear apron is drawn**, not measured. Tail lamps, number-plate lamp and engine-lid handle follow photographs.

### Parts built from dimensions

Everything that is not a body surface is parametric geometry written in `model/fusca/`: wheels, 5.60-15 tyres with a narrow whitewall, hubcaps, brake drums; headlamps with ribbed lenses, turn signals, tail lamps, bumpers, handles, mirror, aerial, wipers; glass, rubber seals and bright mouldings; the platform with its tunnel and floor pans, the front axle with torsion-arm suspension and steering, gearbox, swing axles and rear suspension; the air-cooled flat-four with fan housing, generator, carburettor, distributor and exhaust; seats, dashboard, steering wheel, pedals, levers and linings.

- Overall dimensions, track, wheel and tyre sizes, steering angles, door opening, brake-drum size and engine bore and stroke come from the sources above.
- Sizes the data sheet does not give (the outline of the engine and gearbox, the tank, seat frames, lamp bodies, bracket shapes) are **estimates** read from photographs of 1962–1967 Beetles on Wikimedia Commons. Those photographs were consulted to read shapes and positions only; none is shipped, used as a texture or used as input to a generator.
- The engine of the previous model was derived from a CC BY-SA photograph. That mesh is gone; the engine is now original geometry and carries no share-alike obligation.

### Files

- `public/models/fusca.glb`: one named node per part (184), 532,235 triangles, 39 materials, no textures, 3.03 MB. It needs `EXT_meshopt_compression` and `KHR_mesh_quantization`, and uses `KHR_materials_clearcoat`, `KHR_materials_transmission` and `KHR_materials_ior`. Axes follow glTF: +Y up, +Z front, +X car left (driver, left-hand drive).
- `public/models/fusca-manifest.json`: for each part its id, group, Portuguese and English name and description, triangle count, bounds, pivot and axis, and the part it moves with (door, wheels, steering).
- `model/`: the generator. `model/data/` holds the fitted surfaces and the traced outlines.
- The reference mesh and the Blender work files stay on the lab machine (`/mnt/dados/tripo/fusca/`), not in git.

The model is **not** manufacturing CAD, and part names are descriptions, not replacement-part codes.

## Interface inspiration and scenery

[Ashe’s Model X Studio](https://github.com/ashemag/model-x-studio) was visually inspected as an interaction reference for orbit, isolation, and disassembly. The implementation is independent; no source code or asset was copied. The repository consulted did not present a code license.

Green geometric tiles, cobogós, and plaster texture were created locally in `public/scenery/`. `src/garage-floor.ts` generates the stone-floor texture and receives headlight lighting and vehicle shadows. No external photograph or additional scenery asset is used.

## Sound, lighting, and icons

The engine recording is **Dušan Oblak / Work With Sounds / Technical Museum of Slovenia**, from a 1984 Mexican Beetle 1600: [Wikimedia source](https://commons.wikimedia.org/wiki/File:WWS_VolkswagenBeetle8211engine.ogg), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The OGG and compatibility MP3 are local, uncut, and looped at 40% initial volume. Victor selected the recording and is not credited as its author. Command effects are documented in [SOUND-SOURCES.md](SOUND-SOURCES.md).

Lighting uses [Studio Small 09](https://polyhaven.com/a/studio_small_09) by Sergej Majboroda / Poly Haven, local 2K HDR, under [CC0](https://polyhaven.com/license). DM Sans and Manrope are under the SIL Open Font License; Lucide is ISC. No model extracted from a commercial game was used.
