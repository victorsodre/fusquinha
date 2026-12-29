import { test } from 'node:test';
import assert from 'node:assert/strict';
import { BoxGeometry, BufferGeometry, Matrix4, Vector3 } from 'three';
import { PLATE_BLANK_UV, projectPlateUv } from './plate.ts';

const WIDTH = .39, HEIGHT = .13;
/** Every vertex of the geometry: model-space position, model-space normal and the texture coordinate it got. */
function vertices(geometry: BufferGeometry, matrix: Matrix4) {
  const position = geometry.getAttribute('position'), normal = geometry.getAttribute('normal'), uv = geometry.getAttribute('uv');
  return Array.from({ length: position.count }, (_, i) => ({
    point: new Vector3().fromBufferAttribute(position, i).applyMatrix4(matrix),
    normal: new Vector3().fromBufferAttribute(normal, i).transformDirection(matrix),
    u: uv.getX(i), v: uv.getY(i),
  }));
}

test('the plate drawing is laid on the front plate the way a reader in front of the car sees it', () => {
  const geometry = new BoxGeometry(WIDTH, HEIGHT, .003), matrix = new Matrix4().makeTranslation(0, .33, 1.905);
  geometry.deleteAttribute('uv');   // the published file carries no texture coordinates
  assert.equal(projectPlateUv(geometry, matrix, new Vector3(0, 0, 1)), true);
  for (const { point, normal, u, v } of vertices(geometry, matrix)) {
    if (normal.z > .9) {
      // +X is the car's left, which is on the right of whoever looks at the front of the car
      assert.ok(Math.abs(u - (point.x / WIDTH + .5)) < 1e-6, 'the text runs towards +X');
      assert.ok(Math.abs(v - (1 - (point.y - .33) / HEIGHT - .5)) < 1e-6, 'the top of the drawing is the top of the plate');
    } else assert.deepEqual([u, v].map(value => +value.toFixed(6)), PLATE_BLANK_UV, 'back and edges take the plain background');
  }
});

test('the rear plate, leaning on the engine lid, reads from behind the car', () => {
  const geometry = new BoxGeometry(WIDTH, HEIGHT, .003);
  // turned to face the rear and leaned back like the lid, which also changes the sizes of its box
  const matrix = new Matrix4().makeTranslation(0, .66, -1.86).multiply(new Matrix4().makeRotationY(Math.PI)).multiply(new Matrix4().makeRotationX(-.44));
  assert.equal(projectPlateUv(geometry, matrix, new Vector3(0, 0, -1)), true);
  const outward = new Vector3(0, 0, 1).transformDirection(matrix);
  assert.ok(outward.z < -.8 && outward.y > .3, 'the test plate faces back and up');
  const face = vertices(geometry, matrix).filter(vertex => vertex.normal.dot(outward) > .9);
  assert.equal(face.length, 4);
  for (const { point, u, v } of face) {
    assert.ok(Math.abs(u - (point.x > 0 ? 0 : 1)) < 1e-6, 'seen from behind, the text starts on the car left (+X)');
    assert.ok(Math.abs(v - (point.y > .66 ? 0 : 1)) < 1e-6, 'the top edge of the plate takes the top row of the drawing');
  }
});

test('a geometry without triangles is left alone', () => {
  assert.equal(projectPlateUv(new BufferGeometry(), new Matrix4(), new Vector3(0, 0, 1)), false);
});
