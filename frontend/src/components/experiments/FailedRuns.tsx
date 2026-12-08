import type { ExperimentRecord } from "../../types/api";
import { Badge } from "../common/Badge";
import { Card } from "../common/Card";

/** Failed runs are listed separately and never enter the statistics. */
export function FailedRuns({ records, controllerName }: { records: ExperimentRecord[]; controllerName: (id: string) => string }) {
  if (records.length === 0) return null;
  return (
    <Card title="Başarısız koşular" subtitle="İstatistiklere dahil edilmez" actions={<Badge tone="danger">{records.length}</Badge>} className="card--danger">
      <div className="table-wrap">
        <table className="table table--compact">
          <thead>
            <tr>
              <th>Deney</th>
              <th>Algoritma</th>
              <th>Öncelik</th>
              <th className="num">Seed</th>
              <th>Hata</th>
            </tr>
          </thead>
          <tbody>
            {records.map((r) => (
              <tr key={r.experiment_id}>
                <td className="mono small">{r.experiment_id}</td>
                <td>{controllerName(r.controller_id)}</td>
                <td>{r.ambulance_priority ? "açık" : "kapalı"}</td>
                <td className="num">{r.seed}</td>
                <td>
                  <div className="cell-strong">{String(r.error?.type ?? r.status)}</div>
                  <div className="muted small">{String(r.error?.message ?? "")}</div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
