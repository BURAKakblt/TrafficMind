/** Number formatting for the Turkish UI. `null`/`undefined` is "not measurable", never 0. */

export const MISSING = "—";

const cache = new Map<string, Intl.NumberFormat>();

function formatter(digits: number): Intl.NumberFormat {
  const key = String(digits);
  let fmt = cache.get(key);
  if (!fmt) {
    fmt = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 0, maximumFractionDigits: digits });
    cache.set(key, fmt);
  }
  return fmt;
}

export function fmtNumber(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return MISSING;
  return formatter(digits).format(value);
}

export function fmtInt(value: number | null | undefined): string {
  return fmtNumber(value, 0);
}

export function fmtPct(value: number | null | undefined, digits = 1, signed = true): string {
  if (value === null || value === undefined || Number.isNaN(value)) return MISSING;
  const text = formatter(digits).format(Math.abs(value));
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return `${signed ? sign : value < 0 ? "−" : ""}%${text}`;
}

/** Seconds as "m:ss" (simulation clock). */
export function fmtClock(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return MISSING;
  const total = Math.max(0, Math.round(seconds));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mm = h > 0 ? String(m).padStart(2, "0") : String(m);
  return `${h > 0 ? `${h}:` : ""}${mm}:${String(s).padStart(2, "0")}`;
}

/** Mass in grams, switching to kg above 10 kg. */
export function fmtMass(grams: number | null | undefined): string {
  if (grams === null || grams === undefined || Number.isNaN(grams)) return MISSING;
  return grams >= 10_000 ? `${fmtNumber(grams / 1000, 1)} kg` : `${fmtNumber(grams, 0)} g`;
}

export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return MISSING;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("tr-TR", { dateStyle: "medium", timeStyle: "short" });
}

/** mean ± std, with std omitted when undefined (single run). */
export function fmtMeanStd(mean: number | null, std: number | null, digits = 1): string {
  if (mean === null) return MISSING;
  return std === null ? fmtNumber(mean, digits) : `${fmtNumber(mean, digits)} ± ${fmtNumber(std, digits)}`;
}

/** Formatted value with its unit, or "—" alone when not measurable. */
export function withUnit(value: number | null | undefined, unit: string, digits = 1): string {
  const text = fmtNumber(value, digits);
  return text === MISSING ? MISSING : `${text} ${unit}`;
}
