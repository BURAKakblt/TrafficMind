/**
 * Start-form state for POST /api/simulation/start.  Defaults come from the
 * selected scenario (GET /api/scenarios/{id}); while a run is active the
 * form mirrors the run's resolved configuration (status.config).
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../services/api";
import {
  LIMITS,
  type ControllerInfo,
  type PassengerAssumptions,
  type ScenarioSummary,
  type SimulationConfig,
  type SimulationStartRequest,
} from "../types/api";

export interface FormValues {
  scenarioId: string;
  controllerId: string;
  seed: string;
  duration: string;
  density: string;
  speed: number;
  ambulancePriority: boolean;
  passengers: { car: string; bus: string; ambulance: string };
}

export type FormErrors = Partial<Record<"seed" | "duration" | "density" | "car" | "bus" | "ambulance", string>>;

const DEFAULT_PASSENGERS = { car: "1", bus: "40", ambulance: "2" };

function fromConfig(config: SimulationConfig, speed: number): FormValues {
  return {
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

export function validate(values: FormValues): { errors: FormErrors; request: SimulationStartRequest | null } {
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
    },
  };
}

export function useSimulationForm(
  scenarios: ScenarioSummary[] | null,
  controllers: ControllerInfo[] | null,
  activeConfig: SimulationConfig | null,
  activeSpeed: number | null,
) {
  const [values, setValues] = useState<FormValues>({
    scenarioId: "",
    controllerId: "",
    seed: "",
    duration: "",
    density: "",
    speed: 5,
    ambulancePriority: false,
    passengers: DEFAULT_PASSENGERS,
  });

  // First scenario / first available controller once the catalogs load.
  useEffect(() => {
    if (!scenarios?.length || values.scenarioId) return;
    setValues((v) => ({ ...v, scenarioId: scenarios[0].scenario_id }));
  }, [scenarios, values.scenarioId]);
  useEffect(() => {
    if (!controllers?.length) return;
    const current = controllers.find((c) => c.controller_id === values.controllerId);
    if (current?.available) return;
    const firstAvailable = controllers.find((c) => c.available);
    if (firstAvailable) setValues((v) => ({ ...v, controllerId: firstAvailable.controller_id }));
  }, [controllers, values.controllerId]);

  // Scenario defaults (seed, duration, density, passengers) from the backend.
  useEffect(() => {
    if (!values.scenarioId || activeConfig) return;
    const controller = new AbortController();
    api
      .scenario(values.scenarioId, controller.signal)
      .then((detail) =>
        setValues((v) =>
          v.scenarioId !== detail.scenario_id
            ? v
            : {
                ...v,
                seed: String(detail.seed),
                duration: String(detail.duration_s),
                density: String(detail.density),
                passengers: {
                  car: String(detail.passengers.car ?? DEFAULT_PASSENGERS.car),
                  bus: String(detail.passengers.bus ?? DEFAULT_PASSENGERS.bus),
                  ambulance: String(detail.passengers.ambulance ?? DEFAULT_PASSENGERS.ambulance),
                },
              },
        ),
      )
      .catch(() => undefined);
    return () => controller.abort();
    // Only when the scenario changes; editing other fields keeps user values.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [values.scenarioId]);

  // While a run is active, mirror its real configuration.
  useEffect(() => {
    if (activeConfig) setValues((v) => fromConfig(activeConfig, activeSpeed ?? v.speed));
  }, [activeConfig, activeSpeed]);

  const update = useCallback(<K extends keyof FormValues>(key: K, value: FormValues[K]) => {
    setValues((v) => ({ ...v, [key]: value }));
  }, []);
  const updatePassenger = useCallback((key: keyof FormValues["passengers"], value: string) => {
    setValues((v) => ({ ...v, passengers: { ...v.passengers, [key]: value } }));
  }, []);

  const validation = useMemo(() => validate(values), [values]);
  return { values, update, updatePassenger, ...validation };
}
