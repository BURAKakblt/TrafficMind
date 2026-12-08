/**
 * Live simulation state built only from real backend data:
 * WebSocket messages (status, frame, completed, error) plus the B07 report
 * from GET /api/simulation/metrics (polled while a run is active, because
 * frames carry no averages or CO₂).
 *
 * Run identity: `status.started_at` of the run.  A status with a different
 * started_at means a new run, a status without one (idle) means reset; both
 * clear frames, chart series and the report.  Report responses are tagged
 * with the run they were requested for and dropped if the run changed, so
 * data of an old run never leaks into a new one.
 */

import { useCallback, useEffect, useReducer, useRef } from "react";
import { api } from "../services/api";
import type {
  MetricsReport,
  MetricsResponse,
  SimulationFrame,
  SimulationStatus,
  WsMessage,
} from "../types/api";
import { appendBounded } from "../utils/series";
import { useSimulationSocket, type SocketInfo } from "./useSimulationSocket";

export interface TimePoint {
  t: number;
  vehicleWaiting: number;
  personWaiting: number;
  haltedVehicles: number;
  haltedPassengers: number;
  crossedVehicles: number;
  crossedPassengers: number;
  ambulances: number;
  priorityActive: number;
}

export interface MeanPoint {
  t: number;
  meanVehicleWaiting: number | null;
  meanPersonWaiting: number | null;
}

export interface FrameSample {
  frame: SimulationFrame;
  /** performance.now() at arrival */
  at: number;
}

export interface LiveState {
  status: SimulationStatus | null;
  runId: string | null;
  current: FrameSample | null;
  previous: FrameSample | null;
  series: TimePoint[];
  means: MeanPoint[];
  report: MetricsReport | null;
  reportFinal: boolean;
  lastEvent: string | null;
  simulationError: string | null;
}

type Action =
  | { type: "status"; status: SimulationStatus; event?: string }
  | { type: "frame"; frame: SimulationFrame; at: number }
  | { type: "report"; runId: string | null; response: MetricsResponse }
  | { type: "completed"; status: SimulationStatus; report: MetricsReport }
  | { type: "error"; status: SimulationStatus; message: string };

const EMPTY_RUN = {
  current: null,
  previous: null,
  series: [] as TimePoint[],
  means: [] as MeanPoint[],
  report: null,
  reportFinal: false,
};

const INITIAL: LiveState = {
  status: null,
  runId: null,
  ...EMPTY_RUN,
  lastEvent: null,
  simulationError: null,
};

function applyStatus(state: LiveState, status: SimulationStatus): LiveState {
  const runId = status.started_at;
  if (runId === state.runId) return { ...state, status };
  // New run (different start time) or reset (no run): drop all run data.
  return { ...state, ...EMPTY_RUN, status, runId, simulationError: status.error };
}

function withFrameTime(status: SimulationStatus, frame: SimulationFrame): SimulationStatus {
  const duration = status.duration_s;
  return {
    ...status,
    time_s: frame.time_s,
    step: frame.step,
    progress: duration ? Math.min(frame.time_s / duration, 1) : status.progress,
  };
}

function point(frame: SimulationFrame): TimePoint {
  return {
    t: frame.time_s,
    vehicleWaiting: frame.cumulative.vehicle_waiting_s,
    personWaiting: frame.cumulative.person_waiting_s,
    haltedVehicles: frame.instant.halted_vehicles,
    haltedPassengers: frame.instant.halted_passengers,
    crossedVehicles: frame.throughput.crossed_vehicles,
    crossedPassengers: frame.throughput.crossed_passengers,
    ambulances: frame.ambulances.length,
    priorityActive: frame.priority_vehicle ? 1 : 0,
  };
}

function addMean(means: MeanPoint[], t: number | null, report: MetricsReport): MeanPoint[] {
  const time = t ?? report.run.simulated_s;
  return appendBounded(means, {
    t: time,
    meanVehicleWaiting: report.waiting.mean_vehicle_waiting_s,
    meanPersonWaiting: report.waiting.mean_person_waiting_s,
  });
}

function reducer(state: LiveState, action: Action): LiveState {
  switch (action.type) {
    case "status": {
      const next = applyStatus(state, action.status);
      return { ...next, lastEvent: action.event ?? next.lastEvent };
    }
    case "frame": {
      // Frames only belong to an active or just-finished run.
      if (!state.runId || state.status?.state === "idle") return state;
      const sample = { frame: action.frame, at: action.at };
      const last = state.current?.frame;
      if (last && action.frame.time_s < last.time_s) {
        // Time went backwards: a new run whose status we have not seen yet.
        return { ...state, ...EMPTY_RUN, current: sample, series: [point(action.frame)] };
      }
      return {
        ...state,
        // Frames are more frequent than status messages: keep the clock current.
        status: state.status ? withFrameTime(state.status, action.frame) : state.status,
        previous: state.current,
        current: sample,
        series: appendBounded(state.series, point(action.frame)),
      };
    }
    case "report": {
      if (action.runId !== state.runId || !action.response.report) return state;
      return {
        ...state,
        report: action.response.report,
        reportFinal: action.response.final,
        means: addMean(state.means, action.response.time_s, action.response.report),
      };
    }
    case "completed": {
      const next = applyStatus(state, action.status);
      return {
        ...next,
        report: action.report,
        reportFinal: true,
        means: addMean(next.means, action.status.time_s, action.report),
        lastEvent: "completed",
      };
    }
    case "error": {
      const next = applyStatus(state, action.status);
      return { ...next, simulationError: action.message, lastEvent: "error" };
    }
  }
}

const REPORT_INTERVAL_MS = 2000;

export interface LiveSimulation extends LiveState {
  socket: SocketInfo;
  /** Apply a status returned by a REST command (keeps the UI in sync without WS). */
  applyStatus: (status: SimulationStatus) => void;
}

export function useLiveSimulation(): LiveSimulation {
  const [state, dispatch] = useReducer(reducer, INITIAL);

  const onMessage = useCallback((message: WsMessage) => {
    const at = performance.now();
    switch (message.type) {
      case "hello":
        dispatch({ type: "status", status: message.payload.status, event: "connected" });
        if (message.payload.frame) dispatch({ type: "frame", frame: message.payload.frame, at });
        break;
      case "status":
        dispatch({ type: "status", status: message.payload.status, event: message.payload.event });
        break;
      case "frame":
        dispatch({ type: "frame", frame: message.payload, at });
        break;
      case "completed":
        dispatch({ type: "completed", status: message.payload.status, report: message.payload.report });
        break;
      case "error":
        dispatch({ type: "error", status: message.payload.status, message: message.payload.message });
        break;
      case "pong":
        break;
    }
  }, []);

  const socket = useSimulationSocket(onMessage);

  // Initial status over REST, so the page works even before the socket opens.
  useEffect(() => {
    const controller = new AbortController();
    api.simulation
      .status(controller.signal)
      .then((status) => dispatch({ type: "status", status }))
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  // B07 report: polled while running, fetched once when paused/stopped or
  // when a finished run is shown without its "completed" message.
  const runId = state.runId;
  const runState = state.status?.state;
  const haveFinal = state.reportFinal;
  const runIdRef = useRef(runId);
  runIdRef.current = runId;
  useEffect(() => {
    if (!runId || !runState || runState === "idle" || runState === "error") return;
    if (runState === "completed" && haveFinal) return;
    const controller = new AbortController();
    const fetchReport = () => {
      const requestedFor = runIdRef.current;
      api.simulation
        .metrics(controller.signal)
        .then((response) => dispatch({ type: "report", runId: requestedFor, response }))
        .catch(() => undefined);
    };
    fetchReport();
    const timer = runState === "running" ? setInterval(fetchReport, REPORT_INTERVAL_MS) : null;
    return () => {
      if (timer) clearInterval(timer);
      controller.abort();
    };
  }, [runId, runState, haveFinal]);

  const applyStatusCb = useCallback((status: SimulationStatus) => dispatch({ type: "status", status }), []);

  return { ...state, socket, applyStatus: applyStatusCb };
}
