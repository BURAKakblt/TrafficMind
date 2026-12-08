import type { ExperimentRecord, SummaryGroupRow } from "../types/api";

/** Value at a dotted path of a B07 report (same rule as experiments/statistics.metric_value). */
export function metricValue(report: unknown, path: string): number | null {
  let value: unknown = report;
  for (const part of path.split(".")) {
    if (!value || typeof value !== "object") return null;
    value = (value as Record<string, unknown>)[part];
  }
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function mean(values: number[]): number | null {
  return values.length === 0 ? null : values.reduce((a, b) => a + b, 0) / values.length;
}

/** Mean of a metric over successful records; null when no record has a value. */
export function recordMean(records: ExperimentRecord[], path: string): { mean: number | null; n: number } {
  const values = records.map((r) => metricValue(r.metrics, path)).filter((v): v is number => v !== null);
  return { mean: mean(values), n: values.length };
}

/** (value − reference) / |reference| × 100, null if the reference is 0 or missing. */
export function changePct(value: number | null, reference: number | null): number | null {
  if (value === null || reference === null || reference === 0) return null;
  return ((value - reference) / Math.abs(reference)) * 100;
}

export function groupLabel(row: Pick<SummaryGroupRow, "controller_id" | "ambulance_priority">, names: (id: string) => string): string {
  return `${names(row.controller_id)} · öncelik ${row.ambulance_priority ? "açık" : "kapalı"}`;
}

export const RUN_COMMAND =
  ".venv/bin/python -m experiments.run_experiments \\\n" +
  "    --scenarios balanced_traffic unbalanced_traffic public_transport_heavy \\\n" +
  "    --controllers fixed_time density_based --seeds 42 43 44 45 46 --duration 300";
