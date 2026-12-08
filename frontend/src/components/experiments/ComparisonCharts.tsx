import { Bar, BarChart, CartesianGrid, ErrorBar, Legend, Tooltip, XAxis, YAxis } from "recharts";
import type { SummaryGroupRow } from "../../types/api";
import { fmtMeanStd, fmtNumber } from "../../utils/format";
import { metricDigits } from "../../utils/labels";
import { ChartCard } from "../common/ChartCard";
import { COLORS, axisLabel, axisProps, gridProps, legendProps, tooltipProps } from "../common/chartTheme";

interface BarSpec {
  metric: string;
  name: string;
  color: string;
  axis?: "left" | "right";
}

interface Props {
  rows: SummaryGroupRow[];
  controllerName: (id: string) => string;
}

function shortLabel(row: SummaryGroupRow, names: (id: string) => string): string {
  return `${names(row.controller_id)}|öncelik ${row.ambulance_priority ? "açık" : "kapalı"}`;
}

/** Two-line category tick: algorithm on the first line, priority setting below. */
function GroupTick({ x, y, payload }: { x?: number; y?: number; payload?: { value: string } }) {
  const [name, priority] = String(payload?.value ?? "").split("|");
  return (
    <g transform={`translate(${x ?? 0},${y ?? 0})`}>
      <text dy={12} textAnchor="middle" fill={COLORS.axis} fontSize={11.5} fontWeight={600}>{name}</text>
      <text dy={26} textAnchor="middle" fill={COLORS.axis} fontSize={10.5}>{priority}</text>
    </g>
  );
}

/**
 * Bars of the multi-seed mean with ±1 sample std error bars (summary.groups).
 * A missing std (single run) draws no error bar; the tooltip shows "—".
 */
function MetricBars({ rows, names, bars, units }: { rows: SummaryGroupRow[]; names: (id: string) => string; bars: BarSpec[]; units: [string, string?] }) {
  const data = rows.map((row) => {
    const point: Record<string, string | number | null> = { name: shortLabel(row, names) };
    bars.forEach((b, i) => {
      const d = row.metrics[b.metric];
      point[`m${i}`] = d?.mean ?? null;
      point[`s${i}`] = d?.std ?? null;
      point[`t${i}`] = d ? fmtMeanStd(d.mean, d.std, metricDigits(b.metric)) : "—";
    });
    return point;
  });
  const hasRight = bars.some((b) => b.axis === "right");
  return (
    <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 4 }}>
      <CartesianGrid {...gridProps} />
      <XAxis {...axisProps} dataKey="name" interval={0} tick={<GroupTick />} height={40} />
      <YAxis {...axisProps} yAxisId="left" width={56} tickFormatter={(v) => fmtNumber(v, 0)} label={axisLabel(units[0])} />
      {hasRight && <YAxis {...axisProps} yAxisId="right" orientation="right" width={56} tickFormatter={(v) => fmtNumber(v, 0)} label={axisLabel(units[1] ?? "", "right")} />}
      <Tooltip
        {...tooltipProps}
        cursor={{ fill: "rgba(59,130,246,0.08)" }}
        formatter={(_v: unknown, _n: unknown, item: { dataKey?: unknown; payload?: Record<string, unknown> }) => {
          const index = String(item.dataKey ?? "").slice(1);
          return String(item.payload?.[`t${index}`] ?? "—");
        }}
        labelFormatter={(label: unknown) => String(label).replace("|", " · ")}
      />
      <Legend {...legendProps} />
      {bars.map((b, i) => (
        <Bar key={b.metric} yAxisId={b.axis ?? "left"} dataKey={`m${i}`} name={b.name} fill={b.color} radius={[3, 3, 0, 0]} isAnimationActive={false} maxBarSize={56}>
          <ErrorBar dataKey={`s${i}`} width={6} stroke="#e2e8f0" strokeWidth={1.2} />
        </Bar>
      ))}
    </BarChart>
  );
}

export function ComparisonCharts({ rows, controllerName }: Props) {
  if (rows.length === 0) return null;
  const chart = (bars: BarSpec[], units: [string, string?]) => () => <MetricBars rows={rows} names={controllerName} bars={bars} units={units} />;
  const note = "Çubuk: seed ortalaması · çizgi: ±1 standart sapma";
  return (
    <div className="exp-chart-grid">
      <ChartCard
        className="exp-chart--primary"
        title="Ortalama insan beklemesi"
        subtitle={`Birincil ölçüt: kişi başına bekleme (s/kişi) · ${note}`}
        height={260}
        chart={chart([{ metric: "waiting.mean_person_waiting_s", name: "Ortalama insan beklemesi (s/kişi)", color: COLORS.person }], ["s/kişi"])}
      />
      <ChartCard
        title="Ortalama araç beklemesi"
        subtitle={`Araç başına bekleme (s/araç) · ${note}`}
        chart={chart([{ metric: "waiting.mean_vehicle_waiting_s", name: "Ortalama araç beklemesi (s/araç)", color: COLORS.vehicle }], ["s/araç"])}
      />
      <ChartCard
        title="P95 ve maksimum bekleme"
        subtitle={`Adalet: araçların %95'inin altında kaldığı süre ve en uzun bekleme (s) · ${note}`}
        chart={chart([
          { metric: "fairness.p95_vehicle_waiting_s", name: "P95 (s)", color: COLORS.violet },
          { metric: "fairness.max_vehicle_waiting_s", name: "Maksimum (s)", color: COLORS.ambulance },
        ], ["saniye"])}
      />
      <ChartCard
        title="Kavşaktan geçişler"
        subtitle={`Geçen araç (sol) ve yolcu (sağ) · ${note}`}
        chart={chart([
          { metric: "throughput.crossed_vehicles", name: "Geçen araç", color: COLORS.vehicle },
          { metric: "throughput.crossed_passengers", name: "Geçen yolcu", color: COLORS.person, axis: "right" },
        ], ["araç", "kişi"])}
      />
      <ChartCard
        title="Kuyruk"
        subtitle={`Ortalama kuyruk (araç, sol) ve maksimum kuyruk uzunluğu (m, sağ) · ${note}`}
        chart={chart([
          { metric: "queue.mean_queue_vehicles", name: "Ortalama kuyruk (araç)", color: COLORS.queue },
          { metric: "queue.max_queue_length_m", name: "Maks. kuyruk uzunluğu (m)", color: COLORS.neutral, axis: "right" },
        ], ["araç", "metre"])}
      />
    </div>
  );
}
