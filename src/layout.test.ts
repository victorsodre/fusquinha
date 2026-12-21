import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { assertManifest, type Manifest } from './catalog.ts';
import { createLayout, viewDistance } from './layout.ts';

const manifest = JSON.parse(readFileSync(new URL('../public/models/fusca-manifest.json', import.meta.url), 'utf8')) as Manifest;

test('every catalog piece has finite geometry and a unique identity', () => {
  assertManifest(manifest);
  assert.ok(manifest.objects.length >= 25 && manifest.objects.length <= 35, 'the plan is 25 to 35 named parts');
  assert.throws(() => assertManifest({ objects: [manifest.objects[0], manifest.objects[0]] }));
});

test('parts have English names, a pivot and sit on the ground in glTF axes', () => {
  for (const piece of manifest.objects) {
    assert.match(piece.id, /^[a-z][a-z0-9_]*$/, `${piece.id} must be an English snake_case name`);
    assert.ok(piece.pivot && piece.pivot.every(Number.isFinite), `${piece.id} needs a pivot`);
    assert.ok(piece.min[1] > -.02, `${piece.id} must not sink under the floor`);
  }
  const front = manifest.objects.find(p => p.id === 'bumper_front')!, rear = manifest.objects.find(p => p.id === 'bumper_rear')!;
  assert.ok(front.center[2] > 0 && rear.center[2] < 0, '+Z is the front of the car');
});

test('full disassembly assigns every piece a distinct non-overlapping slot', () => {
  const layout = createLayout(manifest.objects);
  assert.equal(layout.slots.length, manifest.objects.length);
  for (let i = 0; i < layout.slots.length; i++) {
    const a = layout.slots[i];
    assert.ok(a.offset.every(Number.isFinite));
    for (let j = i + 1; j < layout.slots.length; j++) {
      const b = layout.slots[j];
      const overlap = a.x < b.x + b.width - 1e-8 && a.x + a.width > b.x + 1e-8
        && a.y < b.y + b.height - 1e-8 && a.y + a.height > b.y + 1e-8;
      assert.equal(overlap, false, `${a.id} overlaps ${b.id}`);
    }
  }
});

test('camera covers the complete layout on desktop, portrait and landscape', () => {
  const { width, height } = createLayout(manifest.objects);
  for (const aspect of [16 / 9, 390 / 560, 844 / 290]) {
    const d = viewDistance(width, height, aspect);
    const availableHeight = 2 * (d - 2) * Math.tan(36 * Math.PI / 360);
    assert.ok(availableHeight >= height);
    assert.ok(availableHeight * aspect >= width);
  }
});
