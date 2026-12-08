import { useEffect, useState } from "react";

export type Route = "live" | "experiments" | "about";

const HASHES: Record<string, Route> = {
  "#/canli": "live",
  "#/deneyler": "experiments",
  "#/hakkinda": "about",
};

export const ROUTE_HASH: Record<Route, string> = {
  live: "#/canli",
  experiments: "#/deneyler",
  about: "#/hakkinda",
};

function read(): Route {
  return HASHES[window.location.hash] ?? "live";
}

/** Minimal hash routing (no router dependency); works with `vite preview` and static hosting. */
export function useHashRoute(): Route {
  const [route, setRoute] = useState<Route>(read);
  useEffect(() => {
    const onChange = () => setRoute(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}
