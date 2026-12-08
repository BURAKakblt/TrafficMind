import { useEffect, useRef, useState } from "react";
import { WS_URL } from "../services/config";
import { SimulationSocket, type SocketState } from "../services/simulationSocket";
import type { WsMessage } from "../types/api";

export interface SocketInfo {
  state: SocketState;
  attempt: number;
  lastError: string | null;
  reconnectNow: () => void;
}

/** Owns one /ws/simulation connection for the component's lifetime. */
export function useSimulationSocket(onMessage: (message: WsMessage) => void): SocketInfo {
  const handler = useRef(onMessage);
  handler.current = onMessage;
  const socketRef = useRef<SimulationSocket | null>(null);
  const [info, setInfo] = useState<Omit<SocketInfo, "reconnectNow">>({
    state: "connecting",
    attempt: 0,
    lastError: null,
  });

  useEffect(() => {
    const socket = new SimulationSocket(WS_URL, {
      onMessage: (message) => handler.current(message),
      onStateChange: (state, { attempt, lastError }) => setInfo({ state, attempt, lastError }),
    });
    socketRef.current = socket;
    socket.connect();
    return () => {
      socket.close();
      socketRef.current = null;
    };
  }, []);

  return { ...info, reconnectNow: () => socketRef.current?.reconnectNow() };
}
