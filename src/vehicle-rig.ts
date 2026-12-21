import * as THREE from 'three';
import { HAZARD_CYCLE, WIPER_CYCLE, type LoopSound } from './vehicle-sounds.ts';
import type { Piece, Vector } from './catalog.ts';

// Part names of the Tripo-generated 1965 VW 1200 (see docs/ASSETS.md). glTF axes: +Y up, +Z front, +X car left (driver).
export const driverDoorIds = ['door_left'];
export const wiperIds = ['wiper_left', 'wiper_right'];
export const headlightIds = ['headlight_left', 'headlight_right'];
export const frontIndicatorIds = ['indicator_front_left', 'indicator_front_right'];
export const rearIndicatorIds = ['taillight_left', 'taillight_right'];
export const frontWheelIds = ['wheel_front_left', 'wheel_front_right'];
export const rearWheelIds = ['wheel_rear_left', 'wheel_rear_right'];
export const steeringWheelId = 'steering_wheel';

// Official VW 1200 (Typ 11) 1965 data: workshop manual 1961-65, "Technical Data" T-1 to T-6.
const degrees = THREE.MathUtils.degToRad;
export const ROLLING_RADIUS = .309;       // m, 5.60-15 tyre
export const WHEELBASE = 2.4;             // m
export const TRACK_FRONT = 1.305;         // m
export const MAX_INNER_LOCK = degrees(34); // inside wheel at full lock
export const MAX_OUTER_LOCK = degrees(28); // outside wheel at full lock
export const STEERING_RATIO = 14.34;      // overall ratio
export const maxDoorAngle = degrees(80);  // door opening angle, "approx. 80°"
export const maxWiperAngle = 1.16;        // no official sweep angle: visual value kept from the previous rig

export interface VehicleSwitches { headlights: boolean; doorOpen: boolean; hazards: boolean; wipers: boolean; maneuver: boolean; }
export interface RigPiece {
  data: Pick<Piece, 'id'> & Partial<Pick<Piece, 'pivot' | 'axis' | 'center'>>; node: THREE.Object3D; home: THREE.Vector3;
  homeQuaternion: THREE.Quaternion; materials: THREE.MeshStandardMaterial[];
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

export function createVehicleRig(scene: THREE.Scene, pieces: RigPiece[]) {
  const byId = new Map(pieces.map(piece => [piece.data.id, piece]));
  const pick = (names: string[]) => names.map(name => {
    const piece = byId.get(name);
    if (!piece) throw new Error(`Peça de animação ausente: ${name}`);
    return piece;
  });
  const center = (part: RigPiece) => part.data.center ? new THREE.Vector3(...part.data.center) : part.home.clone();
  const door = pick(driverDoorIds);
  const doorPivot = door[0].home.clone(), doorAxis = vec(door[0].data.axis, Y);
  const doorSign = swingSign(center(door[0]), doorPivot, doorAxis, new THREE.Vector3(Math.sign(doorPivot.x) || 1, 0, 0));
  const wipers = pick(wiperIds).map(part => {
    const axis = vec(part.data.axis, new THREE.Vector3(0, .558, .83));
    return { parts: [part], pivot: part.home.clone(), axis, sign: swingSign(center(part), part.home, axis, Y) };
  });
  const frontWheels = pick(frontWheelIds), rearWheels = pick(rearWheelIds);
  const steeringWheel = pick([steeringWheelId])[0];
  const steeringAxis = vec(steeringWheel.data.axis, new THREE.Vector3(0, .31, -.95));
  const headlights = pick(headlightIds), front = pick(frontIndicatorIds), rear = pick(rearIndicatorIds);
  const lamps = [...headlights, ...front, ...rear];
  const lighting = new THREE.Group(); scene.add(lighting);
  const glowTexture = createGlowTexture();
  const beams = headlights.map(part => {
    const beam = new THREE.SpotLight('#fff0bb', 0, 7, Math.PI / 6, .75, 2);
    beam.position.copy(part.home).add(new THREE.Vector3(0, 0, .06));
    beam.target.position.set(part.home.x, -.04, 4.2);
    lighting.add(beam, beam.target);
    const glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTexture, color: '#fff0c1', transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, opacity: 0 }));
    glow.position.copy(beam.position); glow.scale.set(.29, .29, 1); lighting.add(glow);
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
  function emit(parts: RigPiece[], color: string, strength: number) {
    for (const part of parts) for (const material of part.materials) {
      if (strength) { material.emissive.set(color); material.emissiveIntensity = strength; }
      else { material.emissive.setHex(material.userData.baseEmissive ?? 0); material.emissiveIntensity = material.userData.baseEmissiveIntensity ?? 0; }
    }
  }
  return {
    update(switches: VehicleSwitches, dt: number, active: boolean, reduced: boolean, audioTime: Record<LoopSound, number | null>) {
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
      for (const wheel of [...frontWheels, ...rearWheels]) if (spin) articulate([wheel], wheel.home, X, spin);
      frontWheels.forEach((wheel, i) => { const yaw = i === 0 ? lock.left : lock.right; if (yaw) articulate([wheel], wheel.home, Y, yaw); });
      if (steer) articulate([steeringWheel], steeringWheel.home, steeringAxis, steeringWheelAngle(steer));
      const headlightsOn = active && switches.headlights;
      const pulse = active && switches.hazards && (reduced || blinkTime % HAZARD_CYCLE < HAZARD_CYCLE / 2);
      lighting.visible = active;
      lighting.position.z = travel;
      for (const { beam, glow } of beams) { beam.intensity = headlightsOn ? 22 : 0; glow.material.opacity = headlightsOn ? .65 : 0; }
      emit(headlights, '#fff0bc', headlightsOn ? 4 : 0);
      emit(front, '#ff8808', pulse ? 3.5 : 0);
      emit(rear, '#ff2705', pulse ? 3.5 : headlightsOn ? .55 : 0);
      return {
        doorAngle, wiperAngle, pulse, headlightsOn, steer, travel,
        transitioning: doorAngle !== doorTarget || (!wiping && wiperAngle !== 0) || (!maneuvering && (steer !== 0 || travel !== 0)),
        animate: active && !reduced && (wiping || switches.hazards || maneuvering),
      };
    },
    dispose() {
      scene.remove(lighting); glowTexture.dispose();
      for (const { glow, beam } of beams) { glow.material.dispose(); beam.dispose(); }
      for (const part of lamps) for (const material of part.materials) material.emissiveIntensity = 0;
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
