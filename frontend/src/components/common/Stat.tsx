import type { ReactNode } from "react";

interface StatProps {
  label: string;
  value: string;
  unit?: string;
  hint?: ReactNode;
  tone?: "default" | "accent" | "warn" | "danger" | "muted";
}

/** One metric value. Pass already-formatted text; "—" marks unmeasurable values. */
export function Stat({ label, value, unit, hint, tone = "default" }: StatProps) {
  const missing = value === "—";
  return (
    <div className={`stat stat--${missing ? "muted" : tone}`} title={typeof hint === "string" ? hint : undefined}>
      <div className="stat__label">{label}</div>
      <div className="stat__value">
        {value}
        {unit && !missing && <span className="stat__unit">{unit}</span>}
      </div>
      {hint && typeof hint !== "string" && <div className="stat__hint">{hint}</div>}
    </div>
  );
}
