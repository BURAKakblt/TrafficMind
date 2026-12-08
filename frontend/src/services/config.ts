/** API addresses, configurable via Vite env variables (see .env.example). */

const DEFAULT_API = "http://127.0.0.1:8000";

function trimSlash(value: string): string {
  return value.replace(/\/+$/, "");
}

export const API_BASE_URL = trimSlash(import.meta.env.VITE_API_BASE_URL || DEFAULT_API);

function deriveWsUrl(base: string): string {
  const url = new URL(base);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.pathname = `${trimSlash(url.pathname)}/ws/simulation`;
  return url.toString();
}

export const WS_URL = import.meta.env.VITE_WS_URL || deriveWsUrl(API_BASE_URL);

/** WebSocket envelope version this client understands (backend WS_SCHEMA_VERSION). */
export const WS_SCHEMA_VERSION = "1";
