import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { PerspectiveCamera, Vector3 } from 'three';
import { groups, type Manifest } from './catalog.ts';
import { assemblyOffset, boardCenter, createLayout, explodedBoxes, explodedCenter, fitDistance, labelAnchor, spreadLabels, viewDirection, viewDistance, viewRise } from './layout.ts';
import { rigMembers, rigSets } from './vehicle-rig.ts';

const manifest = JSON.parse(readFileSync(new URL('../public/models/fusca-manifest.json', import.meta.url), 'utf8')) as Manifest;
const byId = new Map(manifest.objects.map(piece => [piece.id, piece]));
const aspects = [16 / 9, 4 / 3, 390 / 560, 844 / 290];

test('full disassembly assigns every piece a distinct non-overlapping slot, whatever the picture proportions', () => {
  for (const aspect of [undefined, ...aspects]) {
    const layout = createLayout(manifest.objects, aspect);
    assert.equal(layout.slots.length, manifest.objects.length);
    for (let i = 0; i < layout.slots.length; i++) {
      const a = layout.slots[i];
      assert.ok(a.offset.every(Number.isFinite));
      assert.ok(a.x >= -1e-8 && a.x + a.width <= layout.width + 1e-8 && a.y >= -1e-8 && a.y + a.height <= layout.height + 1e-8, `${a.id} is on the board`);
      for (let j = i + 1; j < layout.slots.length; j++) {
        const b = layout.slots[j];
        const overlap = a.x < b.x + b.width - 1e-8 && a.x + a.width > b.x + 1e-8
          && a.y < b.y + b.height - 1e-8 && a.y + a.height > b.y + 1e-8;
        assert.equal(overlap, false, `${a.id} overlaps ${b.id}`);
      }
    }
  }
});

test('the board takes the proportions of the picture and the camera covers it', () => {
  for (const aspect of aspects) {
    const { width, height, slots } = createLayout(manifest.objects, aspect);
    const d = viewDistance(width, height, aspect);
    const availableHeight = 2 * (d - 2) * Math.tan(36 * Math.PI / 360);
    assert.ok(availableHeight >= height);
    assert.ok(availableHeight * aspect >= width);
    assert.ok(width / height > aspect * .7 && width / height < aspect * 1.45, `board ${width.toFixed(1)} × ${height.toFixed(1)} m for a ${aspect.toFixed(2)} picture`);
    // rows are centred: the board is as far from its left edge as from its right one
    const left = Math.min(...slots.map(slot => slot.x)), right = Math.max(...slots.map(slot => slot.x + slot.width));
    assert.ok(Math.abs(left - (width - right)) < 1e-6);
  }
  const tall = createLayout(manifest.objects, 390 / 542), wide = createLayout(manifest.objects, 16 / 9);
  assert.ok(viewDistance(tall.width, tall.height, 390 / 542) < viewDistance(wide.width, wide.height, 390 / 542) * .85, 'a phone held upright sees the parts larger on its own board');
});

test('with controls over the top of the picture, the board and the exploded drawing stay below them', () => {
  const reserve = .3, tangent = Math.tan(36 * Math.PI / 360);
  const side = new Vector3().crossVectors(new Vector3(0, 1, 0), viewDirection).normalize(), upward = new Vector3().crossVectors(viewDirection, side);
  for (const aspect of aspects) {
    const layout = createLayout(manifest.objects, aspect);
    const board = manifest.objects.map((piece, index) => {
      const offset = new Vector3(...layout.slots.find(slot => slot.id === piece.id)!.offset);
      return { id: piece.id, index, min: new Vector3(...piece.min).add(offset), max: new Vector3(...piece.max).add(offset) };
    });
    const views = [
      { boxes: explodedBoxes(manifest.objects), center: explodedCenter, distance: fitDistance(explodedBoxes(manifest.objects), explodedCenter, viewDirection, aspect, 36, .86, .86 * (1 - reserve)) },
      { boxes: board, center: boardCenter, distance: viewDistance(layout.width, layout.height / (1 - reserve), aspect) },
    ];
    for (const { boxes, center, distance } of views) {
      const target = center.clone().addScaledVector(upward, viewRise(reserve, distance));
      assert.ok(Math.abs(viewRise(reserve, distance) - reserve * distance * tangent) < 1e-12);
      const camera = new PerspectiveCamera(36, aspect, .015, 250);
      camera.position.copy(target).addScaledVector(viewDirection, distance); camera.lookAt(target); camera.updateMatrixWorld(); camera.updateProjectionMatrix();
      for (const box of boxes) for (let i = 0; i < 8; i++) {
        const point = new Vector3(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).project(camera);
        assert.ok(point.y <= 1 - 2 * reserve + .02 && point.y >= -1 && Math.abs(point.x) <= 1, `${box.id} is below the controls and inside the picture at aspect ${aspect.toFixed(2)} (${point.x.toFixed(2)}, ${point.y.toFixed(2)})`);
      }
    }
  }
});

test('the exploded drawing keeps assemblies together and mirrors left and right', () => {
  for (const piece of manifest.objects) {
    const offset = assemblyOffset(piece);
    assert.ok(offset.toArray().every(Number.isFinite), `${piece.id}: finite offset`);
    assert.ok(piece.min[1] + offset.y > -.005, `${piece.id} must not go under the floor`);
    const twin = byId.get(piece.id.endsWith('_left') ? piece.id.replace(/_left$/, '_right') : piece.id.replace(/_left_/, '_right_'));
    if (twin && twin !== piece && piece.id.includes('_left')) {
      const mirrored = assemblyOffset(twin);
      assert.ok(Math.abs(mirrored.x + offset.x) < 1e-9 && Math.abs(mirrored.y - offset.y) < 1e-9 && Math.abs(mirrored.z - offset.z) < 1e-9, `${piece.id} and ${twin.id} leave as mirror images`);
    }
  }
  // what moves together in the car leaves together, except the door card, which comes off its door
  for (const master of Object.keys(rigSets).filter(id => !id.startsWith('wheel_'))) {
    const home = assemblyOffset(byId.get(master)!);
    for (const id of rigMembers(manifest.objects, master)) {
      if (id.startsWith('door_card') || id.startsWith('brake_plate')) continue;
      assert.ok(assemblyOffset(byId.get(id)!).distanceTo(home) < 1e-9, `${id} leaves with ${master}`);
    }
  }
  // on each axle the parts come off in the order they are fitted, on one line
  for (const corner of ['front_left', 'front_right', 'rear_left', 'rear_right']) {
    const row = ['brake_plate', 'brake_drum', 'tyre', 'wheel', 'hubcap'].map(name => assemblyOffset(byId.get(`${name}_${corner}`)!));
    for (let i = 1; i < row.length; i++) {
      assert.ok(Math.abs(row[i].x) > Math.abs(row[i - 1].x) + .2, `${corner}: parts fan out along the axle`);
      assert.ok(row[i].y === row[0].y && row[i].z === row[0].z, `${corner}: parts stay on the axle line`);
    }
  }
});

test('exploding never pushes two parts into each other', () => {
  const boxes = explodedBoxes(manifest.objects);
  const shared = (a: { min: Vector3; max: Vector3 }, b: { min: Vector3; max: Vector3 }) => (['x', 'y', 'z'] as const).reduce((volume, k) => volume * Math.max(0, Math.min(a.max[k], b.max[k]) - Math.max(a.min[k], b.min[k])), 1);
  const home = manifest.objects.map(piece => ({ min: new Vector3(...piece.min), max: new Vector3(...piece.max) }));
  const size = (box: { min: Vector3; max: Vector3 }) => (box.max.x - box.min.x) * (box.max.y - box.min.y) * (box.max.z - box.min.z);
  const clashes: string[] = [];
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const after = shared(boxes[i], boxes[j]), before = shared(home[i], home[j]);
    // boxes of curved parts already share room in the car: only what gets clearly worse counts
    if (after > before + 1e-9 && after > .2 * Math.min(size(home[i]), size(home[j]))) clashes.push(`${boxes[i].id} × ${boxes[j].id}`);
  }
  assert.deepEqual(clashes, []);
});

test('the camera frames the whole exploded drawing on desktop, portrait and landscape', () => {
  const boxes = explodedBoxes(manifest.objects);
  for (const aspect of aspects) for (const direction of [viewDirection, new Vector3(6.6, 3.4, 2.6).normalize()]) {
    const distance = fitDistance(boxes, explodedCenter, direction, aspect);
    assert.ok(distance > 5 && distance < 40, `distance ${distance} at aspect ${aspect}`);
    const camera = new PerspectiveCamera(36, aspect, .015, 250);
    camera.position.copy(explodedCenter).addScaledVector(direction, distance); camera.lookAt(explodedCenter); camera.updateMatrixWorld(); camera.updateProjectionMatrix();
    let reach = 0;
    for (const box of boxes) for (let i = 0; i < 8; i++) {
      const point = new Vector3(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).project(camera);
      assert.ok(Math.abs(point.x) <= .87 && Math.abs(point.y) <= .87 && point.z < 1, `${box.id} is inside the picture at aspect ${aspect.toFixed(2)}`);
      reach = Math.max(reach, Math.abs(point.x), Math.abs(point.y));
    }
    assert.ok(reach > .84, 'the drawing fills the picture');
  }
});

test('each group label points at a main piece on the camera side, and labels never overlap', () => {
  const anchors = groups.map(group => labelAnchor(manifest.objects.filter(piece => piece.group === group.id)));
  for (const [index, anchor] of anchors.entries()) assert.ok(anchor, `the group ${groups[index].id} has a piece for its label`);
  const anchor = (group: string) => anchors[groups.findIndex(item => item.id === group)]!.id;
  assert.equal(anchor('body'), 'body_shell');
  assert.equal(anchor('doors'), 'door_left');
  assert.match(anchor('wheels'), /^tyre_front_left$/);
  assert.equal(labelAnchor([]), undefined);
  // nine labels thrown on the same spot end up apart and inside the picture
  for (const [width, height] of [[1100, 640], [390, 520]]) {
    const labels = spreadLabels(groups.map(() => ({ x: width / 2, y: height / 2, w: 128, h: 30 })), width, height);
    for (let i = 0; i < labels.length; i++) {
      const a = labels[i];
      assert.ok(a.x - a.w / 2 >= 0 && a.x + a.w / 2 <= width && a.y - a.h / 2 >= 0 && a.y + a.h / 2 <= height, 'label inside the picture');
      for (let j = i + 1; j < labels.length; j++) {
        const b = labels[j];
        assert.ok(Math.abs(a.x - b.x) >= (a.w + b.w) / 2 || Math.abs(a.y - b.y) >= (a.h + b.h) / 2, `labels ${i} and ${j} overlap`);
      }
    }
  }
  const apart = [{ x: 100, y: 100, w: 80, h: 30 }, { x: 400, y: 300, w: 80, h: 30 }];
  assert.deepEqual(spreadLabels(apart.map(label => ({ ...label })), 800, 600), apart, 'labels that do not touch stay where they are');
});
