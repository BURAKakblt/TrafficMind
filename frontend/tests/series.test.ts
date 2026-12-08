import assert from "node:assert/strict";
import { test } from "node:test";
import { MAX_SERIES_POINTS, appendBounded } from "../src/utils/series.ts";

test("one point per simulated second; older points are ignored", () => {
  let s = appendBounded([], { t: 1, v: 1 });
  s = appendBounded(s, { t: 1, v: 2 });
  assert.deepEqual(s, [{ t: 1, v: 2 }]);
  s = appendBounded(s, { t: 0, v: 9 });
  assert.deepEqual(s, [{ t: 1, v: 2 }]);
});

test("series stay bounded and keep the whole time range", () => {
  let s: { t: number }[] = [];
  for (let t = 0; t < 20_000; t++) s = appendBounded(s, { t });
  assert.ok(s.length <= MAX_SERIES_POINTS, `length ${s.length}`);
  assert.equal(s[0].t, 0);
  assert.equal(s[s.length - 1].t, 19_999);
  for (let i = 1; i < s.length; i++) assert.ok(s[i].t > s[i - 1].t, "times must increase");
});
