/**
 * Pure helpers of the start form: text fields -> SimulationStartRequest.
 * Kept free of React and of the API client so they can be unit tested
 * (tests/startRequest.test.ts).  The backend stays the authority on valid
 * values; these checks only mirror its documented limits.
 */

import {
  LIMITS,
  type ControllerInfo,
  type PassengerAssumptions,
  type SimulationConfig,
  type SimulationStartRequest,
} from "../types/api.ts";

export interface FormValues {
  scenarioId: string;
  controllerId: string;
  seed: string;
  duration: string;
  density: string;
  speed: number;
  ambulancePriority: boolean;
  passengers: { car: string; bus: string; ambulance: string };
  /** Controller parameters as text, keyed like ControllerInfo.parameters. */
  controllerParams: Record<string, string>;
}

export type FormErrors = Partial<Record<"seed" | "duration" | "density" | "car" | "bus" | "ambulance", string>> & {
  params?: Record<string, string>;
};

export type ParamDefaults = ControllerInfo["parameters"];

export function paramText(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (Array.isArray(value)) return value.join(", ");
  return String(value);
}

export function defaultParams(defaults: ParamDefaults | undefined): Record<string, string> {
  return Object.fromEntries(Object.entries(defaults ?? {}).map(([k, v]) => [k, paramText(v)]));
}

export const DEFAULT_PASSENGERS = { car: "1", bus: "40", ambulance: "2" };

export function fromConfig(config: SimulationConfig, speed: number, defaults: ParamDefaults | undefined): FormValues {
  const resolved = Object.fromEntries(
    Object.keys(defaults ?? {}).map((k) => [k, paramText(config.controller_params[k] ?? defaults?.[k])]),
  );
  return {
    controllerParams: resolved,
    scenarioId: config.scenario_id,
    controllerId: config.controller_id,
    seed: String(config.seed),
    duration: String(config.duration_s),
    density: String(config.density),
    speed,
    ambulancePriority: config.ambulance_priority,
    passengers: {
      car: String(config.passengers.car),
      bus: String(config.passengers.bus),
      ambulance: String(config.passengers.ambulance),
    },
  };
}

function parseNumber(text: string): number | null {
  const value = Number(text.replace(",", "."));
  return text.trim() === "" || Number.isNaN(value) ? null : value;
}

/**
 * Only parameters changed from their backend default are sent; the backend
 * (create_controller) remains the authority on valid values.
 */
export function parseParams(
  values: Record<string, string>,
  defaults: ParamDefaults | undefined,
): { params: Record<string, number | string>; errors: Record<string, string> } {
  const params: Record<string, number | string> = {};
  const errors: Record<string, string> = {};
  for (const [key, def] of Object.entries(defaults ?? {})) {
    const text = (values[key] ?? "").trim();
    if (text === paramText(def)) continue;
    if (Array.isArray(def)) {
      const parts = text.split(",").map((p) => Number(p.trim().replace(",", ".")));
      if (!text || parts.some((n) => Number.isNaN(n) || n <= 0)) errors[key] = "Virgülle ayrılmış pozitif sayılar girin.";
      else params[key] = parts.join(",");
    } else if (typeof def === "number" || def === null) {
      if (!text && def === null) continue;
      const n = Number(text.replace(",", "."));
      if (!text || Number.isNaN(n)) errors[key] = "Sayı girin.";
      else params[key] = n;
    } else {
      params[key] = text;
    }
  }
  return { params, errors };
}

export function validate(
  values: FormValues,
  paramDefaults?: ParamDefaults,
): { errors: FormErrors; request: SimulationStartRequest | null } {
  const errors: FormErrors = {};
  const seed = parseNumber(values.seed);
  if (seed === null || !Number.isInteger(seed) || seed < 0) errors.seed = "0 veya daha büyük bir tam sayı girin.";
  const duration = parseNumber(values.duration);
  if (duration === null || duration < LIMITS.duration.min || duration > LIMITS.duration.max) {
    errors.duration = `${LIMITS.duration.min}–${LIMITS.duration.max} saniye arasında olmalı.`;
  }
  const density = parseNumber(values.density);
  if (density === null || density <= 0 || density > LIMITS.density.max) {
    errors.density = `0'dan büyük ve en fazla ${LIMITS.density.max} olmalı.`;
  }
  const passengers: Partial<PassengerAssumptions> = {};
  for (const key of ["car", "bus", "ambulance"] as const) {
    const value = parseNumber(values.passengers[key]);
    const { min, max } = LIMITS.passengers[key];
    if (value === null || !Number.isInteger(value) || value < min || value > max) {
      errors[key] = `${min}–${max} arası tam sayı.`;
    } else {
      passengers[key] = value;
    }
  }
  const parsed = parseParams(values.controllerParams, paramDefaults);
  if (Object.keys(parsed.errors).length > 0) errors.params = parsed.errors;
  if (Object.keys(errors).length > 0 || !values.scenarioId || !values.controllerId) return { errors, request: null };
  return {
    errors,
    request: {
      scenario_id: values.scenarioId,
      controller_id: values.controllerId,
      seed,
      duration_s: duration,
      density,
      speed: values.speed,
      ambulance_priority: values.ambulancePriority,
      passengers: passengers as PassengerAssumptions,
      controller_params: parsed.params,
    },
  };
}
