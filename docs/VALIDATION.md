# Local validation — Fusquinha

Validated on 2026-12-21 with the Tripo-generated 1965 VW 1200 (28 named parts).

- `npm test`: 12 tests passed. They cover catalog integrity (25–35 English-named parts with pivots, +Z front, nothing under the floor), the official 1965 sheet (wheelbase 2.400 m, front track within 3 %, height 1.500 m, 0.643 m tyres on the ground), non-overlapping disassembly slots, camera framing in three aspect ratios, engine-motion limits, driver door hinge and the official ~80° opening, no-slip wheel rolling (angle = distance / 0.309 m), steering lock 34° / 28° with the inside wheel always turning more and 2.47 turns lock to lock (official 2.6, ratio 14.34), the maneuver never steering while rolling, and sound-loop durations.
- `npm run build`: TypeScript and production build passed; the 3D scene loads as a separate module.
- `scripts/browser-check.js`: 21 checks passed in Chrome (headless, Playwright) with no runtime errors: load, HDRI lighting, cached contact shadows, catalog, ignition and sound, bounded vibration, mute, audio loop, engine stop, group and piece isolation, zoom, full disassembly, keyboard slider, labels, reassembly, search, credits, reduced motion, mobile and landscape.
- `scripts/accessories-check.js`: checks passed for headlights, driver door (1.3963 rad), wipers, the new maneuver (steer, then roll and return), hazards, global mute, reduced motion, disassembly after opening the door and mobile controls.
- judg3d 0.2.0 with the `web-commerce` profile (the CI gate): **PASSED, 0 errors**, 30 warnings (28 runtime-generated tangent spaces and 2 WebP colour-space notes).
- Web GLB: 144,591 triangles, 7.15 MB, 28 draw calls, 3 materials.

Blender checks on the lab (`/mnt/dados/tripo/fusca/blender/*.log`): the engine crosses no other part (BVH overlap 0 after the guessed engine-bay plates were removed); the doors only touch the body along their cut edges (they come from one mesh). Measurements against the official sheet are in [ASSETS.md](ASSETS.md).

Mobile verification uses a browser viewport, not a physical device. The parts are AI-generated geometry scaled to official data, not manufacturing documentation.

![Assembled render](images/tripo-montado.jpg)
![Exploded render](images/tripo-explodido.jpg)
![Maneuver in the app](images/manobra.jpg)
