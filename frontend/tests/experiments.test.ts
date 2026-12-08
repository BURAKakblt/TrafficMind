import assert from "node:assert/strict";
import { test } from "node:test";
import type { ExperimentRecord } from "../src/types/api.ts";
import {
  RUN_COMMAND,
  RUN_COMMAND_ONE_LINE,
  changePct,
  comparedControllers,
  comparisonLabel,
  hasMixedDurations,
  metricValue,
  recordMean,
} from "../src/utils/experiments.ts";

test("change % matches experiments/statistics.change_pct", () => {
  assert.equal(changePct(8, 10), -20);
  assert.equal(changePct(12, 10), 20);
  assert.equal(changePct(-5, -10), 50); // divided by |reference|
  assert.equal(changePct(5, 0), null); // undefined against a zero reference
  assert.equal(changePct(null, 10), null);
});

test("metric paths and record means ignore missing values", () => {
  const report = { emergency: { total_ambulance_waiting_s: null }, waiting: { mean_person_waiting_s: 4 } };
  assert.equal(metricValue(report, "waiting.mean_person_waiting_s"), 4);
  assert.equal(metricValue(report, "emergency.total_ambulance_waiting_s"), null);
  assert.equal(metricValue(report, "missing.path"), null);
  const records = [{ metrics: { a: { b: 2 } } }, { metrics: { a: { b: 4 } } }, { metrics: { a: { b: null } } }, { metrics: null }];
  assert.deepEqual(recordMean(records as unknown as ExperimentRecord[], "a.b"), { mean: 3, n: 2 });
  assert.deepEqual(recordMean([], "a.b"), { mean: null, n: 0 });
});

test("only controllers with a successful run are compared", () => {
  const rows = [
    { controller_id: "fixed_time", n_success: 2 },
    { controller_id: "density_based", n_success: 1 },
    { controller_id: "standard_dqn", n_success: 0 },
    { controller_id: "fixed_time", n_success: 2 },
  ];
  assert.deepEqual(comparedControllers(rows), ["density_based", "fixed_time"]);
});

test("chart labels stay unique when durations differ", () => {
  const names = (id: string) => id.toUpperCase();
  const a = { controller_id: "fixed_time", ambulance_priority: false, duration_s: 300 };
  const b = { ...a, duration_s: 600 };
  assert.equal(hasMixedDurations([a, a]), false);
  assert.equal(comparisonLabel(a, names, false), "FIXED_TIME|öncelik kapalı");
  assert.ok(hasMixedDurations([a, b]));
  assert.notEqual(comparisonLabel(a, names, true), comparisonLabel(b, names, true));
});

test("copied command is a single shell line", () => {
  assert.ok(RUN_COMMAND.includes("\\\n"));
  assert.ok(!RUN_COMMAND_ONE_LINE.includes("\\"));
  assert.ok(!RUN_COMMAND_ONE_LINE.includes("\n"));
  assert.ok(RUN_COMMAND_ONE_LINE.startsWith(".venv/bin/python -m experiments.run_experiments --scenarios"));
});
