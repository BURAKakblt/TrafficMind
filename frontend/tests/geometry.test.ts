import assert from "node:assert/strict";
import { test } from "node:test";
import { lerpAngle, makeTransform, toPath } from "../src/utils/geometry.ts";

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
