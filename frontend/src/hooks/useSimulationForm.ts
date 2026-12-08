/**
 * Start-form state for POST /api/simulation/start.  Defaults come from the
 * selected scenario (GET /api/scenarios/{id}); while a run is active the
 * form mirrors the run's resolved configuration (status.config).
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../services/api";
import type { ControllerInfo, ScenarioSummary, SimulationConfig } from "../types/api";
import {
  DEFAULT_PASSENGERS,
  defaultParams,
  fromConfig,
  validate,
  type FormValues,
} from "../utils/startRequest";

export type { FormErrors, FormValues } from "../utils/startRequest";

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
    controllerParams: {},
  });
  const paramDefaults = controllers?.find((c) => c.controller_id === values.controllerId)?.parameters;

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

  // Parameter defaults of the selected controller (reset on controller change).
  useEffect(() => {
    if (activeConfig) return;
    setValues((v) => ({ ...v, controllerParams: defaultParams(paramDefaults) }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [values.controllerId, controllers]);

  // While a run is active, mirror its real configuration.
  useEffect(() => {
    if (!activeConfig) return;
    const defaults = controllers?.find((c) => c.controller_id === activeConfig.controller_id)?.parameters;
    setValues((v) => fromConfig(activeConfig, activeSpeed ?? v.speed, defaults));
  }, [activeConfig, activeSpeed, controllers]);

  const update = useCallback(<K extends keyof FormValues>(key: K, value: FormValues[K]) => {
    setValues((v) => ({ ...v, [key]: value }));
  }, []);
  const updatePassenger = useCallback((key: keyof FormValues["passengers"], value: string) => {
    setValues((v) => ({ ...v, passengers: { ...v.passengers, [key]: value } }));
  }, []);

  const updateParam = useCallback((key: string, value: string) => {
    setValues((v) => ({ ...v, controllerParams: { ...v.controllerParams, [key]: value } }));
  }, []);
  const resetParams = useCallback(() => {
    setValues((v) => ({ ...v, controllerParams: defaultParams(paramDefaults) }));
  }, [paramDefaults]);

  const validation = useMemo(() => validate(values, paramDefaults), [values, paramDefaults]);
  return { values, update, updatePassenger, updateParam, resetParams, paramDefaults, ...validation };
}
