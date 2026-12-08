/** Shared Recharts styling; colors mirror the CSS tokens in styles/theme.css. */

export const COLORS = {
  vehicle: "#3b82f6",
  person: "#2dd4bf",
  queue: "#fbbf24",
  ambulance: "#ef4444",
  neutral: "#94a3b8",
  violet: "#a78bfa",
  grid: "#263449",
  axis: "#94a3b8",
};

/** Per-controller colors (stable by position in the backend controller list). */
export const SERIES_PALETTE = ["#94a3b8", "#3b82f6", "#2dd4bf", "#a78bfa", "#fbbf24", "#ef4444"];

export const axisProps = {
  stroke: COLORS.axis,
  tick: { fill: COLORS.axis, fontSize: 11.5 },
  tickLine: false,
  axisLine: { stroke: COLORS.grid },
} as const;

export const gridProps = { stroke: COLORS.grid, strokeDasharray: "3 4", vertical: false } as const;

export const tooltipProps = {
  contentStyle: {
    background: "#111c2d",
    border: "1px solid #34445e",
    borderRadius: 8,
    fontSize: 12,
    color: "#f1f5f9",
  },
  labelStyle: { color: "#cbd5e1", marginBottom: 4, fontWeight: 600 },
  itemStyle: { padding: 0 },
  cursor: { stroke: "#34445e" },
} as const;

export const legendProps = { wrapperStyle: { fontSize: 12, color: "#cbd5e1" }, iconSize: 10 } as const;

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
