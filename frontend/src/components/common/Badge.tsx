import type { ReactNode } from "react";

export type BadgeTone = "ok" | "warn" | "danger" | "info" | "muted" | "accent";

export function Badge({ tone = "muted", children, dot = false }: { tone?: BadgeTone; children: ReactNode; dot?: boolean }) {
  return (
    <span className={`badge badge--${tone}`}>
      {dot && <span className="badge__dot" />}
      {children}
    </span>
  );
}
