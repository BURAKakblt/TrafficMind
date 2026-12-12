/** Central REST client for the B09 backend (see docs/backend.md). */

import type {
  ApiErrorBody,
  ControllerList,
  ExperimentFilters,
  ExperimentGroupDetail,
  ExperimentGroupList,
  ExperimentSummary,
  HealthResponse,
  MetricsResponse,
  NetworkGeometry,
  ScenarioDetail,
  ScenarioList,
  SimulationFrame,
  SimulationStartRequest,
  SimulationStatus,
} from "../types/api";
import type { ScientificResponse } from "../types/scientific";
import type { V2ResearchResponse } from "../types/v2";
import { API_BASE_URL } from "./config";
import { fromErrorBody, networkError } from "./errors";

type Query = Record<string, string | number | boolean | null | undefined>;

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH";
  body?: unknown;
  query?: Query;
  signal?: AbortSignal;
}

function buildUrl(path: string, query?: Query): string {
  const url = new URL(`${API_BASE_URL}${path}`);
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== null && value !== undefined && value !== "") url.searchParams.set(key, String(value));
  }
  return url.toString();
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const url = buildUrl(path, options.query);
  let response: Response;
  try {
    response = await fetch(url, {
      method: options.method ?? "GET",
      headers: options.body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: options.signal,
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw networkError(API_BASE_URL, cause);
  }
  if (!response.ok) {
    let body: ApiErrorBody | null = null;
    try {
      body = (await response.json()) as ApiErrorBody;
    } catch {
      body = null;
    }
    throw fromErrorBody(response.status, body);
  }
  return (await response.json()) as T;
}

function filterQuery(filters: ExperimentFilters): Query {
  return {
    seed: filters.seed,
    scenario_id: filters.scenario_id,
    controller_id: filters.controller_id,
    ambulance_priority: filters.ambulance_priority,
  };
}

export const api = {
  health: (signal?: AbortSignal) => request<HealthResponse>("/api/health", { signal }),
  scenarios: (signal?: AbortSignal) => request<ScenarioList>("/api/scenarios", { signal }),
  scenario: (id: string, signal?: AbortSignal) =>
    request<ScenarioDetail>(`/api/scenarios/${encodeURIComponent(id)}`, { signal }),
  controllers: (signal?: AbortSignal) => request<ControllerList>("/api/controllers", { signal }),
  network: (signal?: AbortSignal) => request<NetworkGeometry>("/api/network", { signal }),

  simulation: {
    start: (body: SimulationStartRequest) =>
      request<SimulationStatus>("/api/simulation/start", { method: "POST", body }),
    pause: () => request<SimulationStatus>("/api/simulation/pause", { method: "POST" }),
    resume: () => request<SimulationStatus>("/api/simulation/resume", { method: "POST" }),
    stop: () => request<SimulationStatus>("/api/simulation/stop", { method: "POST" }),
    reset: (restart = false) =>
      request<SimulationStatus>("/api/simulation/reset", { method: "POST", body: { restart } }),
    speed: (speed: number) => request<SimulationStatus>("/api/simulation/speed", { method: "PATCH", body: { speed } }),
    status: (signal?: AbortSignal) => request<SimulationStatus>("/api/simulation/status", { signal }),
    state: (signal?: AbortSignal) => request<SimulationFrame>("/api/simulation/state", { signal }),
    metrics: (signal?: AbortSignal) => request<MetricsResponse>("/api/simulation/metrics", { signal }),
  },

  experiments: {
    researchV2: (filters: Query, signal?: AbortSignal) =>
      request<V2ResearchResponse>("/api/experiments/v2-final-v1/v2", { query: filters, signal }),
    scientific: (groupId: string, filters: Query, signal?: AbortSignal) =>
      request<ScientificResponse>(`/api/experiments/${encodeURIComponent(groupId)}/scientific`, { query: filters, signal }),
    download: (groupId: string, file: string) =>
      buildUrl(`/api/experiments/${encodeURIComponent(groupId)}/download/${encodeURIComponent(file)}`),
    groups: (signal?: AbortSignal) => request<ExperimentGroupList>("/api/experiments", { signal }),
    group: (groupId: string, filters: ExperimentFilters, signal?: AbortSignal) =>
      request<ExperimentGroupDetail>(`/api/experiments/${encodeURIComponent(groupId)}`, {
        query: filterQuery(filters),
        signal,
      }),
    summary: (groupId: string, filters: ExperimentFilters, reference: string, signal?: AbortSignal) =>
      request<ExperimentSummary>(`/api/experiments/${encodeURIComponent(groupId)}/summary`, {
        query: { ...filterQuery(filters), reference },
        signal,
      }),
  },
};
