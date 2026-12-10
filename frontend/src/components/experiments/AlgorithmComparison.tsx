import type { SummaryGroupRow } from "../../types/api";
import { fmtMeanStd } from "../../utils/format";
import { metricDigits, metricLabel, metricUnit } from "../../utils/labels";
import { Card } from "../common/Card";

const TABLE_METRICS = [
  "waiting.mean_person_waiting_s",
  "waiting.mean_vehicle_waiting_s",
  "demand.mean_demand_delay_person_s",
  "fairness.p95_vehicle_waiting_s",
  "fairness.max_vehicle_waiting_s",
  "queue.mean_queue_vehicles",
  "queue.max_queue_length_m",
  "throughput.crossed_vehicles",
  "throughput.crossed_passengers",
  "emergency.total_ambulance_waiting_s",
  "control.fairness_interventions",
  "emissions.co2_g",
];

interface Props {
  rows: SummaryGroupRow[];
  controllerName: (id: string) => string;
}

/** Multi-seed mean ± sample std per controller and priority setting (summary.groups). */
export function AlgorithmComparison({ rows, controllerName }: Props) {
  return (
    <Card title="Ortalama ± standart sapma" subtitle="Seed'ler üzerinden ortalama ve örneklem standart sapması (n−1); tek koşuda sapma tanımsızdır (—).">
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Algoritma</th>
              <th className="num">n</th>
              {TABLE_METRICS.map((m) => (
                <th key={m} className={`num ${m === "waiting.mean_person_waiting_s" ? "cell-human" : ""}`}>{metricLabel(m)}<span className="th-unit">{metricUnit(m)}</span></th>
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
                  const human = m === "waiting.mean_person_waiting_s";
                  return <td key={m} className={`num ${human ? "cell-human" : ""}`}>{d ? fmtMeanStd(d.mean, d.std, metricDigits(m)) : "—"}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
