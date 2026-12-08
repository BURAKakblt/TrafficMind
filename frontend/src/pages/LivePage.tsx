import type { Catalog } from "../hooks/useCatalog";
import type { LiveSimulation } from "../hooks/useLiveSimulation";
import { AmbulanceStatus } from "../components/live/AmbulanceStatus";
import { ControlPanel } from "../components/live/controls/ControlPanel";
import { IntersectionView } from "../components/live/intersection/IntersectionView";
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
  const config = live.status?.config ?? null;
  const running = live.status?.state === "running";
  const scenarioTitle = catalog.scenarios.data?.find((s) => s.scenario_id === config?.scenario_id)?.title;

  return (
    <div className="page page--live">
      <div className="live-layout">
        <div className="live-layout__main">
          <Card
            title="Canlı kavşak"
            subtitle={
              config
                ? `${scenarioTitle ?? config.scenario_id} · ${controllerName(catalog.controllers.data ?? undefined, config.controller_id)} · seed ${config.seed}${frame ? ` · t = ${fmtClock(frame.time_s)}` : ""}`
                : "Gerçek SUMO ağ geometrisi (GET /api/network)"
            }
            className="intersection-card"
          >
            {catalog.network.error ? (
              <ErrorMessage error={catalog.network.error} onRetry={catalog.network.reload} />
            ) : catalog.network.data ? (
              <IntersectionView network={catalog.network.data} current={live.current} previous={live.previous} running={running} />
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
        </aside>
      </div>
      <LiveMetrics frame={frame} report={live.report} reportFinal={live.reportFinal} />
      <LiveCharts series={live.series} means={live.means} frame={frame} />
    </div>
  );
}
