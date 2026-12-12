/** Shared Recharts styling; colors mirror the CSS tokens in styles/theme.css. */

export const COLORS = {
  vehicle: "#2563eb",
  person: "#0f766e",
  queue: "#b45309",
  ambulance: "#dc2626",
  neutral: "#526277",
  violet: "#7c3aed",
  grid: "#e2e8f0",
  axis: "#526277",
};

/** Per-controller colors (stable by position in the backend controller list). */
export const SERIES_PALETTE = ["#526277", "#2563eb", "#0f766e", "#7c3aed", "#b45309", "#dc2626"];

export const axisProps = {
  stroke: COLORS.axis,
  tick: { fill: COLORS.axis, fontSize: 11.5 },
  tickLine: false,
  axisLine: { stroke: COLORS.grid },
} as const;

export const gridProps = { stroke: COLORS.grid, strokeDasharray: "3 4", vertical: false } as const;

export const tooltipProps = {
  contentStyle: {
    background: "#ffffff",
    border: "1px solid #475569",
    borderRadius: 8,
    fontSize: 12,
    color: "#1e293b",
  },
  labelStyle: { color: "#475569", marginBottom: 4, fontWeight: 600 },
  itemStyle: { padding: 0 },
  cursor: { stroke: "#475569" },
} as const;

export const legendProps = { wrapperStyle: { fontSize: 12, color: "#475569" }, iconSize: 10 } as const;

/** Axis title (unit) for Recharts YAxis `label`. */
export function axisLabel(value: string, side: "left" | "right" = "left") {
  return {
    value,
    angle: side === "left" ? -90 : 90,
    position: side === "left" ? ("insideLeft" as const) : ("insideRight" as const),
    style: { fill: COLORS.axis, fontSize: 11, textAnchor: "middle" as const },
    offset: 12,
  };
}
