import type { MetricsReport, SimulationFrame } from "../../types/api";
import { fmtInt, fmtMass, fmtNumber } from "../../utils/format";
import { Card } from "../common/Card";
import { Stat } from "../common/Stat";

interface Props {
  frame: SimulationFrame | null;
  report: MetricsReport | null;
  reportFinal: boolean;
}

/**
 * Instant values describe the current simulation second; cumulative values
 * cover the run so far.  Averages, CO₂ and ambulance totals exist only in the
 * B07 report (GET /api/simulation/metrics), refreshed every 2 s.
 */
export function LiveMetrics({ frame, report, reportFinal }: Props) {
  const instant = frame?.instant;
  const cumulative = frame?.cumulative;
  const throughput = frame?.throughput;
  return (
    <Card title="Metrikler" subtitle="Tüm değerler SUMO simülasyonundan gelir; “—” ölçülemeyen değeri gösterir.">
      <div className="metric-group">
        <div className="metric-group__title">Anlık <span className="muted">· şu anki simülasyon saniyesi</span></div>
        <div className="stat-grid">
          <Stat label="Aktif araç" value={fmtInt(instant?.active_vehicles)} />
          <Stat label="Aktif yolcu" value={fmtInt(instant?.active_passengers)} unit="kişi" />
          <Stat label="Duran araç" value={fmtInt(instant?.halted_vehicles)} hint="Hızı 0,1 m/s altında" />
          <Stat label="Bekleyen insan" value={fmtInt(instant?.halted_passengers)} unit="kişi" />
          <Stat label="Kuyruktaki araç" value={fmtInt(instant?.queue_vehicles)} hint="Giriş yollarında bekleyen araçlar" />
          <Stat label="Giriş bekleyen araç" value={fmtInt(instant?.blocked_vehicles)} tone={instant && instant.blocked_vehicles > 0 ? "warn" : "default"}
            hint="Kalkış zamanı gelmiş ama giriş yolu dolu olduğu için ağa giremeyen araçlar" />
        </div>
      </div>

      <div className="metric-group">
        <div className="metric-group__title">Birikimli <span className="muted">· koşunun başından beri</span></div>
        <div className="stat-grid">
          <Stat label="Toplam insan beklemesi" value={fmtNumber(cumulative?.person_waiting_s, 0)} unit="kişi·s" tone="accent" />
          <Stat label="Toplam araç beklemesi" value={fmtNumber(cumulative?.vehicle_waiting_s, 0)} unit="araç·s" />
          <Stat label="Maksimum bekleme" value={fmtNumber(cumulative?.max_vehicle_waiting_s, 0)} unit="s"
            hint="Bir aracın birikimli beklemesinin en büyük değeri" />
          <Stat label="Kavşaktan geçen araç" value={fmtInt(throughput?.crossed_vehicles)} />
          <Stat label="Kavşaktan geçen yolcu" value={fmtInt(throughput?.crossed_passengers)} unit="kişi" />
          <Stat label="Tamamlanan araç" value={fmtInt(cumulative?.completed_vehicles)} hint="Rotasını tamamlayıp ağdan ayrılan araçlar" />
          <Stat label="Ağa giren araç" value={fmtInt(cumulative?.departed_vehicles)} />
          <Stat label="Yeşil faz değişimi" value={fmtInt(cumulative?.green_switches)} />
        </div>
      </div>

      <div className="metric-group">
        <div className="metric-group__title">
          B07 raporu <span className="muted">· {report ? (reportFinal ? "son rapor" : `t = ${fmtInt(report.run.simulated_s)} s itibarıyla, 2 sn'de bir güncellenir`) : "henüz rapor yok"}</span>
        </div>
        <div className="stat-grid">
          <Stat label="Ortalama araç beklemesi" value={fmtNumber(report?.waiting.mean_vehicle_waiting_s, 1)} unit="s/araç" />
          <Stat label="Ortalama insan beklemesi" value={fmtNumber(report?.waiting.mean_person_waiting_s, 1)} unit="s/kişi" tone="accent"
            hint="Yolcu sayısıyla ağırlıklı ortalama" />
          <Stat label="Ortalama kuyruk" value={fmtNumber(report?.queue.mean_queue_vehicles, 2)} unit="araç"
            hint="Giriş yollarında bekleyen araç toplamının zaman ortalaması" />
          <Stat label="P95 araç beklemesi" value={fmtNumber(report?.fairness.p95_vehicle_waiting_s, 1)} unit="s" />
          <Stat label="Ambulans beklemesi" value={fmtNumber(report?.emergency.total_ambulance_waiting_s, 1)} unit="s"
            hint={report && report.emergency.ambulances_seen === 0 ? "Bu koşuda henüz ambulans görülmedi" : "Ambulansların toplam birikimli beklemesi"} />
          <Stat label="Tahmini CO₂" value={fmtMass(report?.emissions.co2_g)}
            hint="SUMO varsayılan emisyon sınıflarıyla tahmin; otobüs ve ambulans için kalibre edilmemiştir" />
        </div>
      </div>
    </Card>
  );
}
