import * as THREE from 'three';
import { HAZARD_CYCLE, WIPER_CYCLE, type LoopSound } from './vehicle-sounds.ts';
import type { Piece, Vector } from './catalog.ts';

// Part ids of the code-built 1965 VW 1200 (see model/ and docs/ASSETS.md). glTF axes: +Y up, +Z front, +X car left (driver).
export const driverDoorId = 'door_left';
export const wiperIds = ['wiper_left', 'wiper_right'];
export const headlightIds = ['headlight_left', 'headlight_right'];
export const headlightBowlIds = ['headlight_bowl_left', 'headlight_bowl_right'];
export const frontIndicatorIds = ['indicator_front_left', 'indicator_front_right'];
export const rearIndicatorIds = ['taillight_left', 'taillight_right'];
export const frontWheelIds = ['wheel_front_left', 'wheel_front_right'];
export const rearWheelIds = ['wheel_rear_left', 'wheel_rear_right'];
export const knuckleIds = ['steering_knuckle_left', 'steering_knuckle_right'];
export const steeringWheelId = 'steering_wheel';
/** Shafts that turn with the engine: piece id and turns per crankshaft turn (the generator and its fan run 1.8 times faster). */
export const engineShafts: [string, number][] = [['engine_crank_pulley', 1], ['engine_generator_pulley', 1.8], ['engine_fan', 1.8]];
/** Crankshaft turns per second shown while the engine runs: far slower than a real idle, so the eye can follow the pulleys. */
export const IDLE_TURNS = 1.4;
/** After this crank angle every shaft is back where it started (5 crank turns = 9 fan turns). */
export const CRANK_CYCLE = Math.PI * 2 * 5;

/** Moving sets: every catalog piece whose `rig` names the key turns about the pivot and axis of that master piece.
 * The lists are the least each set must hold (checked by the tests); the scene takes whatever the catalog tags. */
export const rigSets: Record<string, string[]> = {
  door_left: ['door_left', 'door_glass_left', 'vent_window_left', 'door_window_channel_left', 'molding_door_left', 'door_card_left', 'door_handle_left', 'door_mirror_left'],
  wheel_front_left: ['tyre_front_left', 'wheel_front_left', 'hubcap_front_left', 'brake_drum_front_left'],
  wheel_front_right: ['tyre_front_right', 'wheel_front_right', 'hubcap_front_right', 'brake_drum_front_right'],
  wheel_rear_left: ['tyre_rear_left', 'wheel_rear_left', 'hubcap_rear_left', 'brake_drum_rear_left'],
  wheel_rear_right: ['tyre_rear_right', 'wheel_rear_right', 'hubcap_rear_right', 'brake_drum_rear_right'],
  steering_knuckle_left: ['steering_knuckle_left', 'brake_plate_front_left'],
  steering_knuckle_right: ['steering_knuckle_right', 'brake_plate_front_right'],
};

// Official VW 1200 (Typ 11) 1965 data: workshop manual 1961-65, "Technical Data" T-1 to T-6.
const degrees = THREE.MathUtils.degToRad;
export const ROLLING_RADIUS = .309;       // m, 5.60-15 tyre
export const WHEELBASE = 2.4;             // m
export const TRACK_FRONT = 1.305;         // m
export const MAX_INNER_LOCK = degrees(34); // inside wheel at full lock
export const MAX_OUTER_LOCK = degrees(28); // outside wheel at full lock
export const STEERING_RATIO = 14.34;      // overall ratio
export const maxDoorAngle = degrees(80);  // door opening angle, "approx. 80°"
export const maxWiperAngle = 1.16;        // no official sweep angle: about 66°, kept from the first rig

export interface VehicleSwitches { headlights: boolean; doorOpen: boolean; hazards: boolean; wipers: boolean; maneuver: boolean; }
export interface RigPiece {
  data: Pick<Piece, 'id'> & Partial<Pick<Piece, 'pivot' | 'axis' | 'center' | 'rig'>>; node: THREE.Object3D; home: THREE.Vector3;
  homeQuaternion: THREE.Quaternion; materials: THREE.MeshStandardMaterial[];
}

/** Ids that move with `master` in a catalog: the master itself and every piece tagged with it. */
export function rigMembers(pieces: (Pick<Piece, 'id'> & Partial<Pick<Piece, 'rig'>>)[], master: string) {
  return pieces.filter(piece => piece.id === master || piece.rig === master).map(piece => piece.id);
}

/** Wheel turn (rad) for a rolled distance (m): no slip means angle = distance / rolling radius. */
export function wheelSpin(distance: number) { return distance / ROLLING_RADIUS; }

/** Front wheel yaw (rad, +Y = toward the car's left) for a steering input in [-1, 1] (+1 = full left lock).
 * Geometric Ackermann for the official wheelbase and track, scaled so full lock gives the official 34° / 28°. */
export function ackermann(input: number) {
  const u = THREE.MathUtils.clamp(input, -1, 1), inner = MAX_INNER_LOCK * Math.abs(u);
  const geometric = (a: number) => a === 0 ? 0 : Math.atan(WHEELBASE / (WHEELBASE / Math.tan(a) + TRACK_FRONT));
  // blend the correction in with the lock so small angles stay geometric and full lock hits the official 28°
  const correction = 1 + (MAX_OUTER_LOCK / geometric(MAX_INNER_LOCK) - 1) * Math.abs(u);
  const outer = inner === 0 ? 0 : geometric(inner) * correction;
  const sign = Math.sign(u);
  return sign >= 0 ? { left: inner * sign, right: outer * sign } : { left: outer * sign, right: inner * sign };
}

/** Steering wheel angle (rad) = mean road-wheel angle × the official overall ratio. */
export function steeringWheelAngle(input: number) {
  const { left, right } = ackermann(input);
  return (left + right) / 2 * STEERING_RATIO;
}

/** Garage maneuver, 12 s loop: 6 s steering lock to lock while parked, then 6 s rolling 0.4 m forward and back, wheels straight. */
export const MANEUVER_CYCLE = 12;
export function maneuverPose(seconds: number) {
  const t = ((seconds % MANEUVER_CYCLE) + MANEUVER_CYCLE) % MANEUVER_CYCLE;
  return t < 6 ? { steer: Math.sin(t / 6 * Math.PI * 2), travel: 0 } : { steer: 0, travel: .4 * Math.sin((t - 6) / 6 * Math.PI * 2) };
}

export function rotateAboutHinge(position: THREE.Vector3, pivot: THREE.Vector3, axis: THREE.Vector3, angle: number) {
  return position.clone().sub(pivot).applyAxisAngle(axis, angle).add(pivot);
}

/** Sign that turns `center` around `pivot`/`axis` so its velocity points along `wanted`. */
export function swingSign(center: THREE.Vector3, pivot: THREE.Vector3, axis: THREE.Vector3, wanted: THREE.Vector3) {
  const tangent = axis.clone().cross(center.clone().sub(pivot));
  return tangent.dot(wanted) >= 0 ? 1 : -1;
}

const Y = new THREE.Vector3(0, 1, 0), X = new THREE.Vector3(1, 0, 0);
const vec = (v: Vector | null | undefined, fallback: THREE.Vector3) => v ? new THREE.Vector3(...v).normalize() : fallback.clone();
// Where the lamps sit when the catalog has no headlight pieces yet (centres of the openings in the front fenders).
const headlightFallback: Vector[] = [[.488, .649, 1.63], [-.488, .649, 1.63]];

export function createVehicleRig(scene: THREE.Scene, pieces: RigPiece[]) {
  const byId = new Map(pieces.map(piece => [piece.data.id, piece]));
  const missing: string[] = [];
  const find = (id: string) => { const piece = byId.get(id); if (!piece) missing.push(id); return piece; };
  const present = (ids: string[]) => ids.map(find).filter((piece): piece is RigPiece => Boolean(piece));
  /** The master piece and everything the catalog hangs on it. */
  const set = (master: string) => pieces.filter(piece => piece.data.id === master || piece.data.rig === master);
  const center = (part: RigPiece) => part.data.center ? new THREE.Vector3(...part.data.center) : part.home.clone();

  const doorMaster = find(driverDoorId), door = set(driverDoorId);
  const doorPivot = doorMaster?.home.clone() ?? new THREE.Vector3(), doorAxis = vec(doorMaster?.data.axis, Y);
  const doorSign = doorMaster ? swingSign(center(doorMaster), doorPivot, doorAxis, new THREE.Vector3(Math.sign(doorPivot.x) || 1, 0, 0)) : 1;
  const wipers = present(wiperIds).map(part => {
    const axis = vec(part.data.axis, new THREE.Vector3(0, .558, .83));
    return { parts: set(part.data.id), pivot: part.home.clone(), axis, sign: swingSign(center(part), part.home, axis, Y) };
  });
  // A wheel set spins about its own axle; a front one also swivels, with its knuckle set, about the kingpin of the knuckle.
  const wheel = (id: string, knuckleId?: string) => {
    const master = find(id), parts = set(id), knuckle = knuckleId ? find(knuckleId) : undefined;
    const kingpin = vec(knuckle?.data.axis, Y);
    if (kingpin.y < 0) kingpin.negate();
    return { parts, center: master?.home.clone() ?? new THREE.Vector3(), swivel: knuckleId ? [...parts, ...set(knuckleId)] : [],
      pivot: (knuckle ?? master)?.home.clone() ?? new THREE.Vector3(), kingpin };
  };
  const frontWheels = frontWheelIds.map((id, i) => wheel(id, knuckleIds[i])), rearWheels = rearWheelIds.map(id => wheel(id));
  const steeringWheel = find(steeringWheelId);
  const steeringParts = steeringWheel ? set(steeringWheelId) : [];
  const steeringAxis = vec(steeringWheel?.data.axis, new THREE.Vector3(0, .31, -.95));
  // Seen from behind the car the engine turns clockwise: the axes are made to point forwards.
  const shafts = engineShafts.flatMap(([id, ratio]) => {
    const part = find(id);
    if (!part) return [];
    const axis = vec(part.data.axis, new THREE.Vector3(0, 0, 1));
    if (axis.z < 0) axis.negate();
    return [{ part, axis, ratio }];
  });
  const headlights = present(headlightIds), front = present(frontIndicatorIds), rear = present(rearIndicatorIds);
  const all = (parts: RigPiece[]) => parts.flatMap(part => part.materials);
  const named = (parts: RigPiece[], name: string) => all(parts).filter(material => material.name === name);
  // A headlight is a lens with its bulb, and behind it the mirror of the bowl (found by material name).
  const lampParts = [...headlights, ...present(headlightBowlIds)];
  const bulbs = named(lampParts, 'bulb'), mirrors = named(lampParts, 'reflector'), blinkers = all(front);
  const lenses = all(headlights).filter(material => !bulbs.includes(material) && !mirrors.includes(material));
  // Tail lamp: the amber section blinks and the red one glows with the lights. An all-red lens does both.
  const rearAmber = named(rear, 'lens_amber'), rearRed = all(rear).filter(material => !rearAmber.includes(material));
  const lamps = [...lenses, ...bulbs, ...mirrors, ...blinkers, ...rearAmber, ...rearRed];
  const lighting = new THREE.Group(); scene.add(lighting);
  const glowTexture = createGlowTexture();
  const lampPositions = headlights.length === headlightIds.length ? headlights.map(part => center(part)) : headlightFallback.map(v => new THREE.Vector3(...v));
  const beams = lampPositions.map(position => {
    const beam = new THREE.SpotLight('#fff0bb', 0, 7, Math.PI / 6, .75, 2);
    beam.position.copy(position).add(new THREE.Vector3(0, 0, .06));
    beam.target.position.set(position.x, -.04, position.z + 2.6);
    lighting.add(beam, beam.target);
    const glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTexture, color: '#fff0c1', transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, opacity: 0 }));
    glow.position.copy(beam.position); glow.scale.set(.29, .29, 1); glow.renderOrder = 6; lighting.add(glow);
    return { beam, glow };
  });
  let doorAngle = 0, wiperAngle = 0, wipeTime = 0, blinkTime = 0, maneuverTime = 0, steer = 0, travel = 0;
  let previousWipers = false, previousHazards = false, previousManeuver = false;
  const quaternion = new THREE.Quaternion();
  function articulate(parts: RigPiece[], pivot: THREE.Vector3, axis: THREE.Vector3, angle: number) {
    quaternion.setFromAxisAngle(axis, angle);
    for (const part of parts) {
      part.node.position.sub(pivot).applyQuaternion(quaternion).add(pivot);
      part.node.quaternion.premultiply(quaternion);
    }
  }
  function emit(materials: THREE.MeshStandardMaterial[], color: string, strength: number) {
    for (const material of materials) {
      // `glow` makes up for what a see-through lens loses by being blended (1 / opacity).
      if (strength) { material.emissive.set(color); material.emissiveIntensity = strength * (material.userData.glow ?? 1); }
      else { material.emissive.setHex(material.userData.baseEmissive ?? 0); material.emissiveIntensity = material.userData.baseEmissiveIntensity ?? 0; }
    }
  }
  return {
    /** Catalog pieces the rig looked for and did not find (the scene still runs without them). */
    missing: [...new Set(missing)],
    /** `crank` is the crankshaft angle (rad) while the engine runs: pulleys and fan turn in place, in any view. */
    update(switches: VehicleSwitches, dt: number, active: boolean, reduced: boolean, audioTime: Record<LoopSound, number | null>, crank = 0) {
      if (crank) for (const shaft of shafts) shaft.part.node.quaternion.premultiply(quaternion.setFromAxisAngle(shaft.axis, crank * shaft.ratio));
      const doorTarget = active && switches.doorOpen ? maxDoorAngle : 0;
      doorAngle = THREE.MathUtils.lerp(doorAngle, doorTarget, reduced ? 1 : 1 - Math.exp(-dt * 7));
      if (Math.abs(doorAngle - doorTarget) < .0005) doorAngle = doorTarget;
      if (switches.wipers && !previousWipers) wipeTime = 0;
      if (switches.hazards && !previousHazards) blinkTime = 0;
      if (switches.maneuver && !previousManeuver) maneuverTime = 0;
      previousWipers = switches.wipers; previousHazards = switches.hazards; previousManeuver = switches.maneuver;
      const wiping = active && switches.wipers;
      if (wiping) wipeTime = audioTime.wipers ?? wipeTime + dt;
      if (active && switches.hazards) blinkTime = audioTime.hazards ?? blinkTime + dt;
      const wiperTarget = wiping ? reduced ? maxWiperAngle / 2 : (1 - Math.cos(wipeTime * Math.PI * 2 / WIPER_CYCLE)) * maxWiperAngle / 2 : 0;
      wiperAngle = wiping || reduced ? wiperTarget : THREE.MathUtils.lerp(wiperAngle, 0, 1 - Math.exp(-dt * 12));
      if (Math.abs(wiperAngle) < .0005) wiperAngle = 0;
      const maneuvering = active && switches.maneuver;
      if (maneuvering && !reduced) maneuverTime += dt;
      const pose = maneuvering ? reduced ? { steer: .5, travel: 0 } : maneuverPose(maneuverTime) : { steer: 0, travel: 0 };
      const ease = reduced ? 1 : 1 - Math.exp(-dt * 6);
      steer = maneuvering ? pose.steer : THREE.MathUtils.lerp(steer, 0, ease);
      travel = maneuvering ? pose.travel : THREE.MathUtils.lerp(travel, 0, ease);
      if (Math.abs(steer) < .0005) steer = 0;
      if (Math.abs(travel) < .0001) travel = 0;
      // Exploded and isolated views always use the original catalog positions.
      if (!active) { doorAngle = 0; wiperAngle = 0; steer = 0; travel = 0; }
      if (doorAngle) articulate(door, doorPivot, doorAxis, doorSign * doorAngle);
      if (wiperAngle) for (const wiper of wipers) articulate(wiper.parts, wiper.pivot, wiper.axis, wiper.sign * wiperAngle);
      const spin = wheelSpin(travel), lock = ackermann(steer);
      if (spin) for (const corner of [...frontWheels, ...rearWheels]) articulate(corner.parts, corner.center, X, spin);
      frontWheels.forEach((corner, i) => { const yaw = i === 0 ? lock.left : lock.right; if (yaw) articulate(corner.swivel, corner.pivot, corner.kingpin, yaw); });
      if (steer && steeringWheel) articulate(steeringParts, steeringWheel.home, steeringAxis, steeringWheelAngle(steer));
      const headlightsOn = active && switches.headlights;
      const pulse = active && switches.hazards && (reduced || blinkTime % HAZARD_CYCLE < HAZARD_CYCLE / 2);
      lighting.visible = active;
      lighting.position.z = travel;
      for (const { beam, glow } of beams) { beam.intensity = headlightsOn ? 22 : 0; glow.material.opacity = headlightsOn ? .65 : 0; }
      // The bulb is the hot spot, the bowl glows around it and the lens adds a soft veil. A lamp modelled
      // without its bulb lights up as a whole.
      emit(lenses, '#fff0bc', headlightsOn ? bulbs.length ? .1 : 4 : 0);
      emit(bulbs, '#fff6dc', headlightsOn ? 14 : 0);
      emit(mirrors, '#ffe9a8', headlightsOn ? .55 : 0);
      emit(blinkers, '#ff8808', pulse ? 3.5 : 0);
      emit(rearAmber, '#ff8808', pulse ? 3.5 : 0);
      emit(rearRed, '#ff2705', pulse && !rearAmber.length ? 3.5 : headlightsOn ? .55 : 0);
      return {
        doorAngle, wiperAngle, pulse, headlightsOn, steer, travel,
        transitioning: doorAngle !== doorTarget || (!wiping && wiperAngle !== 0) || (!maneuvering && (steer !== 0 || travel !== 0)),
        animate: active && !reduced && (wiping || switches.hazards || maneuvering),
      };
    },
    dispose() {
      scene.remove(lighting); glowTexture.dispose();
      for (const { glow, beam } of beams) { glow.material.dispose(); beam.dispose(); }
      for (const material of lamps) material.emissiveIntensity = 0;
    },
  };
}

function createGlowTexture() {
  const canvas = document.createElement('canvas'); canvas.width = canvas.height = 64;
  const context = canvas.getContext('2d')!;
  const gradient = context.createRadialGradient(32, 32, 0, 32, 32, 32);
  gradient.addColorStop(0, 'rgba(255,255,255,.7)'); gradient.addColorStop(.18, 'rgba(255,255,255,.25)'); gradient.addColorStop(1, 'rgba(255,255,255,0)');
  context.fillStyle = gradient; context.fillRect(0, 0, 64, 64);
  return new THREE.CanvasTexture(canvas);
}
