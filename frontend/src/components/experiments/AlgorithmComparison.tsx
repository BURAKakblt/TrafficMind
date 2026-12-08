import { Bar, BarChart, CartesianGrid, ErrorBar, Legend, Tooltip, XAxis, YAxis } from "recharts";
import type { SummaryGroupRow } from "../../types/api";
import { fmtMeanStd, fmtNumber } from "../../utils/format";
import { metricDigits, metricLabel, metricUnit } from "../../utils/labels";
import { groupLabel } from "../../utils/experiments";
import { Card } from "../common/Card";
import { ChartFrame } from "../common/ChartFrame";
import { COLORS, axisProps, gridProps, legendProps, tooltipProps } from "../common/chartTheme";

const TABLE_METRICS = [
  "waiting.mean_vehicle_waiting_s",
  "waiting.mean_person_waiting_s",
  "fairness.p95_vehicle_waiting_s",
  "fairness.max_vehicle_waiting_s",
  "queue.mean_queue_vehicles",
  "queue.max_queue_length_m",
  "throughput.crossed_vehicles",
  "throughput.crossed_passengers",
  "emissions.co2_g",
];

interface Props {
  rows: SummaryGroupRow[];
  controllerName: (id: string) => string;
}

/** Multi-seed mean ± sample std per controller and priority setting (summary.groups). */
export function AlgorithmComparison({ rows, controllerName }: Props) {
  const chartData = rows.map((row) => {
    const v = row.metrics["waiting.mean_vehicle_waiting_s"];
    const p = row.metrics["waiting.mean_person_waiting_s"];
    return {
      name: groupLabel(row, controllerName),
      vehicle: v?.mean ?? null,
      vehicleStd: v?.std ?? 0,
      person: p?.mean ?? null,
      personStd: p?.std ?? 0,
    };
  });

  return (
    <Card title="Algoritma karşılaştırması" subtitle="Çoklu seed ortalaması ± örneklem standart sapması (n−1); tek koşuda sapma tanımsızdır.">
      <ChartFrame height={240}>
        <BarChart data={chartData} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid {...gridProps} />
          <XAxis {...axisProps} dataKey="name" interval={0} tick={{ ...axisProps.tick, fontSize: 10 }} />
          <YAxis {...axisProps} width={44} />
          <Tooltip {...tooltipProps} cursor={{ fill: "rgba(79,143,247,0.08)" }}
            formatter={(v: unknown) => `${fmtNumber(typeof v === "number" ? v : null, 2)} s`} />
          <Legend {...legendProps} />
          <Bar dataKey="vehicle" name="Ortalama araç beklemesi (s/araç)" fill={COLORS.vehicle} radius={[3, 3, 0, 0]} isAnimationActive={false}>
            <ErrorBar dataKey="vehicleStd" width={6} stroke="#c8d6ec" />
          </Bar>
          <Bar dataKey="person" name="Ortalama insan beklemesi (s/kişi)" fill={COLORS.person} radius={[3, 3, 0, 0]} isAnimationActive={false}>
            <ErrorBar dataKey="personStd" width={6} stroke="#c8d6ec" />
          </Bar>
        </BarChart>
      </ChartFrame>

      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Algoritma</th>
              <th className="num">n</th>
              {TABLE_METRICS.map((m) => (
                <th key={m} className="num">{metricLabel(m)}<span className="th-unit">{metricUnit(m)}</span></th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={`${row.controller_id}-${row.ambulance_priority}-${row.duration_s}`}>
                <td>
                  <div className="cell-strong">{controllerName(row.controller_id)}</div>
                  <div className="muted small">öncelik {row.ambulance_priority ? "açık" : "kapalı"} · {row.duration_s} s · seed {row.seeds.join(", ") || "—"}</div>
                </td>
                <td className="num">{row.n_success}{row.n_failed > 0 && <span className="text-danger"> (+{row.n_failed} başarısız)</span>}</td>
                {TABLE_METRICS.map((m) => {
                  const d = row.metrics[m];
                  return <td key={m} className="num">{d ? fmtMeanStd(d.mean, d.std, metricDigits(m)) : "—"}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
