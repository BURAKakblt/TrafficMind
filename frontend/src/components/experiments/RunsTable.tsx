import type { ExperimentRecord } from "../../types/api";
import { fmtDateTime, fmtInt, fmtNumber } from "../../utils/format";
import { metricValue } from "../../utils/experiments";
import { Card } from "../common/Card";

const COLUMNS: { path: string; label: string; digits: number }[] = [
  { path: "waiting.mean_vehicle_waiting_s", label: "Ort. araç bekl. (s)", digits: 1 },
  { path: "waiting.mean_person_waiting_s", label: "Ort. insan bekl. (s)", digits: 1 },
  { path: "fairness.p95_vehicle_waiting_s", label: "P95 (s)", digits: 1 },
  { path: "fairness.max_vehicle_waiting_s", label: "Maks. (s)", digits: 0 },
  { path: "queue.mean_queue_vehicles", label: "Ort. kuyruk (araç)", digits: 2 },
  { path: "throughput.crossed_vehicles", label: "Geçen araç", digits: 0 },
  { path: "throughput.crossed_passengers", label: "Geçen yolcu", digits: 0 },
  { path: "emergency.total_ambulance_waiting_s", label: "Ambulans bekl. (s)", digits: 1 },
];

export function RunsTable({ records, controllerName }: { records: ExperimentRecord[]; controllerName: (id: string) => string }) {
  return (
    <Card title="Seed bazında başarılı koşular" subtitle={`${fmtInt(records.length)} kayıt · her deney için en son deneme`}>
      <div className="table-wrap table-wrap--tall">
        <table className="table table--compact">
          <thead>
            <tr>
              <th>Senaryo</th>
              <th>Algoritma</th>
              <th>Öncelik</th>
              <th className="num">Seed</th>
              {COLUMNS.map((c) => <th key={c.path} className="num">{c.label}</th>)}
              <th>Bitiş</th>
            </tr>
          </thead>
          <tbody>
            {records.map((r) => (
              <tr key={r.experiment_id}>
                <td>{r.scenario_id}</td>
                <td>{controllerName(r.controller_id)}</td>
                <td>{r.ambulance_priority ? "açık" : "kapalı"}</td>
                <td className="num">{r.seed}</td>
                {COLUMNS.map((c) => <td key={c.path} className="num">{fmtNumber(metricValue(r.metrics, c.path), c.digits)}</td>)}
                <td className="muted small">{fmtDateTime(r.finished_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
