/**
 * SUMO network coordinates -> SVG screen coordinates.
 *
 * SUMO: metres, x east, y north (y grows upward).
 * SVG:  y grows downward, so  screenX = x - minX,  screenY = maxY - y.
 * One SVG unit is one metre; the viewBox does the scaling.
 *
 * Angles: SUMO heading 0° = north (+y), clockwise.  In screen space north is
 * "up" (−y) and clockwise stays clockwise, so an SVG `rotate(heading)` of a
 * shape drawn pointing up (toward −y) gives the right orientation.
 */

import type { Bounds, Point } from "../types/api";

export interface Transform {
  x: (x: number) => number;
  y: (y: number) => number;
  width: number;
  height: number;
}

export function makeTransform(bounds: Bounds): Transform {
  return {
    x: (x) => x - bounds.min_x,
    y: (y) => bounds.max_y - y,
    width: bounds.max_x - bounds.min_x,
    height: bounds.max_y - bounds.min_y,
  };
}

export function toPath(shape: Point[], t: Transform, close = false): string {
  if (shape.length === 0) return "";
  const parts = shape.map(([x, y], i) => `${i === 0 ? "M" : "L"}${t.x(x).toFixed(2)},${t.y(y).toFixed(2)}`);
  return parts.join(" ") + (close ? " Z" : "");
}

/** Interpolate angles in degrees along the shortest arc. */
export function lerpAngle(a: number, b: number, alpha: number): number {
  const delta = ((((b - a) % 360) + 540) % 360) - 180;
  return a + delta * alpha;
}

export function lerp(a: number, b: number, alpha: number): number {
  return a + (b - a) * alpha;
}
