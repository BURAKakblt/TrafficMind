import assert from "node:assert/strict";
import { test } from "node:test";
import { MISSING, fmtClock, fmtInt, fmtMass, fmtMeanStd, fmtNumber, fmtPct, withUnit } from "../src/utils/format.ts";

test("null and undefined are shown as missing, never as 0", () => {
  for (const value of [null, undefined, Number.NaN]) {
    assert.equal(fmtNumber(value), MISSING);
    assert.equal(fmtInt(value), MISSING);
    assert.equal(fmtPct(value), MISSING);
    assert.equal(fmtMass(value as null), MISSING);
    assert.equal(withUnit(value, "s"), MISSING);
  }
  assert.equal(fmtNumber(0), "0");
  assert.equal(withUnit(0, "s"), "0 s");
});

test("Turkish number formatting", () => {
  assert.equal(fmtNumber(1234.56, 1), "1.234,6");
  assert.equal(fmtInt(12000), "12.000");
});

test("percent change keeps its sign", () => {
  assert.equal(fmtPct(12.34), "+%12,3");
  assert.equal(fmtPct(-5), "−%5");
  assert.equal(fmtPct(0), "%0");
  assert.equal(fmtPct(-5, 1, false), "−%5");
  assert.equal(fmtPct(7.4, 1, false), "%7,4");
});

test("clock and mass", () => {
  assert.equal(fmtClock(0), "0:00");
  assert.equal(fmtClock(197), "3:17");
  assert.equal(fmtClock(3725), "1:02:05");
  assert.equal(fmtMass(8153.2), "8.153 g");
  assert.equal(fmtMass(20455), "20,5 kg");
});

test("mean ± std omits an undefined std (single run)", () => {
  assert.equal(fmtMeanStd(14.53, 6.21), "14,5 ± 6,2");
  assert.equal(fmtMeanStd(14.53, null), "14,5");
  assert.equal(fmtMeanStd(null, 3), MISSING);
});
