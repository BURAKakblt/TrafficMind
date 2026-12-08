/** Shared Recharts styling; colors mirror the CSS tokens in styles/theme.css. */

export const COLORS = {
  vehicle: "#4f8ff7",
  person: "#2dd4bf",
  queue: "#f5b83d",
  ambulance: "#f0525f",
  neutral: "#8b9ab3",
  grid: "#22304a",
  axis: "#7d8ca6",
};

/** Per-controller colors (stable by position in the backend controller list). */
export const SERIES_PALETTE = ["#8b9ab3", "#4f8ff7", "#2dd4bf", "#a78bfa", "#f5b83d", "#f0525f"];

export const axisProps = {
  stroke: COLORS.axis,
  tick: { fill: COLORS.axis, fontSize: 11 },
  tickLine: false,
  axisLine: { stroke: COLORS.grid },
} as const;

export const gridProps = { stroke: COLORS.grid, strokeDasharray: "3 4", vertical: false } as const;

export const tooltipProps = {
  contentStyle: {
    background: "#0f1a2e",
    border: "1px solid #2a3a58",
    borderRadius: 8,
    fontSize: 12,
    color: "#e6edf7",
  },
  labelStyle: { color: "#9fb0c8", marginBottom: 4 },
  itemStyle: { padding: 0 },
  cursor: { stroke: "#3a4d70" },
} as const;

export const legendProps = { wrapperStyle: { fontSize: 12, color: "#9fb0c8" }, iconSize: 10 } as const;
