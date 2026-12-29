import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { Vector3 } from 'three';
import {
  driverDoorId, wiperIds, headlightIds, headlightBowlIds, frontIndicatorIds, rearIndicatorIds, frontWheelIds, rearWheelIds, knuckleIds, steeringWheelId,
  rigSets, rigMembers, engineShafts, maxDoorAngle, rotateAboutHinge, swingSign, wheelSpin, ackermann, steeringWheelAngle, maneuverPose,
  ROLLING_RADIUS, WHEELBASE, TRACK_FRONT, MAX_INNER_LOCK, MAX_OUTER_LOCK, STEERING_RATIO, MANEUVER_CYCLE, CRANK_CYCLE,
} from './vehicle-rig.ts';
import type { Manifest, Piece } from './catalog.ts';

const manifest = JSON.parse(readFileSync(new URL('../public/models/fusca-manifest.json', import.meta.url), 'utf8')) as Manifest;
const byId = new Map(manifest.objects.map(piece => [piece.id, piece]));
const deg = (r: number) => r * 180 / Math.PI;
const missing = (ids: string[]) => ids.filter(id => !byId.has(id));
const piece = (id: string): Piece => { const found = byId.get(id); assert.ok(found, `Missing catalog piece: ${id}`); return found; };
const TRACK_REAR = 1.288, HEIGHT = 1.5, TYRE_DIAMETER = .643;   // official 1965 sheet, m

test('doors, wheels, knuckles and the steering wheel exist with a pivot and an axis', () => {
  const masters = [driverDoorId, ...frontWheelIds, ...rearWheelIds, ...knuckleIds, steeringWheelId];
  assert.equal(new Set(masters).size, masters.length);
  assert.deepEqual(missing(masters), [], 'moving pieces missing from the catalog');
  for (const id of masters) {
    const part = piece(id);
    assert.ok(part.pivot?.every(Number.isFinite), `${id} needs a pivot`);
    assert.ok(part.axis && Math.abs(Math.hypot(...part.axis) - 1) < 1e-3, `${id} needs a unit axis`);
  }
  for (const id of [driverDoorId, steeringWheelId]) assert.ok(piece(id).center[0] > 0, 'the driver sits on the car left, +X (left-hand drive)');
});

test('lamps, lenses, wipers and display plates are in the catalog', () => {
  const trim = [...headlightIds, ...headlightBowlIds, ...frontIndicatorIds, ...rearIndicatorIds, ...wiperIds, 'plate_front', 'plate_rear'];
  assert.deepEqual(missing(trim), [], 'trim pieces missing from the catalog');
  for (const id of [...headlightIds, ...frontIndicatorIds]) assert.ok(piece(id).center[2] > 1.2, `${id} is at the front`);
  for (const id of rearIndicatorIds) assert.ok(piece(id).center[2] < -1.5, `${id} is at the rear`);
  for (const ids of [headlightIds, frontIndicatorIds, rearIndicatorIds, wiperIds]) assert.ok(piece(ids[0]).center[0] > piece(ids[1]).center[0], `${ids[0]} is on the left of ${ids[1]}`);
  for (const id of wiperIds) {
    const wiper = piece(id);
    assert.ok(wiper.pivot && wiper.axis, `${id} needs its spindle (pivot and axis)`);
    assert.ok(wiper.axis![2] > .3 && wiper.axis![1] > .3, `${id}: the spindle follows the windshield normal, forwards and up`);
  }
  assert.ok(piece('plate_front').center[2] > 1.7 && piece('plate_rear').center[2] < -1.7);
});

test('every rig set is complete and turns about a master with pivot and axis', () => {
  for (const [master, least] of Object.entries(rigSets)) {
    const members = rigMembers(manifest.objects, master);
    assert.deepEqual(least.filter(id => !members.includes(id)), [], `pieces missing from the set of ${master}`);
  }
  for (const part of manifest.objects) {
    if (!part.rig) continue;
    assert.ok(part.rig in rigSets, `${part.id} is tagged with ${part.rig}, which the app does not move`);
    const master = piece(part.rig);
    assert.ok(master.pivot && master.axis, `${part.rig} needs pivot and axis to move ${part.id}`);
  }
});

test('whatever sits inside the driver door opens with it', () => {
  const door = piece(driverDoorId);
  const inside = manifest.objects.filter(part => part.center.every((value, i) => value >= door.min[i] - .02 && value <= door.max[i] + .02));
  assert.deepEqual(inside.filter(part => part.id !== driverDoorId && part.rig !== driverDoorId).map(part => part.id), [], 'pieces left behind when the door opens');
});

test('each wheel set turns about one axle, and the brake plates do not spin', () => {
  for (const master of [...frontWheelIds, ...rearWheelIds]) {
    const hub = piece(master);
    assert.ok(Math.abs(Math.abs(hub.axis![0]) - 1) < 1e-6, `${master}: the axle runs across the car`);
    for (const id of rigMembers(manifest.objects, master)) {
      const part = piece(id);
      assert.ok(Math.hypot(part.pivot![1] - hub.pivot![1], part.pivot![2] - hub.pivot![2]) < 1e-4, `${id} shares the axle of ${master}`);
    }
    const corner = master.replace('wheel_', '');
    assert.notEqual(piece(`brake_plate_${corner}`).rig, master, `the brake plate of ${corner} stays still while the wheel rolls`);
  }
});

test('the model matches the official 1965 sheet within 1 %', () => {
  const hub = (id: string) => piece(id).pivot!;
  const [fl, fr, rl, rr] = [...frontWheelIds, ...rearWheelIds].map(hub);
  const wheelbase = (fl[2] + fr[2] - rl[2] - rr[2]) / 2;
  assert.ok(Math.abs(wheelbase - WHEELBASE) < .002, `wheelbase ${wheelbase} m, official 2.400 m`);
  assert.ok(Math.abs(fl[2] - fr[2]) < 1e-4 && Math.abs(rl[2] - rr[2]) < 1e-4, 'the axles are square to the car');
  const front = fl[0] - fr[0], rear = rl[0] - rr[0];
  assert.ok(Math.abs(front - TRACK_FRONT) / TRACK_FRONT < .01, `front track ${front} m, official 1.305 m`);
  assert.ok(Math.abs(rear - TRACK_REAR) / TRACK_REAR < .01, `rear track ${rear} m, official 1.288 m`);
  const roof = piece('body_shell').max[1];
  assert.ok(Math.abs(roof - HEIGHT) / HEIGHT < .01, `height ${roof} m, official 1.500 m`);
  for (const master of [...frontWheelIds, ...rearWheelIds]) {
    const tyre = piece(master.replace('wheel_', 'tyre_')), diameter = tyre.max[1] - tyre.min[1];
    assert.ok(Math.abs(diameter - TYRE_DIAMETER) / TYRE_DIAMETER < .01, `${tyre.id}: diameter ${diameter} m, official 0.643 m`);
    assert.ok(Math.abs(tyre.max[2] - tyre.min[2] - diameter) < .002, `${tyre.id} is round`);
    assert.ok(Math.abs(tyre.min[1]) < .003, `${tyre.id} rests on the ground (${tyre.min[1]})`);
    assert.ok(Math.abs(tyre.center[1] - hub(master)[1]) < .002 && Math.abs(tyre.center[2] - hub(master)[2]) < .002, `${tyre.id} is centred on its hub`);
  }
});

test('the driver door is on +X, hinged at the front, swings outwards 80° and returns', () => {
  const door = piece(driverDoorId);
  // the catalog rounds its vectors: the hinge axis is made exactly unit, as the rig does
  const pivot = new Vector3(...door.pivot!), axis = new Vector3(...door.axis!).normalize(), closed = new Vector3(...door.center);
  assert.ok(closed.x > 0 && pivot.x > 0, 'driver side is +X');
  assert.ok(pivot.z > door.center[2] && pivot.z > door.max[2] - .05, 'the hinge is on the front edge');
  assert.ok(Math.abs(axis.y) > .98, 'the hinge line is upright');
  const sign = swingSign(closed, pivot, axis, new Vector3(1, 0, 0));
  const open = rotateAboutHinge(closed, pivot, axis, sign * maxDoorAngle);
  assert.ok(open.x > closed.x + .2, 'opens away from the car');
  assert.ok(Math.abs(open.distanceTo(pivot) - closed.distanceTo(pivot)) < 1e-10);
  assert.ok(rotateAboutHinge(open, pivot, axis, -sign * maxDoorAngle).distanceTo(closed) < 1e-10);
  assert.ok(Math.abs(deg(maxDoorAngle) - 80) < 1e-9, 'official opening angle, approx. 80°');
  // every member of the set clears the body: no part of the open door ends up further in than the hinge line
  for (const id of rigMembers(manifest.objects, driverDoorId)) {
    const part = piece(id);
    const moved = rotateAboutHinge(new Vector3(...part.center), pivot, axis, sign * maxDoorAngle);
    assert.ok(moved.x > pivot.x - .08, `${id} swings out with the door (x ${moved.x.toFixed(3)})`);
  }
});

test('the front wheels steer about an inclined kingpin without leaving the ground', () => {
  for (const [index, id] of knuckleIds.entries()) {
    const knuckle = piece(id), hub = piece(frontWheelIds[index]);
    const pivot = new Vector3(...knuckle.pivot!), axis = new Vector3(...knuckle.axis!).normalize(), center = new Vector3(...hub.pivot!);
    if (axis.y < 0) axis.negate();
    const outward = Math.sign(center.x);
    assert.ok(axis.y > .98, `${id}: the kingpin is close to upright`);
    assert.ok(axis.x * outward < 0 && deg(Math.asin(Math.abs(axis.x))) < 9, `${id}: the top of the kingpin leans in towards the car`);
    assert.ok(Math.abs(pivot.x) < Math.abs(center.x) && Math.abs(center.x) - Math.abs(pivot.x) < .15, `${id}: the kingpin passes just inboard of the wheel`);
    assert.ok(Math.abs(pivot.z - center.z) < .05 && Math.abs(pivot.y - center.y) < .08, `${id}: the kingpin crosses the axle line`);
    for (const lock of [-MAX_INNER_LOCK, MAX_INNER_LOCK]) {
      const steered = rotateAboutHinge(center, pivot, axis, lock);
      assert.ok(Math.abs(steered.y - center.y) < .004, `${id}: the wheel centre stays at its height at full lock`);
      assert.ok(steered.distanceTo(center) < .12, `${id}: the wheel swivels in place`);
    }
  }
});

test('the engine shafts have their axes and the fan runs 1.8 times faster than the crankshaft', () => {
  assert.deepEqual(missing(engineShafts.map(([id]) => id)), [], 'engine shafts missing from the catalog');
  for (const [id] of engineShafts) {
    const shaft = piece(id);
    assert.ok(shaft.pivot && shaft.axis && Math.abs(Math.abs(shaft.axis[2]) - 1) < 1e-3, `${id} turns about an axis along the car`);
  }
  const ratio = Object.fromEntries(engineShafts);
  assert.equal(ratio.engine_crank_pulley, 1);
  assert.equal(ratio.engine_fan, 1.8); assert.equal(ratio.engine_generator_pulley, 1.8);
  assert.ok(Math.abs(piece('engine_fan').pivot![0] - piece('engine_generator_pulley').pivot![0]) < 1e-3 && Math.abs(piece('engine_fan').pivot![1] - piece('engine_generator_pulley').pivot![1]) < 1e-3, 'fan and generator pulley share one shaft');
  for (const [, turns] of engineShafts) assert.ok(Math.abs(CRANK_CYCLE * turns / (Math.PI * 2) - Math.round(CRANK_CYCLE * turns / (Math.PI * 2))) < 1e-9, 'every shaft is back in place when the crank angle wraps');
});

test('wheels roll without slipping: one turn per 2πr of travel', () => {
  assert.ok(Math.abs(wheelSpin(2 * Math.PI * ROLLING_RADIUS) - 2 * Math.PI) < 1e-12);
  assert.equal(wheelSpin(0), 0);
  assert.ok(wheelSpin(-.4) < 0);
  // contact point speed equals travel speed: r * dθ = ds
  for (const ds of [.01, .1, .4]) assert.ok(Math.abs(ROLLING_RADIUS * wheelSpin(ds) - ds) < 1e-12);
  assert.ok(ROLLING_RADIUS < TYRE_DIAMETER / 2 && ROLLING_RADIUS > TYRE_DIAMETER / 2 * .93, 'the loaded tyre rolls on a slightly smaller radius');
});

test('steering follows the official lock angles and ratio', () => {
  const left = ackermann(1), right = ackermann(-1);
  assert.ok(Math.abs(left.left - MAX_INNER_LOCK) < 1e-12, 'left turn: left wheel is inside, 34°');
  assert.ok(Math.abs(left.right - MAX_OUTER_LOCK) < 1e-12, 'left turn: right wheel is outside, 28°');
  assert.ok(Math.abs(right.right + MAX_INNER_LOCK) < 1e-12 && Math.abs(right.left + MAX_OUTER_LOCK) < 1e-12);
  for (const u of [.2, .5, .8]) { const a = ackermann(u); assert.ok(a.left > a.right && a.right > 0, 'inside wheel always turns more'); }
  assert.deepEqual(ackermann(0), { left: 0, right: 0 });
  const turns = 2 * steeringWheelAngle(1) / (2 * Math.PI);
  assert.ok(Math.abs(turns - 2.6) / 2.6 < .06, `lock to lock ${turns.toFixed(2)} turns vs official 2.6`);
  assert.equal(STEERING_RATIO, 14.34);
});

test('the maneuver never steers while rolling and returns home', () => {
  for (let t = 0; t <= MANEUVER_CYCLE; t += .05) {
    const pose = maneuverPose(t);
    assert.ok(pose.steer === 0 || pose.travel === 0, 'no lateral scrub');
    assert.ok(Math.abs(pose.travel) <= .4 + 1e-12 && Math.abs(pose.steer) <= 1);
  }
  const end = maneuverPose(MANEUVER_CYCLE - 1e-9);
  assert.ok(Math.abs(end.travel) < 1e-6 && Math.abs(end.steer) < 1e-6);
});
