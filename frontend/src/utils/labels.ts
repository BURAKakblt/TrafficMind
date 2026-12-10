import type { SimulationState } from "../types/api";

export const APPROACH_ORDER = ["north", "east", "south", "west"] as const;

export const APPROACH_LABEL: Record<string, string> = {
  north: "Kuzey",
  south: "Güney",
  east: "Doğu",
  west: "Batı",
};

export function approachLabel(name: string | null | undefined): string {
  if (!name) return "—";
  return APPROACH_LABEL[name] ?? name;
}

export const STATE_LABEL: Record<SimulationState, string> = {
  idle: "Hazır",
  running: "Çalışıyor",
  paused: "Duraklatıldı",
  stopped: "Durduruldu",
  completed: "Tamamlandı",
  error: "Hata",
};

export const SIGNAL_KIND_LABEL: Record<string, string> = {
  green: "Yeşil",
  yellow: "Sarı",
  all_red: "Tüm yönler kırmızı",
};

export const AMBULANCE_STAGE_LABEL: Record<string, string> = {
  approaching: "Kavşağa yaklaşıyor",
  in_junction: "Kavşağın içinde",
  exiting: "Kavşaktan çıkıyor",
  elsewhere: "Besleme yolunda",
};

export const VEHICLE_TYPE_LABEL: Record<string, string> = {
  car: "Otomobil",
  bus: "Otobüs",
  ambulance: "Ambulans",
};

/**
 * Signal axis from the backend phase name, e.g. "north-south-green",
 * "east-west-green:all_red" (managed transitions) or "all-red-1" (SUMO program).
 * The colour stage comes from SignalFrame.kind, not from the name.
 */
export function phaseAxis(phaseName: string): string | null {
  if (phaseName.includes("north-south")) return "Kuzey–Güney";
  if (phaseName.includes("east-west")) return "Doğu–Batı";
  return null;
}

export const CONTROL_MODE_LABEL: Record<string, string> = {
  managed: "Algoritma kontrolünde (güvenlik katmanı)",
  sumo_program: "SUMO sabit programı",
};

/** Human labels and units of the B07 key metrics (experiments/statistics.py KEY_METRICS). */
export const METRIC_INFO: Record<string, { label: string; unit: string; digits?: number }> = {
  "waiting.mean_vehicle_waiting_s": { label: "Ortalama araç beklemesi", unit: "s/araç" },
  "waiting.mean_person_waiting_s": { label: "Ortalama insan beklemesi", unit: "s/kişi" },
  "waiting.total_vehicle_waiting_s": { label: "Toplam araç beklemesi", unit: "araç·s", digits: 0 },
  "waiting.total_person_waiting_s": { label: "Toplam insan beklemesi", unit: "kişi·s", digits: 0 },
  "fairness.max_vehicle_waiting_s": { label: "Maksimum araç beklemesi", unit: "s" },
  "fairness.p95_vehicle_waiting_s": { label: "P95 araç beklemesi", unit: "s" },
  "fairness.share_over_threshold": { label: "Eşiği aşan araç oranı", unit: "oran", digits: 3 },
  "queue.mean_queue_vehicles": { label: "Ortalama kuyruk", unit: "araç", digits: 2 },
  "queue.max_queue_vehicles": { label: "Maksimum kuyruk", unit: "araç", digits: 0 },
  "queue.max_queue_length_m": { label: "Maksimum kuyruk uzunluğu", unit: "m" },
  "throughput.crossed_vehicles": { label: "Kavşaktan geçen araç", unit: "araç", digits: 0 },
  "throughput.crossed_passengers": { label: "Kavşaktan geçen yolcu", unit: "kişi", digits: 0 },
  "throughput.completed_vehicles": { label: "Tamamlanan araç", unit: "araç", digits: 0 },
  "throughput.completed_passengers": { label: "Tamamlanan yolcu", unit: "kişi", digits: 0 },
  "demand.not_departed_vehicles": { label: "Ağa giremeyen araç", unit: "araç", digits: 0 },
  "demand.mean_insertion_delay_s": { label: "Ortalama giriş gecikmesi", unit: "s/araç", digits: 2 },
  "demand.mean_demand_delay_vehicle_s": { label: "Talep gecikmesi (araç)", unit: "s/araç" },
  "demand.mean_demand_delay_person_s": { label: "Talep gecikmesi (kişi)", unit: "s/kişi" },
  "emissions.co2_g": { label: "Tahmini CO₂", unit: "g", digits: 0 },
  "emergency.total_ambulance_waiting_s": { label: "Toplam ambulans beklemesi", unit: "s" },
  "emergency.mean_ambulance_crossing_s": { label: "Ortalama ambulans geçiş süresi", unit: "s" },
  "control.fairness_interventions": { label: "Adalet müdahalesi", unit: "olay" },
};

export function metricLabel(path: string): string {
  return METRIC_INFO[path]?.label ?? path;
}

export function metricUnit(path: string): string {
  return METRIC_INFO[path]?.unit ?? "";
}

export function metricDigits(path: string): number {
  return METRIC_INFO[path]?.digits ?? 1;
}

/**
 * Backend scenario texts may mention internal development stages
 * ("… B06'da eklenecektir"); those clauses are dropped for display.
 */
export function cleanDescription(text: string | undefined): string {
  if (!text) return "";
  const parts = text.split(/(?<=[.;])\s+/).filter((part) => !/\bB\d{2}\b/.test(part));
  return parts.join(" ").replace(/;\s*$/, ".").trim();
}
