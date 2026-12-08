import type { AmbulanceFrame, MetricsReport } from "../../types/api";
import { fmtInt, fmtNumber, withUnit } from "../../utils/format";
import { AMBULANCE_STAGE_LABEL, approachLabel } from "../../utils/labels";
import { Badge } from "../common/Badge";
import { Card } from "../common/Card";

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
      title="Ambulans durumu"
      actions={
        priorityEnabled === null ? null : priorityEnabled ? <Badge tone="accent">Öncelik açık</Badge> : <Badge tone="muted">Öncelik kapalı</Badge>
      }
    >
      {priorityVehicle && (
        <div className="alert alert--accent">Öncelik aktif: <strong>{priorityVehicle}</strong> için güvenlik katmanı üzerinden yeşil talep ediliyor.</div>
      )}
      {ambulances.length === 0 ? (
        <p className="muted small">Şu anda ağda ambulans yok.</p>
      ) : (
        <ul className="ambulance-list">
          {ambulances.map((a) => (
            <li key={a.id} className={`ambulance ${a.priority_active ? "is-priority" : ""}`}>
              <div className="ambulance__head">
                <strong>{a.id}</strong>
                {a.priority_active && <Badge tone="accent">Öncelikli</Badge>}
              </div>
              <div className="ambulance__meta">
                <span>{AMBULANCE_STAGE_LABEL[a.stage] ?? a.stage}</span>
                <span>{approachLabel(a.approach)} → {approachLabel(a.exit_approach)}</span>
                <span>Durma çizgisine {withUnit(a.distance_to_stop_line_m, "m", 0)}</span>
                <span>{fmtNumber(a.speed_mps * 3.6, 0)} km/sa</span>
                <span>Anlık duruş {fmtNumber(a.waiting_time_s, 0)} s</span>
              </div>
            </li>
          ))}
        </ul>
      )}
      <div className="kv-grid">
        <span>Görülen / geçen</span><strong>{fmtInt(emergency?.ambulances_seen)} / {fmtInt(emergency?.ambulances_cleared)}</strong>
        <span>Toplam bekleme</span><strong>{withUnit(emergency?.total_ambulance_waiting_s, "s")}</strong>
        <span>Ortalama geçiş süresi</span><strong>{withUnit(emergency?.mean_ambulance_crossing_s, "s")}</strong>
        <span>Öncelik aktif süre</span><strong>{withUnit(emergency?.total_priority_active_s, "s", 0)}</strong>
      </div>
    </Card>
  );
}
