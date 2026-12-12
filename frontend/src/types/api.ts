/**
 * TypeScript mirrors of the B09 backend schemas (backend/schemas/*.py).
 * Field names and nullability follow the Pydantic models exactly; `null`
 * always means "not measurable" and must never be shown as 0.
 */

// -- catalog (backend/schemas/catalog.py) -------------------------------------

export interface HealthResponse {
  status: string;
  api_version: string;
  simulation_state: SimulationState;
  sumo_version: string | null;
}

export interface TurnRatios {
  right: number;
  straight: number;
  left: number;
}

export interface ApproachDemand {
  vehicles_per_hour: number;
  bus_share: number;
  turns: TurnRatios;
}

export interface AmbulanceEvent {
  approach: string;
  time_s: number;
  turn: string;
}

export interface ScenarioSummary {
  scenario_id: string;
  title: string;
  description: string;
  duration_s: number;
  seed: number;
  density: number;
  total_vehicles_per_hour: number;
  ambulance_count: number;
}

export interface ScenarioDetail extends ScenarioSummary {
  demand: Record<string, ApproachDemand>;
  passengers: Record<string, number>;
  ambulances: AmbulanceEvent[];
  note: string;
}

export interface ScenarioList {
  scenarios: ScenarioSummary[];
}

export type ControllerParamValue = number | string | number[] | null;

export interface ModelInfo {
  algorithm: string;
  version: string | null;
  observation_profile: string;
  observation_size: number;
  action_schema: string;
  decision_interval_s: number;
  device: string | null;
  network: number[] | null;
  training_seed: number | null;
  checkpoint: number | null;
  training_budget: number | null;
  reward: { scale?: number; fairness_weight?: number; vehicle_weight?: number; mode?: string } | null;
  weights_version?: string;
  fairness: { enabled: boolean; max_unserved_s: number };
  soft_threshold_s: number | null;
}

export interface ControllerInfo {
  controller_id: string;
  display_name: string;
  description: string;
  available: boolean;
  unavailable_reason: string | null;
  /** parameter names with default values */
  parameters: Record<string, ControllerParamValue>;
  model?: ModelInfo | null;
}

export interface ControllerList {
  controllers: ControllerInfo[];
}

// -- simulation (backend/schemas/simulation.py) --------------------------------

export type SimulationState = "idle" | "running" | "paused" | "stopped" | "completed" | "error";

export interface PassengerAssumptions {
  car: number;
  bus: number;
  ambulance: number;
}

/** Limits of PassengerAssumptionsModel / SimulationStartRequest. */
export const LIMITS = {
  passengers: {
    car: { min: 1, max: 10 },
    bus: { min: 1, max: 200 },
    ambulance: { min: 1, max: 10 },
  },
  speed: { min: 0.1, max: 100 },
  duration: { min: 1, max: 86_400 },
  density: { min: 0.1, max: 5 },
} as const;

export interface SimulationStartRequest {
  scenario_id: string;
  controller_id: string;
  seed?: number | null;
  duration_s?: number | null;
  speed: number;
  ambulance_priority: boolean;
  density?: number | null;
  passengers?: PassengerAssumptions | null;
  controller_params?: Record<string, number | string | number[]>;
}

export interface SimulationConfig {
  scenario_id: string;
  controller_id: string;
  seed: number;
  duration_s: number;
  ambulance_priority: boolean;
  density: number;
  passengers: PassengerAssumptions;
  controller_params: Record<string, unknown>;
  demand_fingerprint: string | null;
}

export interface SimulationStatus {
  state: SimulationState;
  speed: number;
  time_s: number | null;
  step: number | null;
  duration_s: number | null;
  progress: number | null;
  config: SimulationConfig | null;
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface VehicleFrame {
  id: string;
  type: string;
  vehicle_class: string;
  x: number;
  y: number;
  /** SUMO angle: 0 = north (+y), clockwise */
  heading_deg: number;
  speed_mps: number;
  passengers: number;
  /** current standstill (SUMO waiting time) */
  waiting_time_s: number;
  /** B07 accumulated waiting since departure */
  accumulated_waiting_s: number;
  road_id: string;
  lane_id: string;
  approach: string | null;
}

export type SignalKind = "green" | "yellow" | "all_red";

export interface SignalFrame {
  tls_id: string;
  mode: string;
  kind: SignalKind | string;
  phase_index: number;
  phase_name: string;
  /** SUMO link state string, one character per signal link */
  state: string;
  elapsed_s: number;
  duration_s: number | null;
  target_phase_index: number | null;
  pending_phase_index: number | null;
}

export interface ApproachFrame {
  vehicle_count: number;
  passenger_count: number;
  queue_vehicles: number;
  queue_length_m: number;
  max_waiting_time_s: number;
}

export interface AmbulanceFrame {
  id: string;
  x: number | null;
  y: number | null;
  approach: string | null;
  stage: string;
  exit_approach: string | null;
  distance_to_stop_line_m: number | null;
  speed_mps: number;
  waiting_time_s: number;
  priority_active: boolean;
}

export interface ThroughputFrame {
  crossed_vehicles: number;
  crossed_passengers: number;
  crossed_vehicles_by_approach: Record<string, number>;
  crossed_passengers_by_approach: Record<string, number>;
}

export interface InstantMetrics {
  active_vehicles: number;
  active_passengers: number;
  halted_vehicles: number;
  halted_passengers: number;
  queue_vehicles: number;
  blocked_vehicles: number;
}

export interface CumulativeMetrics {
  departed_vehicles: number;
  completed_vehicles: number;
  completed_passengers: number;
  vehicle_waiting_s: number;
  person_waiting_s: number;
  max_vehicle_waiting_s: number | null;
  blocked_vehicle_seconds: number;
  green_switches: number;
}

export interface PolicyDecision {
  adaptive?: {
    strategy: string;
    selector: string;
    reason: string;
    vehicle_max_wait_s: number;
    vehicles_over90: number;
    recent_changes: Array<{ time_s: number; strategy: string; reason: string }>;
  } | null;
  time_s: number;
  controller_id: string;
  model_version: string | null;
  proposed_action: number | null;
  applied_action: number | null;
  current_phase: string;
  requested_phase: string | null;
  request_status: string | null;
  fairness_intervention: { reason: string; target_phase: string; unserved_s: number } | null;
  ambulance_priority: boolean;
  reason: string;
}

export interface SimulationFrame {
  time_s: number;
  step: number;
  state: SimulationState;
  speed: number;
  vehicles: VehicleFrame[];
  signal: SignalFrame;
  approaches: Record<string, ApproachFrame>;
  ambulances: AmbulanceFrame[];
  priority_vehicle: string | null;
  throughput: ThroughputFrame;
  instant: InstantMetrics;
  cumulative: CumulativeMetrics;
  policy_decision?: PolicyDecision | null;
  fairness_interventions?: number;
}

// -- B07 metric report (simulation/metrics, docs/metrics.md) --------------------

export interface ReportApproach {
  vehicles: number;
  passengers: number;
  mean_vehicle_waiting_s: number | null;
  mean_person_waiting_s: number | null;
  total_person_waiting_s: number;
  max_vehicle_waiting_s: number | null;
  max_consecutive_waiting_s: number | null;
  mean_queue_vehicles: number | null;
  max_queue_vehicles: number;
  mean_queue_length_m: number | null;
  max_queue_length_m: number;
}

export interface MetricsReport {
  run: { simulated_s: number; steps: number; step_length_s: number; wall_clock_s: number | null };
  demand: {
    planned_vehicles: number | null;
    planned_passengers: number | null;
    departed_vehicles: number;
    due_vehicles: number | null;
    not_departed_vehicles: number | null;
    blocked_at_end_vehicles: number;
    max_blocked_vehicles: number;
    not_yet_due_vehicles: number | null;
    insertion_delay_vehicle_s: number | null;
    insertion_delay_person_s: number | null;
    mean_insertion_delay_s: number | null;
    blocked_vehicle_seconds: number;
    mean_demand_delay_vehicle_s: number | null;
    mean_demand_delay_person_s: number | null;
  };
  waiting: {
    population_vehicles: number;
    population_passengers: number;
    total_vehicle_waiting_s: number;
    mean_vehicle_waiting_s: number | null;
    total_person_waiting_s: number;
    mean_person_waiting_s: number | null;
    mean_vehicle_waiting_completed_s: number | null;
    non_emergency_vehicle_waiting_s: number;
    non_emergency_person_waiting_s: number;
    max_consecutive_waiting_s: number | null;
  };
  fairness: {
    max_vehicle_waiting_s: number | null;
    p95_vehicle_waiting_s: number | null;
    waiting_threshold_s: number;
    vehicles_over_threshold: number;
    share_over_threshold: number | null;
    mean_vehicle_waiting_by_approach: Record<string, number | null>;
  };
  queue: {
    mean_queue_vehicles: number | null;
    max_queue_vehicles: number;
    max_queue_length_m: number;
  };
  throughput: {
    crossed_vehicles: number;
    crossed_passengers: number;
    completed_vehicles: number;
    completed_passengers: number;
    active_vehicles_at_end: number;
    active_passengers_at_end: number;
    crossed_vehicles_by_approach: Record<string, number>;
    crossed_passengers_by_approach: Record<string, number>;
  };
  emissions: { co2_g: number | null; note?: string };
  emergency: {
    ambulances_seen: number;
    ambulances_cleared: number;
    total_ambulance_waiting_s: number | null;
    max_ambulance_waiting_s: number | null;
    mean_ambulance_crossing_s: number | null;
    total_priority_active_s: number | null;
  };
  approaches: Record<string, ReportApproach>;
}

export interface MetricsResponse {
  state: SimulationState;
  time_s: number | null;
  /** true once the run is completed or stopped */
  final: boolean;
  report: MetricsReport | null;
}

// -- WebSocket (backend/schemas/websocket.py) ------------------------------------

export type MessageType = "hello" | "status" | "frame" | "completed" | "error" | "pong";

export interface HelloPayload {
  status: SimulationStatus;
  frame: SimulationFrame | null;
}

export interface StatusPayload {
  status: SimulationStatus;
  /** started | paused | resumed | stopped | reset | speed_changed */
  event: string;
}

export interface CompletedPayload {
  status: SimulationStatus;
  report: MetricsReport;
}

export interface ErrorPayload {
  status: SimulationStatus;
  message: string;
}

interface EnvelopeBase<T extends MessageType, P> {
  schema_version: string;
  type: T;
  sequence: number;
  sent_at: string;
  payload: P;
}

export type WsMessage =
  | EnvelopeBase<"hello", HelloPayload>
  | EnvelopeBase<"status", StatusPayload>
  | EnvelopeBase<"frame", SimulationFrame>
  | EnvelopeBase<"completed", CompletedPayload>
  | EnvelopeBase<"error", ErrorPayload>
  | EnvelopeBase<"pong", Record<string, never>>;

// -- network geometry (backend/schemas/network.py) ------------------------------

export type Point = [number, number];

export interface LaneGeometry {
  id: string;
  index: number;
  width_m: number;
  length_m: number;
  speed_mps: number;
  shape: Point[];
  heading_deg: number;
}

export interface EdgeGeometry {
  id: string;
  from_node: string | null;
  to_node: string | null;
  role: "approach" | "exit" | "feeder_in" | "feeder_out" | "internal" | "other" | string;
  direction: string | null;
  lanes: LaneGeometry[];
}

export interface JunctionGeometry {
  id: string;
  type: string;
  x: number;
  y: number;
  shape: Point[];
}

export interface SignalHead {
  link_index: number;
  from_edge: string;
  from_lane: string;
  to_edge: string;
  via_lane: string | null;
  turn: string;
  approach: string | null;
  x: number;
  y: number;
}

export interface TrafficLightGeometry {
  id: string;
  junction_id: string;
  link_count: number;
  signals: SignalHead[];
}

export interface Bounds {
  min_x: number;
  min_y: number;
  max_x: number;
  max_y: number;
}

export interface NetworkGeometry {
  coordinate_system: string;
  units: string;
  angle_convention: string;
  bounds: Bounds;
  net_offset: Point;
  approaches: Record<string, string[]>;
  exits: Record<string, string[]>;
  edges: EdgeGeometry[];
  internal_lanes: LaneGeometry[];
  junctions: JunctionGeometry[];
  traffic_lights: TrafficLightGeometry[];
}

// -- experiments (backend/schemas/experiments.py, experiments/statistics.py) -----

export interface ExperimentGroupInfo {
  group_id: string;
  created_at: string | null;
  runs: number;
  successful: number;
  failed: number;
  scenarios: string[];
  controllers: string[];
  seeds: number[];
  has_summary: boolean;
}

export interface ExperimentGroupList {
  groups: ExperimentGroupInfo[];
}

export interface ExperimentRecord {
  experiment_id: string;
  status: string;
  scenario_id: string;
  controller_id: string;
  ambulance_priority: boolean;
  seed: number;
  training_seed: number | null;
  duration_s: number;
  started_at: string | null;
  finished_at: string | null;
  demand_fingerprint: string | null;
  route_file_sha256: string | null;
  error: { type?: string; message?: string; [key: string]: unknown } | null;
  controller_parameters: Record<string, unknown> | null;
  environment: Record<string, unknown> | null;
  /** B07 report; null for failed runs */
  metrics: MetricsReport | null;
}

export interface ExperimentFilters {
  seed?: number | null;
  scenario_id?: string | null;
  controller_id?: string | null;
  ambulance_priority?: boolean | null;
}

export interface ExperimentGroupDetail {
  group_id: string;
  filters: ExperimentFilters;
  successful: ExperimentRecord[];
  failed: ExperimentRecord[];
}

export type Direction = "lower_is_better" | "higher_is_better";

export interface Describe {
  n: number;
  mean: number | null;
  /** sample std (n-1); null for a single run */
  std: number | null;
  min: number | null;
  max: number | null;
}

export interface SummaryGroupRow {
  scenario_id: string;
  controller_id: string;
  ambulance_priority: boolean;
  duration_s: number;
  n_success: number;
  n_failed: number;
  seeds: number[];
  metrics: Record<string, Describe>;
}

export interface PairedRow {
  scenario_id: string;
  controller_id: string;
  reference_controller: string;
  ambulance_priority: boolean;
  duration_s: number;
  metric: string;
  direction: Direction;
  n_pairs: number;
  /** positive = better than the reference */
  mean_improvement_pct: number | null;
  std_improvement_pct: number | null;
  better: number;
  worse: number;
  ties: number;
  improvement_pct_by_seed: Record<string, number | null>;
}

export interface DemandConsistencyRow {
  scenario_id: string;
  seed: number;
  duration_s: number;
  runs: number;
  fingerprints: string[];
  route_hashes: string[];
  consistent: boolean | null;
}

export interface SummaryBody {
  reference_controller: string;
  groups: SummaryGroupRow[];
  paired: PairedRow[];
  demand_consistency: DemandConsistencyRow[];
  failed: { experiment_id: string; type: string | null; message: string | null }[];
}

export interface ExperimentSummary {
  group_id: string;
  filters: ExperimentFilters & { reference: string };
  summary: SummaryBody;
}

// -- errors (backend/core/errors.py) ---------------------------------------------

export interface ApiErrorBody {
  error: {
    code: "not_found" | "conflict" | "controller_unavailable" | "invalid_request" | "simulation_error" | string;
    message: string;
    details: unknown;
  };
}
