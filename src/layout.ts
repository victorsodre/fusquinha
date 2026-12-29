import { Vector3 } from 'three';
import type { Piece, Vector } from './catalog.ts';

export const viewDirection = new Vector3(5.7, 3.4, 6.6).normalize();
const right = new Vector3().crossVectors(new Vector3(0, 1, 0), viewDirection).normalize();
const up = new Vector3().crossVectors(viewDirection, right).normalize();
export const boardCenter = new Vector3(0, 3, 0);
export interface Slot { id: string; x: number; y: number; width: number; height: number; offset: Vector; }

/** Shelf packing in the camera plane. Real projected bounds keep large panels apart.
 * The board takes the proportions of the picture (`aspect` = width / height), so a phone held upright gets a
 * tall board and a desktop a wide one, and every row is centred. */
export function createLayout(pieces: Piece[], aspect = 1.6) {
  const padding = .12;
  const boxes = pieces.map(p => {
    const size = p.max.map((v, i) => v - p.min[i]);
    const projected = (axis: Vector3) => size[0] * Math.abs(axis.x) + size[1] * Math.abs(axis.y) + size[2] * Math.abs(axis.z);
    return { p, width: Math.max(.18, projected(right) * 1.3) + padding, height: Math.max(.18, projected(up) * 1.3) + padding };
  }).sort((a, b) => b.height - a.height || a.p.id.localeCompare(b.p.id));
  const area = boxes.reduce((sum, b) => sum + b.width * b.height, 0);
  // Rows end up about three quarters full, so the board comes out close to the wanted proportions.
  const targetWidth = Math.max(Math.sqrt(area * Math.min(2.4, Math.max(.55, aspect)) / .75), ...boxes.map(b => b.width));
  let x = 0, y = 0, rowHeight = 0, width = 0;
  const slots: Slot[] = [], rows: { slots: Slot[]; width: number }[] = [{ slots: [], width: 0 }];
  for (const b of boxes) {
    if (x > 0 && x + b.width > targetWidth) { y += rowHeight; x = 0; rowHeight = 0; rows.push({ slots: [], width: 0 }); }
    const slot: Slot = { id: b.p.id, x, y, width: b.width, height: b.height, offset: [0, 0, 0] };
    slots.push(slot); rows[rows.length - 1].slots.push(slot);
    x += b.width;
    rows[rows.length - 1].width = x;
    width = Math.max(width, x);
    rowHeight = Math.max(rowHeight, b.height);
  }
  const height = y + rowHeight;
  for (const row of rows) for (const slot of row.slots) slot.x += (width - row.width) / 2;
  const lookup = new Map(pieces.map(p => [p.id, p]));
  for (const s of slots) {
    const center = boardCenter.clone()
      .addScaledVector(right, s.x + s.width / 2 - width / 2)
      .addScaledVector(up, height / 2 - s.y - s.height / 2);
    s.offset = center.sub(new Vector3(...lookup.get(s.id)!.center)).toArray() as Vector;
  }
  return { slots, width, height, aspect };
}

/** Where the camera looks in the exploded drawing. */
export const explodedCenter = new Vector3(0, 1.6, 0);

const BODY_LIFT = 1.95, CABIN_LIFT = .62, AXLE_SHIFT = .66;
type Movable = Pick<Piece, 'id' | 'group' | 'center'> & Partial<Pick<Piece, 'rig'>>;

/** Where a piece goes in the first stage of the disassembly (0 to 45 %): an exploded drawing of the car.
 * The body lifts off the platform, the cabin rises under it, both axles and the engine slide out, and every
 * assembly leaves along the way it is fitted: a door with its glass and trim, a wheel off its drum, a lamp
 * out of its fender. Left mirrors right, and nothing goes under the floor. */
export function assemblyOffset(piece: Movable): Vector3 {
  const [x, , z] = piece.center;
  const side = x < 0 ? -1 : 1, end = z < 0 ? -1 : 1, id = piece.id;
  const is = (...prefixes: string[]) => prefixes.some(prefix => id === prefix || id.startsWith(`${prefix}_`));
  // --- doors: each one leaves as an assembly; the inner card comes off towards the cabin
  if (is('door_card')) return new Vector3(side * .85, .3, .1);
  if (piece.rig === 'door_left' || is('door', 'vent_window', 'molding_door')) return new Vector3(side * 1.3, .3, .1);
  // --- running gear: brake plate, drum, tyre, wheel and hubcap in a row on the line of each axle
  if (is('brake_plate')) return new Vector3(side * .5, 0, end * AXLE_SHIFT);
  if (is('brake_drum')) return new Vector3(side * .78, 0, end * AXLE_SHIFT);
  if (is('tyre')) return new Vector3(side * 1.1, 0, end * AXLE_SHIFT);
  if (is('wheel')) return new Vector3(side * 1.42, 0, end * AXLE_SHIFT);
  if (is('hubcap')) return new Vector3(side * 1.68, 0, end * AXLE_SHIFT);
  // --- body: the shell goes up; lids, fenders and what is fitted to them move away from it
  if (id === 'body_shell') return new Vector3(0, BODY_LIFT, 0);
  if (id === 'hood_front') return new Vector3(0, 1, 1.15);
  if (id === 'molding_hood') return new Vector3(0, 1.17, 1.2);
  if (id === 'hood_handle') return new Vector3(0, 1.08, 1.42);
  if (id === 'engine_lid') return new Vector3(0, .9, -1.05);
  if (id === 'engine_lid_handle') return new Vector3(0, .95, -1.28);
  if (id === 'plate_rear') return new Vector3(0, .9, -1.4);
  if (id === 'plate_light') return new Vector3(0, 1.03, -1.3);
  if (is('fender_welt')) return new Vector3(side * .66, .28, end * .4);
  if (is('fender')) return new Vector3(side * .98, .28, end * .4);
  if (is('running_board')) return new Vector3(side * .98, 0, 0);
  if (is('molding_front', 'molding_quarter', 'antenna')) return new Vector3(side * .32, BODY_LIFT, 0);
  // --- lamps: bowl, lens and rim leave the fender along the way they are fitted
  if (is('headlight_bowl')) return new Vector3(side * .98, .28, .72);
  if (is('headlight_rim')) return new Vector3(side * .98, .28, 1.16);
  if (is('headlight')) return new Vector3(side * .98, .28, .95);
  if (is('horn_grille')) return new Vector3(side * .98, .28, .68);
  if (is('indicator_base')) return new Vector3(side * .98, .5, .4);
  if (is('indicator_front')) return new Vector3(side * .98, .5, .56);
  if (is('taillight_housing')) return new Vector3(side * .98, .28, -.68);
  if (is('taillight')) return new Vector3(side * .98, .28, -.9);
  // --- bumpers: brackets, blade and overriders; the rear one clears the engine, the front plate hangs ahead
  if (is('bumper_bracket')) return new Vector3(0, 0, end > 0 ? .78 : -1.3);
  if (is('bumper_guard')) return new Vector3(0, 0, end > 0 ? 1.32 : -1.8);
  if (is('bumper')) return new Vector3(0, 0, end > 0 ? 1.08 : -1.55);
  if (id === 'plate_bracket_front') return new Vector3(0, 0, 1.5);
  if (id === 'plate_front') return new Vector3(0, 0, 1.68);
  // --- glass fitted to the shell: each pane comes out of its opening, with its rubber seal half-way
  if (id === 'windshield') return new Vector3(0, BODY_LIFT + .32, .78);
  if (id === 'windshield_seal') return new Vector3(0, BODY_LIFT + .16, .4);
  if (is('wiper')) return new Vector3(0, BODY_LIFT + .44, 1.08);
  if (id === 'rear_window') return new Vector3(0, BODY_LIFT + .32, -.78);
  if (id === 'rear_window_seal') return new Vector3(0, BODY_LIFT + .16, -.4);
  if (is('quarter_glass')) return new Vector3(side * .72, BODY_LIFT, 0);
  if (is('quarter_seal')) return new Vector3(side * .36, BODY_LIFT, 0);
  // --- what sits on the platform
  if (id === 'fuel_tank') return new Vector3(0, .34, .1);
  if (id === 'battery') return new Vector3(0, .3, 0);
  switch (piece.group) {
    case 'body': return new Vector3(0, BODY_LIFT, 0);
    case 'doors': return new Vector3(side * 1.3, .3, .1);
    case 'glass': return new Vector3(side * .72, BODY_LIFT, 0);
    case 'interior': return new Vector3(0, CABIN_LIFT, 0);
    case 'engine': return new Vector3(0, 0, -1);
    case 'mechanical': return new Vector3(0, 0, end * AXLE_SHIFT);
    case 'wheels': return new Vector3(side * 1.2, 0, end * AXLE_SHIFT);
    case 'chassis': return new Vector3(0, 0, 0);
    case 'trim': return new Vector3(side * .32, BODY_LIFT, 0);
  }
}

/** Bounding boxes of the pieces in the exploded drawing. */
export function explodedBoxes(pieces: (Movable & Pick<Piece, 'min' | 'max'>)[]) {
  return pieces.map(piece => {
    const offset = assemblyOffset(piece);
    return { id: piece.id, min: new Vector3(...piece.min).add(offset), max: new Vector3(...piece.max).add(offset) };
  });
}

/** Camera distance from `target`, looking along -`direction`, that puts every box inside `fill` of the picture.
 * Unlike `viewDistance` it follows the perspective: what is nearer to the camera takes more room. */
export function fitDistance(boxes: { min: Vector3; max: Vector3 }[], target: Vector3, direction: Vector3, aspect: number, fov = 36, fill = .86, fillHeight = fill) {
  const forward = direction.clone().normalize();
  const side = new Vector3().crossVectors(new Vector3(0, 1, 0), forward).normalize();
  const top = new Vector3().crossVectors(forward, side);
  const tangent = Math.tan(fov * Math.PI / 360), vertical = tangent * fillHeight, horizontal = tangent * fill * Math.max(.2, aspect);
  const corner = new Vector3();
  let distance = 0;
  for (const box of boxes) for (let i = 0; i < 8; i++) {
    corner.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).sub(target);
    const depth = corner.dot(forward);
    distance = Math.max(distance, depth + Math.abs(corner.dot(side)) / horizontal, depth + Math.abs(corner.dot(top)) / vertical);
  }
  return distance;
}

export function viewDistance(width: number, height: number, aspect: number, fov = 36) {
  const tangent = Math.tan(fov * Math.PI / 360);
  return Math.max(height / (2 * tangent), width / (2 * tangent * Math.max(.2, aspect))) * 1.2 + 2;
}

/** How far above the centre of a drawing the camera looks (m) so the drawing sits below a band of controls that
 * covers the top `reserve` of the picture. The drawing itself is fitted to the rest: `1 - reserve` of the height. */
export function viewRise(reserve: number, distance: number, fov = 36) {
  return reserve * distance * Math.tan(fov * Math.PI / 360);
}

/** Move overlapping labels apart on screen (positions are label centres, in pixels), keeping them inside the picture.
 * Labels are wide and low, so they are stacked: a pile opens up and down around the place it points at. */
export function spreadLabels<T extends { x: number; y: number; w: number; h: number }>(labels: T[], width: number, height: number, gap = 6): T[] {
  const clamp = (value: number, low: number, high: number) => high < low ? (low + high) / 2 : Math.min(high, Math.max(low, value));
  for (const label of labels) label.x = clamp(label.x, label.w / 2 + 4, width - label.w / 2 - 4);
  const beside = (a: T, b: T) => Math.abs(a.x - b.x) < (a.w + b.w) / 2 + gap;
  /** Keep the order along `direction` (1 = down) and push each label past the ones it would cover. */
  const stack = (direction: 1 | -1) => {
    const order = labels.map((_, index) => index).sort((a, b) => direction * (labels[a].y - labels[b].y) || a - b);
    const y: number[] = [], placed: number[] = [];
    for (const index of order) {
      let value = labels[index].y;
      for (let again = true; again;) {
        again = false;
        for (const other of placed) {
          const room = (labels[index].h + labels[other].h) / 2 + gap;
          if (beside(labels[index], labels[other]) && Math.abs(value - y[other]) < room - 1e-6) { value = y[other] + direction * room; again = true; }
        }
      }
      y[index] = value; placed.push(index);
    }
    return y;
  };
  const set = (y: number[]) => labels.forEach((label, index) => { label.y = y[index]; });
  const down = stack(1), up = stack(-1);
  set(down.map((value, index) => (value + up[index]) / 2));
  set(stack(1));
  // a pile that reaches an edge of the picture is pushed back in from that edge
  for (const label of labels) label.y = Math.min(label.y, height - label.h / 2 - 4);
  set(stack(-1));
  for (const label of labels) label.y = Math.max(label.y, label.h / 2 + 4);
  set(stack(1));
  return labels;
}

/** The piece a group label points at: the biggest one, and between near equals (a left and a right door) the one closer to the camera. */
export function labelAnchor<T extends Movable & Pick<Piece, 'min' | 'max'>>(pieces: T[]): T | undefined {
  const diagonal = (piece: T) => Math.hypot(piece.max[0] - piece.min[0], piece.max[1] - piece.min[1], piece.max[2] - piece.min[2]);
  const largest = Math.max(0, ...pieces.map(diagonal));
  const near = (piece: T) => new Vector3(...piece.center).add(assemblyOffset(piece)).dot(viewDirection);
  return pieces.filter(piece => diagonal(piece) >= largest * .85).sort((a, b) => near(b) - near(a) || a.id.localeCompare(b.id))[0];
}
