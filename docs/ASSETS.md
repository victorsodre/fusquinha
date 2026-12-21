# Asset provenance and use

## Beetle model (since December 2026)

The car is a **1965 VW 1200 Sedan (Typ 11)** rebuilt part by part with AI. It replaces the previous BlenderKit model (Rodrigo Marini), which is no longer shipped.

### Official measurements

| Source | Used for | Link | Read on |
|---|---|---|---|
| Volkswagen Newsroom (Volkswagen AG), "Vehicle data Beetle (Käfer) 1200/1200L profile" | wheelbase 2,400 mm; length / width / height 4,070 / 1,540 / 1,500 mm | https://www.volkswagen-newsroom.com/en/vehicle-data-beetle-kaefer-12001200l-profile-19585 | 2026-12-20 |
| Volkswagen 1200 workshop manual, types 11/14/15, 1961–1965 (Volkswagen service information reprinted by Robert Bentley), "Technical Data" T-1 to T-6 | track 1,305 / 1,288 mm; 4J × 15 wheels, 5.60-15 tyres, rolling radius 309 mm; steering lock 34° inside / 28° outside, ratio 14.34, 2.6 turns; door opening ~80°; front lid rear-hinged, engine lid top-hinged; 230 mm brake drums; 1,192 cc engine, 77 × 64 mm | https://archive.org/details/robert-bentley-workshop-manual-volkswagen-1200-types-11-14-15 | 2026-12-20 |
| US patent 2,183,940, F. Porsche, "Vehicle wheel suspension" | torsion-bar trailing-arm principle (description only) | https://patents.google.com/patent/US2183940 | 2026-12-20 |

A copyrighted blueprint (getoutlines.com, 1965 Beetle 1300) was used **only to read relative positions**; it is not shipped and was not used as an image reference.

### Generation (Tripo Studio, private models on a paid plan)

- **Body:** official Volkswagen press photo "Käfer 1300 (1965)", image DB2007AU00446, © Volkswagen AG, "use for editorial purposes free of charge" (https://www.volkswagen-newsroom.com/en/images/detail/kaefer-1300-1965-12208). The 1965 body is the same for the 1200 and the 1300. The photo was only an input to Tripo (4K upscale → H3.5 image-to-model, 8K PBR texture, Ultra geometry, ~5 M triangles); it is not shipped. The model was segmented by Tripo into 69 parts; their labels were transferred to the unsegmented 8K mesh and grouped into named engineering parts.
- **Engine:** photo "VW Boxer 1192cm3" by Johannes Maximilian, Wikimedia Commons, **CC BY-SA 4.0** (https://commons.wikimedia.org/wiki/File:VW_Boxer_1192cm3.jpg), cropped to the engine and upscaled. The engine mesh is an adaptation of that photo and is shared under **CC BY-SA 4.0** with this attribution.
- Text-only generations of a wheel and of the engine were rejected (wrong tread, wrong engine) and are not used.

### Assembly in Blender (lab5090)

Scripts: `~/Code/tripo/fusca/blender/` (`assemble_body.py`, `f1_prepare.py`, `f2_paint.py`, `f3_finish.py`, `f4_fix.py`, `f5_engine_bay.py`, `f6_export.py`, `render_check.py`). Axes follow glTF: +Y up, +Z front, +X car left (driver, left-hand drive).

- Scale from the official wheelbase (2,400 mm); height corrected to 1,500 mm (factor 0.968). Result against the sheet: front track 1.301 m (1.305), rear 1.300 m (1.288), width 1.542 m (1.540), tyre diameter 0.636–0.643 m (0.643 from the tyre size), length 3.985 m (4.070, −2.1 %).
- Solar-yellow paint (EDBC28) baked into the base color only on painted parts, excluding dark and near-white texels (rubber, interior, chrome); the source photo is black and white.
- Pivots: door hinge at its front edge (vertical axis); front lid at its rear edge; wipers at their spindles (axis = windshield normal); wheels at their centres; steering wheel on its column axis.
- Engine envelope **0.74 × 0.56 × 0.56 m is an estimate** (the 1965 manual gives no overall engine size), placed behind the rear axle with its sump above the official 0.152 m ground clearance. The AI had filled the engine bay with guessed horizontal plates; those faces were removed (the real platform fork ends at the transaxle).
- **Not generated in this round:** transaxle, rear swing axles, exhaust and brake drums (no free reference photo good enough; text prompts failed). Rear seat bench and interior trim come from the body photo.

### Files

- `public/models/fusca.glb`: web version, ≤150k triangles and ≤10 MB, WebP textures (2K base color, 1K normal and roughness/metal).
- `public/models/fusca-manifest.json`: parts, pivots, axes, bounds and the measurement checks.
- Master (full resolution, 8K) and Blender files stay in the lab: `/mnt/dados/tripo/fusca/master/` (not in git).

The geometry is AI-generated: it is **not** manufacturing CAD and part names are descriptions, not replacement-part codes.

## Interface inspiration and scenery

[Ashe’s Model X Studio](https://github.com/ashemag/model-x-studio) was visually inspected as an interaction reference for orbit, isolation, and disassembly. The implementation is independent; no source code or asset was copied. The repository consulted did not present a code license.

Green geometric tiles, cobogós, and plaster texture were created locally in `public/scenery/`. `src/garage-floor.ts` generates the stone-floor texture and receives headlight lighting and vehicle shadows. No external photograph or additional scenery asset is used.

## Sound, lighting, and icons

The engine recording is **Dušan Oblak / Work With Sounds / Technical Museum of Slovenia**, from a 1984 Mexican Beetle 1600: [Wikimedia source](https://commons.wikimedia.org/wiki/File:WWS_VolkswagenBeetle8211engine.ogg), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The OGG and compatibility MP3 are local, uncut, and looped at 40% initial volume. Victor selected the recording and is not credited as its author. Command effects are documented in [SOUND-SOURCES.md](SOUND-SOURCES.md).

Lighting uses [Studio Small 09](https://polyhaven.com/a/studio_small_09) by Sergej Majboroda / Poly Haven, local 2K HDR, under [CC0](https://polyhaven.com/license). DM Sans and Manrope are under the SIL Open Font License; Lucide is ISC. No model extracted from a commercial game was used.
