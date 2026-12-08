/**
 * Bounded chart series: at most one point per simulated second and at most
 * `max` points.  When full, every second point of the older half is dropped,
 * so the whole run stays visible at a coarser resolution while memory stays
 * bounded for arbitrarily long simulations.
 */

export const MAX_SERIES_POINTS = 600;

export function appendBounded<T extends { t: number }>(series: T[], point: T, max = MAX_SERIES_POINTS): T[] {
  const last = series[series.length - 1];
  if (last && point.t <= last.t) {
    // Same simulated second (or older): replace the last point.
    if (point.t === last.t) return [...series.slice(0, -1), point];
    return series;
  }
  const next = [...series, point];
  if (next.length <= max) return next;
  const half = Math.floor(next.length / 2);
  return [...next.slice(0, half).filter((_, i) => i % 2 === 0), ...next.slice(half)];
}
