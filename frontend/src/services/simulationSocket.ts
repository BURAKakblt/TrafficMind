/**
 * Connection to /ws/simulation with automatic reconnection.
 *
 * - Every connection starts with a `hello` message (current status + latest
 *   frame), so a reconnect rebuilds the client state on its own.
 * - `sequence` increases per message; anything not newer than the last seen
 *   message on this connection is dropped (duplicates / reordering).
 * - Reconnects back off exponentially (1 s .. 10 s) and stop after close().
 * - A ping every 20 s keeps idle proxies from closing the socket.
 */

import type { WsMessage } from "../types/api";
import { WS_SCHEMA_VERSION } from "./config";

export type SocketState = "connecting" | "open" | "reconnecting" | "closed";

export interface SocketCallbacks {
  onMessage: (message: WsMessage) => void;
  onStateChange: (state: SocketState, info: { attempt: number; lastError: string | null }) => void;
}

const MIN_RETRY_MS = 1000;
const MAX_RETRY_MS = 10_000;
const PING_INTERVAL_MS = 20_000;

export class SimulationSocket {
  private socket: WebSocket | null = null;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private pingTimer: ReturnType<typeof setInterval> | null = null;
  private attempt = 0;
  private lastSequence = -1;
  private lastError: string | null = null;
  private closed = false;

  constructor(
    private readonly url: string,
    private readonly callbacks: SocketCallbacks,
  ) {}

  connect(): void {
    this.closed = false;
    this.open();
  }

  /** Close for good: no reconnects, timers cleared. */
  close(): void {
    this.closed = true;
    this.clearTimers();
    this.dropSocket();
    this.emitState("closed");
  }

  /** Force an immediate reconnect attempt (e.g. a "retry" button). */
  reconnectNow(): void {
    if (this.closed) return;
    this.clearTimers();
    this.dropSocket();
    this.attempt = 0;
    this.open();
  }

  private dropSocket(): void {
    const socket = this.socket;
    this.socket = null;
    if (socket) {
      socket.onopen = socket.onclose = socket.onerror = socket.onmessage = null;
      socket.close(1000, "client closed");
    }
  }

  private open(): void {
    this.emitState(this.attempt === 0 ? "connecting" : "reconnecting");
    let socket: WebSocket;
    try {
      socket = new WebSocket(this.url);
    } catch (error) {
      this.lastError = error instanceof Error ? error.message : String(error);
      this.scheduleReconnect();
      return;
    }
    this.socket = socket;
    // A new connection gets a fresh sequence baseline from its hello.
    this.lastSequence = -1;

    socket.onopen = () => {
      this.attempt = 0;
      this.lastError = null;
      this.emitState("open");
      this.pingTimer = setInterval(() => {
        if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "ping" }));
      }, PING_INTERVAL_MS);
    };
    socket.onmessage = (event) => this.handle(event.data);
    socket.onerror = () => {
      this.lastError = "WebSocket bağlantı hatası";
    };
    socket.onclose = (event) => {
      if (this.socket !== socket) return;
      this.socket = null;
      this.clearTimers();
      if (!this.lastError && event.code !== 1000) this.lastError = `bağlantı kapandı (kod ${event.code})`;
      if (!this.closed) this.scheduleReconnect();
    };
  }

  private handle(data: unknown): void {
    if (typeof data !== "string") return;
    let message: WsMessage;
    try {
      message = JSON.parse(data) as WsMessage;
    } catch {
      return;
    }
    if (message.schema_version !== WS_SCHEMA_VERSION) {
      this.lastError = `desteklenmeyen mesaj şeması: ${message.schema_version}`;
      return;
    }
    if (message.type === "hello") {
      this.lastSequence = message.sequence;
    } else if (message.sequence <= this.lastSequence) {
      return;
    } else {
      this.lastSequence = message.sequence;
    }
    this.callbacks.onMessage(message);
  }

  private scheduleReconnect(): void {
    this.attempt += 1;
    this.emitState("reconnecting");
    const delay = Math.min(MAX_RETRY_MS, MIN_RETRY_MS * 2 ** (this.attempt - 1));
    this.retryTimer = setTimeout(() => {
      this.retryTimer = null;
      if (!this.closed) this.open();
    }, delay);
  }

  private clearTimers(): void {
    if (this.retryTimer) clearTimeout(this.retryTimer);
    if (this.pingTimer) clearInterval(this.pingTimer);
    this.retryTimer = null;
    this.pingTimer = null;
  }

  private emitState(state: SocketState): void {
    this.callbacks.onStateChange(state, { attempt: this.attempt, lastError: this.lastError });
  }
}
