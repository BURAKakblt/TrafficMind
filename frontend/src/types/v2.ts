interface V2Stats {
  n: number;
  mean: number | null;
  ci95: [number, number] | null;
}

export interface V2ResearchResponse {
  rows: Record<string, V2Stats & { difference: V2Stats; improvement_pct: number | null }>;
  metrics: Record<string, [string, string, boolean | null]>;
  candidate: string;
  candidate_qualified: boolean;
  recommendation: string;
  cohorts: number;
  measured_cohorts: number;
  attempted: number;
  successful: number;
  ambulance: Record<string, { on: V2Stats; off: V2Stats; improvement_pct: number | null }> | null;
}
