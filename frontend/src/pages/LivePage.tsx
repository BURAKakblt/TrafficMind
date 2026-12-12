import type { Catalog } from "../hooks/useCatalog";
import type { LiveSimulation } from "../hooks/useLiveSimulation";
import { AmbulanceStatus } from "../components/live/AmbulanceStatus";
import { DecisionMonitor } from "../components/live/DecisionMonitor";
import { ControlPanel } from "../components/live/controls/ControlPanel";
import { IntersectionView } from "../components/live/intersection/IntersectionView";
import { KpiStrip } from "../components/live/KpiStrip";
import { LiveCharts } from "../components/live/LiveCharts";
import { LiveMetrics } from "../components/live/LiveMetrics";
import { SignalStatus } from "../components/live/SignalStatus";
import { Card } from "../components/common/Card";
import { ErrorMessage, Loading } from "../components/common/States";
import { controllerName } from "../utils/controllers";
import { fmtClock } from "../utils/format";

interface Props {
  catalog: Catalog;
  live: LiveSimulation;
  connected: boolean;
}

export function LivePage({ catalog, live, connected }: Props) {
  const frame = live.current?.frame ?? null;
  const config = live.status?.state !== "idle" ? live.status?.config ?? null : null;
  const running = live.status?.state === "running";
  const scenarioTitle = catalog.scenarios.data?.find((s) => s.scenario_id === config?.scenario_id)?.title;
  const controller = catalog.controllers.data?.find((c) => c.controller_id === config?.controller_id);

  return (
    <div className="page page--live">
      <KpiStrip frame={frame} report={live.report} />

      <div className="live-layout">
        <div className="live-layout__main">
          <Card
            title="Canlı kavşak"
            subtitle={
              config
                ? `${scenarioTitle ?? config.scenario_id} · ${controllerName(catalog.controllers.data ?? undefined, config.controller_id)} · seed ${config.seed}${frame ? ` · t = ${fmtClock(frame.time_s)}` : ""}`
                : "SUMO ağının gerçek geometrisi"
            }
            className="intersection-card"
          >
            {catalog.network.error ? (
              <ErrorMessage error={catalog.network.error} onRetry={catalog.network.reload} />
            ) : catalog.network.data ? (
              <IntersectionView network={catalog.network.data} current={live.current} previous={live.previous}
                running={running && live.socket.state === "open"} />
            ) : (
              <Loading label="Kavşak geometrisi yükleniyor…" />
            )}
          </Card>
          <div className="live-status-row">
            <SignalStatus signal={frame?.signal ?? null} network={catalog.network.data} />
            <AmbulanceStatus
              ambulances={frame?.ambulances ?? []}
              priorityVehicle={frame?.priority_vehicle ?? null}
              priorityEnabled={config?.ambulance_priority ?? null}
              report={live.report}
            />
          </div>
        </div>
        <aside className="live-layout__side">
          {Boolean(catalog.scenarios.error || catalog.controllers.error) && (
            <ErrorMessage error={catalog.scenarios.error || catalog.controllers.error}
              onRetry={() => { catalog.scenarios.reload(); catalog.controllers.reload(); }} />
          )}
          <ControlPanel
            scenarios={catalog.scenarios.data}
            controllers={catalog.controllers.data}
            status={live.status}
            connected={connected}
            onStatus={live.applyStatus}
          />
          <Card title="Kontrol algoritmaları">
            <details className="scientific-details"><summary>Fixed-Time</summary>
              <p>Önceden belirlenmiş yeşil sürelerini döngüyle uygular. Öğrenme yapmaz.</p></details>
            <details className="scientific-details"><summary>Density-Based</summary>
              <p>Araç yoğunluğu ve kuyruğu kurallarla değerlendirir. Yolcu sayısını optimizasyon hedefinde kullanmaz.</p></details>
            <details className="scientific-details"><summary>Standard DQN</summary>
              <p>36 giriş özelliğiyle araç beklemesini azaltmaya odaklanan pekiştirmeli öğrenme modeli.</p></details>
            <details className="scientific-details"><summary>Human-Centric DQN</summary>
              <p>44 giriş özelliği ve yolcu ağırlıklı maliyet kullanır. Yumuşak adalet cezası eğitimde, deterministik adalet müdahalesi çalıştırmada uygulanır.</p></details>
            <p className="muted small">Ambulans önceliği dört algoritmada kullanılabilen ortak bir mekanizmadır.</p>
          </Card>
          {config && <DecisionMonitor controller={controller} frame={frame} />}
        </aside>
      </div>

      <LiveCharts series={live.series} means={live.means} frame={frame} />
      <LiveMetrics frame={frame} report={live.report} reportFinal={live.reportFinal} />
    </div>
  );
}
