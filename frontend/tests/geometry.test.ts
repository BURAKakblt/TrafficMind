import assert from "node:assert/strict";
import { test } from "node:test";
import { cameraBounds, lerpAngle, makeTransform, panCamera, toPath, zoomCamera } from "../src/utils/geometry.ts";

const bounds = { min_x: 0, min_y: 0, max_x: 400, max_y: 400 };

test("SUMO y (north up) is flipped to SVG y (down)", () => {
  const t = makeTransform(bounds);
  // Junction centre stays in the middle; north (+y) moves up on screen.
  assert.deepEqual([t.x(200), t.y(200)], [200, 200]);
  assert.deepEqual([t.x(200), t.y(350)], [200, 50]);
  assert.deepEqual([t.x(350), t.y(200)], [350, 200]);
  assert.equal(toPath([[0, 0], [10, 20]], t), "M0.00,400.00 L10.00,380.00");
});

test("heading interpolation takes the short way round", () => {
  assert.equal(lerpAngle(350, 10, 0.5), 360);
  assert.equal(lerpAngle(10, 350, 0.5), 0);
  assert.equal(lerpAngle(90, 180, 0.5), 135);
});

test("framing keeps metres proportional on wide and narrow screens", () => {
  const camera = { x: 200, y: 200, halfHeight: 38 };
  for (const width of [820, 440]) {
    const view = cameraBounds(camera, { width, height: 550 });
    assert.equal(view.x + view.width / 2, camera.x);
    assert.equal(view.y + view.height / 2, camera.y);
    assert.equal(view.height, 76);
    assert.equal(view.width / width, view.mpp);
  }
});

test("camera zoom and drag only transform the viewport and respect limits", () => {
  const camera = { x: 200, y: 200, halfHeight: 38 };
  assert.deepEqual(zoomCamera(camera, 0.1, 210), { ...camera, halfHeight: 19 });
  assert.deepEqual(zoomCamera(camera, 10, 210), { ...camera, halfHeight: 210 });
  assert.deepEqual(panCamera(camera, 100, -50, 0.1, { width: 400, height: 400 }),
    { x: 190, y: 205, halfHeight: 38 });
  assert.deepEqual(panCamera(camera, 9999, -9999, 1, { width: 400, height: 400 }),
    { x: 0, y: 400, halfHeight: 38 });
  assert.deepEqual(camera, { x: 200, y: 200, halfHeight: 38 });
});
