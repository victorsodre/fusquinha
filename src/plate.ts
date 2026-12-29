import * as THREE from 'three';

/** A spot of plain background in the plate drawing, for the back and the edges of the sheet (u, v with the top row at v = 0). */
export const PLATE_BLANK_UV: [number, number] = [.5, .905];

/** Lay the plate drawing flat on the face of a licence plate, whatever texture coordinates the file has.
 * `matrix` takes the geometry to model space; `outward` points away from the car on that side (the reader's side).
 * The drawing is read from the outside: left to right along up × normal, top row at v = 0 (texture.flipY = false). */
export function projectPlateUv(geometry: THREE.BufferGeometry, matrix: THREE.Matrix4, outward: THREE.Vector3) {
  const position = geometry.getAttribute('position'), normals = geometry.getAttribute('normal');
  if (!position || position.count < 3) return false;
  const points = Array.from({ length: position.count }, (_, i) => new THREE.Vector3().fromBufferAttribute(position, i).applyMatrix4(matrix));
  // The sheet is flat: the biggest triangle lies on its face or on its back, so its normal gives the plane.
  const index = geometry.getIndex(), count = index ? index.count : position.count;
  const at = (i: number) => points[index ? index.getX(i) : i];
  const edge = new THREE.Vector3(), other = new THREE.Vector3(), cross = new THREE.Vector3(), normal = new THREE.Vector3();
  let largest = 0;
  for (let i = 0; i + 2 < count; i += 3) {
    cross.crossVectors(edge.subVectors(at(i + 1), at(i)), other.subVectors(at(i + 2), at(i)));
    const area = cross.lengthSq();
    if (area > largest) { largest = area; normal.copy(cross); }
  }
  if (!largest) return false;
  normal.normalize();
  if (normal.dot(outward) < 0) normal.negate();
  const up = new THREE.Vector3(0, 1, 0).addScaledVector(normal, -normal.y);
  if (up.lengthSq() < 1e-6) up.set(0, 0, -1).addScaledVector(normal, normal.z);
  up.normalize();
  const right = new THREE.Vector3().crossVectors(up, normal);
  let minU = Infinity, maxU = -Infinity, minV = Infinity, maxV = -Infinity;
  for (const point of points) {
    const u = point.dot(right), v = point.dot(up);
    minU = Math.min(minU, u); maxU = Math.max(maxU, u); minV = Math.min(minV, v); maxV = Math.max(maxV, v);
  }
  const width = maxU - minU, height = maxV - minV;
  if (!(width > 0 && height > 0)) return false;
  const rotation = new THREE.Matrix3().setFromMatrix4(matrix), facing = new THREE.Vector3();
  const uv = new Float32Array(position.count * 2);
  points.forEach((point, i) => {
    // Vertices that look sideways or backwards (edge and back of the sheet) take the plain background.
    const front = !normals || facing.fromBufferAttribute(normals, i).applyMatrix3(rotation).normalize().dot(normal) > .35;
    uv[i * 2] = front ? (point.dot(right) - minU) / width : PLATE_BLANK_UV[0];
    uv[i * 2 + 1] = front ? 1 - (point.dot(up) - minV) / height : PLATE_BLANK_UV[1];
  });
  geometry.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  return true;
}
