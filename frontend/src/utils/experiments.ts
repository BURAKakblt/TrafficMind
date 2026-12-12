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

/**
 * Category label for a summary group.  The backend groups by scenario,
 * controller, priority *and duration*, so the duration is added whenever
 * the shown rows mix durations; otherwise two bars would share one label.
 */
export function comparisonLabel(
  row: Pick<SummaryGroupRow, "controller_id" | "ambulance_priority" | "duration_s">,
  names: (id: string) => string,
  mixedDurations: boolean,
): string {
  const priority = `öncelik ${row.ambulance_priority ? "açık" : "kapalı"}`;
  return `${names(row.controller_id)}|${mixedDurations ? `${priority} · ${row.duration_s} s` : priority}`;
}

export function hasMixedDurations(rows: Pick<SummaryGroupRow, "duration_s">[]): boolean {
  return new Set(rows.map((r) => r.duration_s)).size > 1;
}

/** Controllers with at least one successful run (only those are compared). */
export function comparedControllers(rows: Pick<SummaryGroupRow, "controller_id" | "n_success">[]): string[] {
  return [...new Set(rows.filter((r) => r.n_success > 0).map((r) => r.controller_id))].sort();
}

export function sameDemand(a: ExperimentRecord, b: ExperimentRecord): boolean {
  return a.seed === b.seed && a.scenario_id === b.scenario_id && a.duration_s === b.duration_s
    && Boolean(a.demand_fingerprint && a.route_file_sha256)
    && a.demand_fingerprint === b.demand_fingerprint && a.route_file_sha256 === b.route_file_sha256;
}

/** Show aggregate comparisons only for cohorts with equal verified demand sets. */
export function matchedComparisonGroups(rows: SummaryGroupRow[], records: ExperimentRecord[]): SummaryGroupRow[][] {
  const cohorts = new Map<string, SummaryGroupRow[]>();
  for (const row of rows) {
    const members = records.filter((r) => r.scenario_id === row.scenario_id &&
      r.controller_id === row.controller_id && r.duration_s === row.duration_s &&
      r.ambulance_priority === row.ambulance_priority).sort((a, b) => a.seed - b.seed);
    if (!members.length || members.length !== row.n_success ||
        members.some((r) => !r.demand_fingerprint || !r.route_file_sha256)) continue;
    const key = JSON.stringify([row.scenario_id, row.duration_s, row.ambulance_priority,
      members.map((r) => [r.seed, r.demand_fingerprint, r.route_file_sha256])]);
    const group = cohorts.get(key) ?? [];
    group.push(row);
    cohorts.set(key, group);
  }
  return [...cohorts.values()].filter((group) => group.length > 1);
}

export const RUN_COMMAND =
  ".venv/bin/python -m experiments.run_experiments \\\n" +
  "    --scenarios balanced_traffic unbalanced_traffic public_transport_heavy \\\n" +
  "    --controllers fixed_time density_based standard_dqn human_centric_dqn \\\n" +
  "    --seeds 610 --duration 300 --ambulance-priority on --group demo-610";

/** RUN_COMMAND without shell line continuations (for the copy button). */
export const RUN_COMMAND_ONE_LINE = RUN_COMMAND.replace(/\\\n\s*/g, "");
