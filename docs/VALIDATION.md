# Local validation — Fusquinha

Validated on 2026-12-29 with the code-built 1965 VW 1200 (184 named parts).

- `npm test`: 30 tests passed. They cover the catalog (184 parts, each with an English id, both names, a sentence about the real part and a pivot; nine groups; nothing under the floor; +Y up, +Z front, +X the driver side), the official 1965 sheet within 1 % (wheelbase, tracks, length, width, height, tyres on the ground), the disassembly layout (a distinct slot for every part in every picture proportion, assemblies kept together, left and right mirrored, no two parts pushed into each other, camera framing on desktop, portrait and landscape, labels that never overlap), the display plates, and the moving parts: every rig set complete, the driver door hinged at the front and opening 80°, wheels rolling without slipping (angle = distance / 0.309 m), steering about an inclined kingpin with the official 34° / 28° lock and 14.34 ratio, the maneuver never steering while rolling, fan and pulley axes with the fan turning 1.8 times per crankshaft turn, and the sound-loop durations.
- `npm run build`: TypeScript and the production build passed; the 3D scene loads as a separate module (626 kB, 165 kB gzipped).
- `scripts/browser-check.js`: 22 checks passed in Chrome (headless, WebGL on an NVIDIA RTX 5090 through ANGLE) with no runtime errors: load, studio lighting, cached contact shadows, complete desktop catalog, ignition and sound, bounded vibration, mute, audio loop, pulleys and fan turning, engine stop, group isolation, piece isolation and its text, zoom, full disassembly, keyboard slider, labels, reassembly, search, credits and attribution order, reduced motion, mobile and landscape.
- `scripts/accessories-check.js`: 8 checks passed: headlights, driver door, wipers, hazards, global mute, reduced motion, reassembly after opening the door and mobile controls.
- judg3d 0.1.0 with the `web-commerce` profile (the CI gate, run locally with the pinned gate script): **PASSED, 0 errors, 0 warnings**.
- Web GLB: 184 named nodes, 532,235 triangles, 436 draw calls, 39 materials, no textures, 3.03 MB.

Measured on the published model against the official sheet: length 4.070 m (4.070), width 1.542 m (1.540), height 1.499 m (1.500), wheelbase 2.400 m (2.400), track 1.305 m front and 1.288 m rear (1.305 / 1.288), tyre diameter 0.643 m (0.643 from the tyre size).

Checks on the generator (Blender 5.3 on the lab machine): the body surfaces stay within 0.25 mm rms of the smooth skin of the shape reference (0.18 mm front hood, 0.24 mm engine lid, 0.07 mm fenders); the body, the running gear, the engine and the interior were rendered together, assembled and taken apart, and with the body hidden to look at what is under it. Sources and measurements are in [ASSETS.md](ASSETS.md).

Mobile verification uses a browser viewport, not a physical device, and the frame rate was not measured on a phone: the model has 3.7 times the triangles and about 15 times the draw calls of the previous one. The parts are built from official overall dimensions and from estimates read on photographs; they are not manufacturing documentation.

![The model rendered in Blender](images/modelo-montado.jpg)
![Disassembled by group in the app](images/modelo-desmontado.jpg)
![Every part laid out in the app](images/modelo-pecas.jpg)
![Maneuver in the app](images/manobra.jpg)
