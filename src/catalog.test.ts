import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { assertManifest, groups, type Manifest } from './catalog.ts';
import { localGroups, localInfo, localPiece } from './i18n.ts';

const manifest = JSON.parse(readFileSync(new URL('../public/models/fusca-manifest.json', import.meta.url), 'utf8')) as Manifest;
const byId = new Map(manifest.objects.map(piece => [piece.id, piece]));

test('the catalog is valid and holds 100 to 220 named parts', () => {
  assertManifest(manifest);
  assert.ok(manifest.objects.length >= 100 && manifest.objects.length <= 220, `the plan is 100 to 220 named parts, found ${manifest.objects.length}`);
  assert.throws(() => assertManifest({ objects: [manifest.objects[0], manifest.objects[0]] }), 'a repeated id is refused');
  assert.throws(() => assertManifest({ objects: [{ ...manifest.objects[0], labelEn: undefined }] }), 'a part without its English name is refused');
});

test('every part has an English snake_case id, both names, a sentence about it and a pivot', () => {
  for (const piece of manifest.objects) {
    assert.match(piece.id, /^[a-z][a-z0-9]*(_[a-z0-9]+)*$/, `${piece.id} must be an English snake_case name`);
    assert.ok(piece.label.trim() && piece.labelEn.trim(), `${piece.id} needs a name in Portuguese and in English`);
    assert.ok(piece.info?.trim() && piece.infoEn?.trim(), `${piece.id} needs its sentence in Portuguese and in English`);
    assert.ok(piece.pivot && piece.pivot.length === 3 && piece.pivot.every(Number.isFinite), `${piece.id} needs a pivot`);
    assert.ok(Number.isInteger(piece.faces) && piece.faces > 0, `${piece.id} needs geometry`);
    assert.ok(piece.center.every((value, i) => value >= piece.min[i] - 1e-6 && value <= piece.max[i] + 1e-6), `${piece.id}: centre inside its box`);
    if (piece.axis) assert.ok(Math.abs(Math.hypot(...piece.axis) - 1) < 1e-3, `${piece.id}: the axis is a unit vector`);
  }
  if (manifest.triangles !== undefined) assert.equal(manifest.objects.reduce((sum, piece) => sum + piece.faces, 0), manifest.triangles, 'the triangle count of the header matches the parts');
});

test('nothing sinks under the floor, and the axes are +Y up, +Z front, +X the driver side', () => {
  for (const piece of manifest.objects) assert.ok(piece.min[1] > -.005, `${piece.id} must not sink under the floor (${piece.min[1]})`);
  assert.ok(byId.get('hood_front')!.center[2] > .5 && byId.get('engine_lid')!.center[2] < -.5, '+Z is the front of the car');
  assert.ok(byId.get('door_left')!.center[0] > 0 && byId.get('door_right')!.center[0] < 0, '+X is the left of the car');
  assert.ok(byId.get('steering_wheel')!.center[0] > 0, 'left-hand drive');
  assert.ok(byId.get('body_shell')!.max[1] > 1.3, '+Y is up');
});

test('all nine groups have parts', () => {
  for (const group of groups) {
    const count = manifest.objects.filter(piece => piece.group === group.id).length;
    assert.ok(count > 0, `the group ${group.id} (${group.name}) has no parts in the catalog`);
  }
});

test('the group texts exist in both languages and do not say how the parts were made', () => {
  const pt = localGroups('pt-BR'), en = localGroups('en');
  assert.deepEqual(pt.map(group => group.id), ['body', 'doors', 'glass', 'interior', 'engine', 'mechanical', 'wheels', 'chassis', 'trim']);
  assert.deepEqual(pt.map(group => group.name), ['Carroceria', 'Portas', 'Vidros', 'Interior e painel', 'Motor boxer', 'Câmbio, suspensão e freios', 'Rodas e pneus', 'Plataforma', 'Faróis e acabamentos']);
  for (const [index, group] of pt.entries()) {
    const other = en[index];
    assert.equal(other.id, group.id);
    for (const text of [group.name, group.subtitle, group.description, group.working, other.name, other.subtitle, other.description, other.working]) {
      assert.ok(text.trim().length > 3);
      assert.doesNotMatch(text, /\bIA\b|\bAI\b|Tripo|intelig[êe]ncia artificial|artificial intelligence|gerad[oa]s? por|generated/i);
    }
    assert.notEqual(other.description, group.description, `${group.id} needs its own English text`);
  }
  const engine = pt.find(group => group.id === 'engine')!;
  assert.match(engine.description, /1\.192 cm³/); assert.match(engine.description, /34 cv/); assert.match(engine.description, /escapamento/);
});

test('part names and sentences follow the interface language', () => {
  const door = byId.get('door_left')!;
  assert.equal(localPiece(door, 'pt-BR'), door.label);
  assert.equal(localPiece(door, 'en'), door.labelEn);
  assert.notEqual(door.label, door.labelEn);
  assert.equal(localInfo(door, 'pt-BR'), door.info);
  assert.equal(localInfo(door, 'en'), door.infoEn);
  assert.equal(localPiece({ label: 'Peça', labelEn: '' }, 'en'), 'Peça', 'a missing translation falls back to Portuguese');
  assert.equal(localInfo({}, 'en'), '');
});
