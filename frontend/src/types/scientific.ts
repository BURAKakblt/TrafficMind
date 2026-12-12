interface Statistics {
  n: number;
  mean: number | null;
  ci95: [number, number] | null;
}

export interface ScientificDelta {
  improvement_pct: number | null;
  candidate_minus_reference: Statistics;
  reference: number | null;
  candidate: number | null;
}

export interface ScientificPanel {
  attempted: number;
  successful: number;
  cohorts: number;
  stats: Record<string, Statistics>;
  human_vs: Record<string, ScientificDelta>;
  person_vs: Record<string, ScientificDelta>;
  vs_reference: Record<string, ScientificDelta>;
}

export interface ScientificResponse extends ScientificPanel {
  metrics: Record<string, [string, string, boolean | null]>;
  totals: { completed: number; attempted: number; seeds: number; scenarios: number };
  tradeoffs: Record<string, ScientificPanel>;
  transit: ScientificPanel;
  ambulance: Record<string, ScientificDelta> | null;
}
