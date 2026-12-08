/**
 * Visual smoothing between two real frames.
 *
 * Positions are interpolated from the previous frame to the current one over
 * the measured interval between their arrivals (one frame of display lag).
 * Nothing is extrapolated beyond the latest real frame.  When the run is not
 * running the animation loop stops and vehicles sit at their last real
 * positions.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import type { VehicleFrame } from "../types/api";
import { lerp, lerpAngle } from "../utils/geometry";
import type { FrameSample } from "./useLiveSimulation";

export interface DrawnVehicle {
  vehicle: VehicleFrame;
  x: number;
  y: number;
  heading: number;
}

/** Larger jumps (lane teleport, skipped steps at high speed) are not tweened. */
const MAX_TWEEN_M = 25;
const MIN_INTERVAL_MS = 40;
const MAX_INTERVAL_MS = 1500;

export function useInterpolatedVehicles(
  current: FrameSample | null,
  previous: FrameSample | null,
  animate: boolean,
): DrawnVehicle[] {
  const [alpha, setAlpha] = useState(1);
  const raf = useRef<number | null>(null);

  const interval = useMemo(() => {
    if (!current || !previous) return MIN_INTERVAL_MS;
    return Math.min(MAX_INTERVAL_MS, Math.max(MIN_INTERVAL_MS, current.at - previous.at));
  }, [current, previous]);

  useEffect(() => {
    if (!animate || !current || !previous) {
      setAlpha(1);
      return;
    }
    const tick = () => {
      const a = Math.min(1, (performance.now() - current.at) / interval);
      setAlpha(a);
      raf.current = a < 1 ? requestAnimationFrame(tick) : null;
    };
    raf.current = requestAnimationFrame(tick);
    return () => {
      if (raf.current !== null) cancelAnimationFrame(raf.current);
      raf.current = null;
    };
  }, [animate, current, previous, interval]);

  const previousById = useMemo(() => {
    const map = new Map<string, VehicleFrame>();
    for (const v of previous?.frame.vehicles ?? []) map.set(v.id, v);
    return map;
  }, [previous]);

  if (!current) return [];
  const a = animate ? alpha : 1;
  return current.frame.vehicles.map((v) => {
    const p = previousById.get(v.id);
    if (!p || a >= 1 || Math.hypot(v.x - p.x, v.y - p.y) > MAX_TWEEN_M) {
      return { vehicle: v, x: v.x, y: v.y, heading: v.heading_deg };
    }
    return { vehicle: v, x: lerp(p.x, v.x, a), y: lerp(p.y, v.y, a), heading: lerpAngle(p.heading_deg, v.heading_deg, a) };
  });
}
