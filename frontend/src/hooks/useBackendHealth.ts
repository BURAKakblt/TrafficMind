import { useEffect, useState } from "react";
import { api } from "../services/api";
import type { HealthResponse } from "../types/api";

const INTERVAL_MS = 10_000;

export interface BackendHealth {
  health: HealthResponse | null;
  reachable: boolean | null;
}

/**
 * Polls /api/health so the header can show whether the REST API is reachable.
 * Changing `recheckKey` (e.g. the WebSocket reconnecting) checks immediately.
 */
export function useBackendHealth(recheckKey?: unknown): BackendHealth {
  const [state, setState] = useState<BackendHealth>({ health: null, reachable: null });

  useEffect(() => {
    let controller: AbortController | null = null;
    const check = () => {
      controller?.abort();
      controller = new AbortController();
      const signal = controller.signal;
      api
        .health(signal)
        .then((health) => !signal.aborted && setState({ health, reachable: true }))
        .catch(() => !signal.aborted && setState((prev) => ({ health: prev.health, reachable: false })));
    };
    check();
    const timer = setInterval(check, INTERVAL_MS);
    return () => {
      clearInterval(timer);
      controller?.abort();
    };
  }, [recheckKey]);

  return state;
}
