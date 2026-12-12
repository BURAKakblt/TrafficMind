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
      <Kpi icon="person" label="Ort. kişi beklemesi" value={fmtNumber(report?.waiting.mean_person_waiting_s, 1)}
        unit="s/kişi" scope="Koşu boyunca · yolcu ağırlıklı" human />
      <Kpi icon="clock" label="Giriş dahil kişi gecikmesi" value={fmtNumber(report?.demand.mean_demand_delay_person_s, 1)}
        unit="s/kişi" scope="Koşu boyunca · talep bazlı" />
      <Kpi icon="hourglass" label="P95 araç beklemesi" value={fmtNumber(report?.fairness.p95_vehicle_waiting_s, 1)}
        unit="s" scope="Koşu boyunca · 95. yüzdelik" />
      <Kpi icon="clock" label="Ort. araç beklemesi" value={fmtNumber(report?.waiting.mean_vehicle_waiting_s, 1)}
        unit="s/araç" scope="Koşu boyunca" />
      <Kpi icon="car" label="Aktif araç" value={fmtInt(frame?.instant.active_vehicles)} scope="Anlık · ağdaki araçlar" />
      <Kpi icon="crossing" label="Kavşaktan geçen yolcu" value={fmtInt(frame?.throughput.crossed_passengers)} unit="kişi"
        scope="Birikimli · koşu başından beri" human />
    </section>
  );
}
