import type { ReactNode } from "react";
import type { MetricsReport, SimulationFrame } from "../../types/api";
import { fmtInt, fmtMass, fmtNumber } from "../../utils/format";
import { Collapsible } from "../common/Collapsible";
import { Stat } from "../common/Stat";

interface Props {
  frame: SimulationFrame | null;
  report: MetricsReport | null;
  reportFinal: boolean;
}

function Group({ title, scope, children }: { title: string; scope: string; children: ReactNode }) {
  return (
    <div className="metric-group">
      <div className="metric-group__title">{title} <span className="metric-group__scope">{scope}</span></div>
      <div className="stat-grid">{children}</div>
    </div>
  );
}

/**
 * All detailed metrics, grouped.  Frame values are instant (current second)
 * or cumulative (run so far); averages, P95, ambulance totals and CO₂ come
 * from the run report refreshed every 2 s.  "—" = not measurable.
 */
export function LiveMetrics({ frame, report, reportFinal }: Props) {
  const instant = frame?.instant;
  const cumulative = frame?.cumulative;
  const throughput = frame?.throughput;
  const reportScope = report
    ? reportFinal
      ? "koşu sonu raporu"
      : `rapor t = ${fmtInt(report.run.simulated_s)} s · 2 sn'de bir`
    : "rapor bekleniyor";

  return (
    <section className="card metrics-card">
      <Collapsible
        title="Ayrıntılı metrikler"
        summary="Anlık durum · birikimli performans · bekleme ve adalet · ambulans · çevre"
      >
        <p className="muted small metrics-note">Tüm değerler SUMO simülasyonundan gelir; “—” ölçülemeyen değeri gösterir.</p>
        <div className="metric-groups">
          <Group title="Anlık trafik durumu" scope="şu anki simülasyon saniyesi">
            <Stat label="Aktif araç" value={fmtInt(instant?.active_vehicles)} />
            <Stat label="Aktif yolcu" value={fmtInt(instant?.active_passengers)} unit="kişi" tone="accent" />
            <Stat label="Duran araç" value={fmtInt(instant?.halted_vehicles)} hint="Hızı 0,1 m/s altında" />
            <Stat label="Bekleyen insan" value={fmtInt(instant?.halted_passengers)} unit="kişi" tone="accent" />
            <Stat label="Kuyruktaki araç" value={fmtInt(instant?.queue_vehicles)} hint="Giriş yollarında bekleyen araçlar" />
            <Stat label="Giriş bekleyen araç" value={fmtInt(instant?.blocked_vehicles)}
              tone={instant && instant.blocked_vehicles > 0 ? "warn" : "default"}
              hint="Kalkış zamanı gelmiş ama giriş yolu dolu olduğu için ağa giremeyen araçlar" />
          </Group>

          <Group title="Birikimli performans" scope="koşunun başından beri">
            <Stat label="Ağa giren araç" value={fmtInt(cumulative?.departed_vehicles)} />
            <Stat label="Tamamlanan araç" value={fmtInt(cumulative?.completed_vehicles)} hint="Rotasını tamamlayıp ağdan ayrılan araçlar" />
            <Stat label="Kavşaktan geçen araç" value={fmtInt(throughput?.crossed_vehicles)} />
            <Stat label="Kavşaktan geçen yolcu" value={fmtInt(throughput?.crossed_passengers)} unit="kişi" tone="accent" />
            <Stat label="Yeşil faz değişimi" value={fmtInt(cumulative?.green_switches)} />
          </Group>

          <Group title="Bekleme ve adalet" scope={`birikimli · ortalamalar ${reportScope}`}>
            <Stat label="Toplam insan beklemesi" value={fmtNumber(cumulative?.person_waiting_s, 0)} unit="kişi·s" tone="accent" />
            <Stat label="Toplam araç beklemesi" value={fmtNumber(cumulative?.vehicle_waiting_s, 0)} unit="araç·s" />
            <Stat label="Ortalama insan beklemesi" value={fmtNumber(report?.waiting.mean_person_waiting_s, 1)} unit="s/kişi" tone="accent"
              hint="Yolcu sayısıyla ağırlıklı ortalama" />
            <Stat label="Ortalama araç beklemesi" value={fmtNumber(report?.waiting.mean_vehicle_waiting_s, 1)} unit="s/araç" />
            <Stat label="Giriş dahil kişi gecikmesi" value={fmtNumber(report?.demand.mean_demand_delay_person_s, 1)} unit="s/kişi" />
            <Stat label="Adalet müdahalesi" value={fmtInt(frame?.fairness_interventions)} />
            <Stat label="Maksimum bekleme" value={fmtNumber(cumulative?.max_vehicle_waiting_s, 0)} unit="s"
              hint="Bir aracın birikimli beklemesinin en büyük değeri" />
            <Stat label="P95 araç beklemesi" value={fmtNumber(report?.fairness.p95_vehicle_waiting_s, 1)} unit="s"
              hint="Araçların %95'i bu süreden az bekledi" />
            <Stat label="Ortalama kuyruk" value={fmtNumber(report?.queue.mean_queue_vehicles, 2)} unit="araç"
              hint="Giriş yollarında bekleyen araç toplamının zaman ortalaması" />
          </Group>

          <Group title="Ambulans" scope={reportScope}>
            <Stat label="Ambulans beklemesi" value={fmtNumber(report?.emergency.total_ambulance_waiting_s, 1)} unit="s"
              hint={report && report.emergency.ambulances_seen === 0 ? "Bu koşuda henüz ambulans görülmedi" : "Ambulansların toplam birikimli beklemesi"} />
            <Stat label="Ort. ambulans geçiş süresi" value={fmtNumber(report?.emergency.mean_ambulance_crossing_s, 1)} unit="s" />
            <Stat label="Görülen ambulans" value={fmtInt(report?.emergency.ambulances_seen)} />
          </Group>

          <Group title="Çevresel" scope={reportScope}>
            <Stat label="Tahmini CO₂" value={fmtMass(report?.emissions.co2_g)}
              hint="SUMO varsayılan emisyon sınıflarıyla yapılan tahmin; otobüs ve ambulans için kalibre edilmemiştir" />
          </Group>
        </div>
      </Collapsible>
    </section>
  );
}
