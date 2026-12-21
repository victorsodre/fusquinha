import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { Vector3 } from 'three';
import {
  driverDoorIds, wiperIds, headlightIds, frontIndicatorIds, rearIndicatorIds, frontWheelIds, rearWheelIds, steeringWheelId,
  maxDoorAngle, rotateAboutHinge, swingSign, wheelSpin, ackermann, steeringWheelAngle, maneuverPose,
  ROLLING_RADIUS, MAX_INNER_LOCK, MAX_OUTER_LOCK, STEERING_RATIO, MANEUVER_CYCLE,
} from './vehicle-rig.ts';
import type { Manifest } from './catalog.ts';

const manifest = JSON.parse(readFileSync(new URL('../public/models/fusca-manifest.json', import.meta.url), 'utf8')) as Manifest;
const byId = new Map(manifest.objects.map(piece => [piece.id, piece]));
const deg = (r: number) => r * 180 / Math.PI;

test('every moving and illuminated component exists and has one control assignment', () => {
  const all = [...driverDoorIds, ...wiperIds, ...headlightIds, ...frontIndicatorIds, ...rearIndicatorIds, ...frontWheelIds, ...rearWheelIds, steeringWheelId];
  assert.equal(new Set(all).size, all.length);
  for (const id of all) assert.ok(byId.has(id), `Missing rig component: ${id}`);
  for (const id of [...driverDoorIds, steeringWheelId]) assert.ok(byId.get(id)!.center[0] > 0, 'Driver side is the car left, +X (left-hand drive)');
  for (const id of [...headlightIds, ...frontIndicatorIds]) assert.ok(byId.get(id)!.center[2] > 1.2);
  for (const id of rearIndicatorIds) assert.ok(byId.get(id)!.center[2] < -1.5);
  for (const id of [...driverDoorIds, ...wiperIds, ...frontWheelIds, steeringWheelId]) assert.ok(byId.get(id)!.pivot, `${id} needs a pivot`);
});

test('the model matches the official 1965 sheet within 3 %', () => {
  const wheel = (id: string) => byId.get(id)!.pivot!;
  const wheelbase = (wheel('wheel_front_left')[2] + wheel('wheel_front_right')[2] - wheel('wheel_rear_left')[2] - wheel('wheel_rear_right')[2]) / 2;
  assert.ok(Math.abs(wheelbase - 2.4) < .01, `wheelbase ${wheelbase}`);
  const track = Math.abs(wheel('wheel_front_left')[0] - wheel('wheel_front_right')[0]);
  assert.ok(Math.abs(track - 1.305) / 1.305 < .03, `front track ${track}`);
  const top = Math.max(...manifest.objects.map(p => p.max[1]));
  assert.ok(Math.abs(top - 1.5) < .01, `height ${top}`);
  for (const id of [...frontWheelIds, ...rearWheelIds]) {
    const p = byId.get(id)!; const d = p.max[1] - p.min[1];
    assert.ok(Math.abs(d - .643) / .643 < .03, `${id} tyre diameter ${d}`);
    assert.ok(p.min[1] > -.01 && p.min[1] < .03, `${id} rests on the ground`);
  }
});

test('the driver door swings outwards around its hinge and returns to its closed pose', () => {
  const door = byId.get('door_left')!;
  const pivot = new Vector3(...door.pivot!), axis = new Vector3(0, 1, 0), closed = new Vector3(...door.center);
  const sign = swingSign(closed, pivot, axis, new Vector3(1, 0, 0));
  const open = rotateAboutHinge(closed, pivot, axis, sign * maxDoorAngle);
  assert.ok(open.x > closed.x + .2, 'opens away from the car');
  assert.ok(Math.abs(open.distanceTo(pivot) - closed.distanceTo(pivot)) < 1e-10);
  assert.ok(rotateAboutHinge(open, pivot, axis, -sign * maxDoorAngle).distanceTo(closed) < 1e-10);
  assert.ok(Math.abs(deg(maxDoorAngle) - 80) < 1e-9, 'official opening angle, approx. 80°');
});

test('wheels roll without slipping: one turn per 2πr of travel', () => {
  assert.ok(Math.abs(wheelSpin(2 * Math.PI * ROLLING_RADIUS) - 2 * Math.PI) < 1e-12);
  assert.equal(wheelSpin(0), 0);
  assert.ok(wheelSpin(-.4) < 0);
  // contact point speed equals travel speed: r * dθ = ds
  for (const ds of [.01, .1, .4]) assert.ok(Math.abs(ROLLING_RADIUS * wheelSpin(ds) - ds) < 1e-12);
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
