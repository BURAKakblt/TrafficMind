import type { AmbulanceFrame, MetricsReport } from "../../types/api";
import { fmtInt, fmtNumber, withUnit } from "../../utils/format";
import { AMBULANCE_STAGE_LABEL, approachLabel } from "../../utils/labels";
import { Badge } from "../common/Badge";
import { Card } from "../common/Card";
import { Icon } from "../common/Icon";

interface Props {
  ambulances: AmbulanceFrame[];
  priorityVehicle: string | null;
  priorityEnabled: boolean | null;
  report: MetricsReport | null;
}

export function AmbulanceStatus({ ambulances, priorityVehicle, priorityEnabled, report }: Props) {
  const emergency = report?.emergency;
  return (
    <Card
      title={<><Icon name="ambulance" /> Ambulans</>}
      className="status-card"
      actions={
        priorityEnabled === null ? null : priorityEnabled ? <Badge tone="accent">Öncelik açık</Badge> : <Badge tone="muted">Öncelik kapalı</Badge>
      }
    >
      {ambulances.length === 0 ? (
        <p className="status-empty">Şu anda ağda ambulans yok.</p>
      ) : (
        <ul className="ambulance-list">
          {ambulances.map((a) => (
            <li key={a.id} className={`ambulance ${a.priority_active ? "is-priority" : ""}`}>
              <div className="ambulance__head">
                <strong>{a.id}</strong>
                {a.priority_active || a.id === priorityVehicle ? <Badge tone="accent">Öncelik aktif</Badge> : null}
              </div>
              <div className="ambulance__meta">
                <span>{AMBULANCE_STAGE_LABEL[a.stage] ?? a.stage}</span>
                <span>Yön: {approachLabel(a.approach)} → {approachLabel(a.exit_approach)}</span>
                <span>Durma çizgisine {withUnit(a.distance_to_stop_line_m, "m", 0)}</span>
                <span>{fmtNumber(a.speed_mps * 3.6, 0)} km/sa</span>
                <span>Anlık duruş {fmtNumber(a.waiting_time_s, 0)} s</span>
              </div>
            </li>
          ))}
        </ul>
      )}
      <div className="kv-row">
        <div><span className="kv-label">Görülen / geçen</span><strong>{fmtInt(emergency?.ambulances_seen)} / {fmtInt(emergency?.ambulances_cleared)}</strong></div>
        <div><span className="kv-label">Toplam bekleme</span><strong>{withUnit(emergency?.total_ambulance_waiting_s, "s")}</strong></div>
        <div><span className="kv-label">Ort. geçiş süresi</span><strong>{withUnit(emergency?.mean_ambulance_crossing_s, "s")}</strong></div>
        <div><span className="kv-label">Öncelik aktif süre</span><strong>{withUnit(emergency?.total_priority_active_s, "s", 0)}</strong></div>
      </div>
    </Card>
  );
}
