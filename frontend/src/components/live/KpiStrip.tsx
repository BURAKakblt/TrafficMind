import type { MetricsReport, SimulationFrame } from "../../types/api";
import { fmtInt, fmtNumber } from "../../utils/format";
import { Kpi } from "../common/Kpi";

interface Props {
  frame: SimulationFrame | null;
  report: MetricsReport | null;
}

/**
 * Six headline metrics.  Instant values come from the latest frame,
 * run-so-far values from the frame's cumulative block or the periodic report.
 */
export function KpiStrip({ frame, report }: Props) {
  return (
    <section className="kpi-strip" aria-label="Temel metrikler">
      <Kpi icon="car" label="Aktif araç" value={fmtInt(frame?.instant.active_vehicles)} scope="Anlık · ağdaki araçlar" />
      <Kpi icon="users" label="Aktif yolcu" value={fmtInt(frame?.instant.active_passengers)} unit="kişi" scope="Anlık · araçlardaki kişiler" human />
      <Kpi icon="crossing" label="Kavşaktan geçen yolcu" value={fmtInt(frame?.throughput.crossed_passengers)} unit="kişi"
        scope="Birikimli · koşu başından beri" human />
      <Kpi icon="clock" label="Ort. araç beklemesi" value={fmtNumber(report?.waiting.mean_vehicle_waiting_s, 1)} unit="s/araç"
        scope="Birikimli · ağa giren araçlar" hint="Ağa giren araç başına birikimli bekleme; 2 sn'de bir güncellenir" />
      <Kpi icon="person" label="Ort. insan beklemesi" value={fmtNumber(report?.waiting.mean_person_waiting_s, 1)} unit="s/kişi"
        scope="Birikimli · yolcu ağırlıklı" human hint="Kişi başına birikimli bekleme (yolcu sayısıyla ağırlıklı); 2 sn'de bir güncellenir" />
      <Kpi icon="hourglass" label="Maks. araç beklemesi" value={fmtNumber(frame?.cumulative.max_vehicle_waiting_s, 0)} unit="s"
        scope="Birikimli · tek araçta en yüksek" />
    </section>
  );
}
