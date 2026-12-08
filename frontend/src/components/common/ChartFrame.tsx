import type { ReactElement } from "react";
import { ResponsiveContainer } from "recharts";

/** Fixed-height wrapper so Recharts can measure its container. */
export function ChartFrame({ height = 220, children }: { height?: number; children: ReactElement }) {
  return (
    <div className="chart" style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        {children}
      </ResponsiveContainer>
    </div>
  );
}
