import assert from "node:assert/strict";
import { test } from "node:test";
import type { SimulationConfig } from "../src/types/api.ts";
import { defaultParams, fromConfig, parseParams, validate, type FormValues } from "../src/utils/startRequest.ts";

const DENSITY = { min_green_s: 10, max_green_s: 60, decision_interval_s: 5, queue_weight: 1 };
const FIXED = { green_s: [30] };
const DQN = { model_dir: "", decision_interval_s: null };

function form(overrides: Partial<FormValues> = {}): FormValues {
  return {
    scenarioId: "balanced_traffic",
    controllerId: "density_based",
    seed: "42",
    duration: "600",
    density: "1",
    speed: 5,
    ambulancePriority: false,
    passengers: { car: "1", bus: "40", ambulance: "2" },
    controllerParams: defaultParams(DENSITY),
    ...overrides,
  };
}

test("defaults produce a request without controller parameters", () => {
  const { errors, request } = validate(form(), DENSITY);
  assert.deepEqual(errors, {});
  assert.deepEqual(request, {
    scenario_id: "balanced_traffic", controller_id: "density_based", seed: 42, duration_s: 600, density: 1,
    speed: 5, ambulance_priority: false, passengers: { car: 1, bus: 40, ambulance: 2 }, controller_params: {},
  });
});

test("only changed parameters are sent, with backend-compatible types", () => {
  const values = { ...defaultParams(DENSITY), max_green_s: "50", queue_weight: "1,5" };
  assert.deepEqual(parseParams(values, DENSITY), { params: { max_green_s: 50, queue_weight: 1.5 }, errors: {} });
  // List parameters travel as "a,b" text (backend/services/catalog.build_plan accepts it).
  assert.deepEqual(parseParams({ green_s: "30, 25" }, FIXED).params, { green_s: "30,25" });
  assert.deepEqual(parseParams({ green_s: "30" }, FIXED).params, {});
  // Empty optional (null default) parameters are not sent; text parameters are.
  assert.deepEqual(parseParams({ model_dir: "models/standard_dqn/run1", decision_interval_s: "" }, DQN).params,
    { model_dir: "models/standard_dqn/run1" });
});

test("malformed parameters block the request", () => {
  const { errors, request } = validate(form({ controllerParams: { ...defaultParams(DENSITY), max_green_s: "abc" } }), DENSITY);
  assert.equal(request, null);
  assert.ok(errors.params?.max_green_s);
  assert.ok(parseParams({ green_s: "30,,25" }, FIXED).errors.green_s);
  assert.ok(parseParams({ green_s: "-1" }, FIXED).errors.green_s);
});

test("schema limits mirror backend/schemas/simulation.py", () => {
  const cases: [Partial<FormValues>, string][] = [
    [{ seed: "-1" }, "seed"],
    [{ seed: "1.5" }, "seed"],
    [{ duration: "0" }, "duration"],
    [{ duration: "86401" }, "duration"],
    [{ density: "0" }, "density"],
    [{ density: "5.5" }, "density"],
    [{ passengers: { car: "0", bus: "40", ambulance: "2" } }, "car"],
    [{ passengers: { car: "1", bus: "201", ambulance: "2" } }, "bus"],
    [{ passengers: { car: "1", bus: "40", ambulance: "11" } }, "ambulance"],
  ];
  for (const [override, field] of cases) {
    const { errors, request } = validate(form(override), DENSITY);
    assert.equal(request, null, field);
    assert.ok((errors as Record<string, unknown>)[field], field);
  }
  assert.ok(validate(form({ density: "0,5" }), DENSITY).request, "decimal comma accepted");
});

test("an active run's configuration is mirrored, including list parameters", () => {
  const config: SimulationConfig = {
    scenario_id: "rush_hour", controller_id: "fixed_time", seed: 7, duration_s: 300, ambulance_priority: true,
    density: 1.2, passengers: { car: 2, bus: 30, ambulance: 3 }, controller_params: { green_s: [30, 25], ambulance_priority: {} },
    demand_fingerprint: "x",
  };
  const values = fromConfig(config, 10, FIXED);
  assert.equal(values.seed, "7");
  assert.equal(values.speed, 10);
  assert.deepEqual(values.controllerParams, { green_s: "30, 25" });
  assert.deepEqual(values.passengers, { car: "2", bus: "30", ambulance: "3" });
});
