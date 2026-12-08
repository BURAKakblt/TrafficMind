import type { ApiErrorBody } from "../types/api";

/** An API or network failure with a Turkish, user-facing message. */
export class ApiError extends Error {
  readonly status: number | null;
  readonly code: string;
  /** Original backend message (English), shown as detail. */
  readonly detail: string | null;

  constructor(status: number | null, code: string, message: string, detail: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

const FIELD_NAMES: Record<string, string> = {
  scenario_id: "senaryo",
  controller_id: "algoritma",
  seed: "seed",
  duration_s: "simülasyon süresi",
  speed: "oynatma hızı",
  density: "trafik yoğunluğu",
  car: "otomobil yolcu sayısı",
  bus: "otobüs yolcu sayısı",
  ambulance: "ambulans yolcu sayısı",
  controller_params: "algoritma parametreleri",
};

function describeValidation(details: unknown): string | null {
  if (!Array.isArray(details) || details.length === 0) return null;
  const parts = details.map((d) => {
    const location = Array.isArray(d?.location) ? (d.location as unknown[]) : [];
    const field = String(location[location.length - 1] ?? "");
    const name = FIELD_NAMES[field] ?? field;
    return `${name}: ${d?.message ?? "geçersiz değer"}`;
  });
  return parts.join("; ");
}

/** Map the uniform backend error body ({"error": {code, message, details}}) to Turkish. */
export function fromErrorBody(status: number, body: ApiErrorBody | null): ApiError {
  const code = body?.error?.code ?? "unknown";
  const raw = body?.error?.message ?? null;
  switch (code) {
    case "conflict":
      return new ApiError(status, code, "Bu işlem simülasyonun mevcut durumunda yapılamaz.", raw);
    case "controller_unavailable":
      return new ApiError(
        status,
        code,
        "Seçilen algoritma henüz kullanılamıyor; başka bir algoritmaya otomatik geçiş yapılmadı.",
        raw,
      );
    case "invalid_request": {
      if (raw?.startsWith("invalid controller parameters")) {
        return new ApiError(status, code, "Algoritma parametresi geçersiz; değeri düzeltin veya varsayılanlara dönün.", raw);
      }
      if (raw?.startsWith("invalid scenario parameters")) {
        return new ApiError(status, code, "Senaryo parametresi geçersiz (seed, süre veya yoğunluk).", raw);
      }
      const fields = describeValidation(body?.error?.details);
      return new ApiError(status, code, `Geçersiz istek${fields ? ` (${fields})` : ""}.`, raw);
    }
    case "not_found":
      return new ApiError(status, code, "İstenen kayıt bulunamadı.", raw);
    case "simulation_error":
      return new ApiError(status, code, "Simülasyon çalıştırılamadı (SUMO başlatılamadı veya yanıt vermedi).", raw);
    default:
      return new ApiError(status, code, `Sunucu hatası (HTTP ${status}).`, raw);
  }
}

export function networkError(url: string, cause: unknown): ApiError {
  const detail = cause instanceof Error ? cause.message : String(cause);
  return new ApiError(null, "network", `Backend'e ulaşılamıyor (${url}). Sunucunun çalıştığını kontrol edin.`, detail);
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return String(error);
}

export function errorDetail(error: unknown): string | null {
  return error instanceof ApiError ? error.detail : null;
}
