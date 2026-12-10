import { useEffect, useMemo, useState } from "react";
import { AlgorithmComparison } from "../components/experiments/AlgorithmComparison";
import { ComparisonCharts } from "../components/experiments/ComparisonCharts";
import { ExperimentFilters, type FilterValues } from "../components/experiments/ExperimentFilters";
import { FailedRuns } from "../components/experiments/FailedRuns";
import { GroupOverview } from "../components/experiments/GroupOverview";
import { PairedComparison } from "../components/experiments/PairedComparison";
import { PriorityComparison } from "../components/experiments/PriorityComparison";
import { RunsTable } from "../components/experiments/RunsTable";
import { Card } from "../components/common/Card";
import { CopyButton } from "../components/common/CopyButton";
import { Icon } from "../components/common/Icon";
import { EmptyState, ErrorMessage, Loading } from "../components/common/States";
import { useApiResource } from "../hooks/useApiResource";
import type { Catalog } from "../hooks/useCatalog";
import { api } from "../services/api";
import type { ExperimentFilters as ApiFilters } from "../types/api";
import { controllerName as nameOf } from "../utils/controllers";
import { matchedComparisonGroups, RUN_COMMAND, RUN_COMMAND_ONE_LINE } from "../utils/experiments";

const DEFAULT_REFERENCE = "fixed_time";

export function ExperimentsPage({ catalog }: { catalog: Catalog }) {
  const groups = useApiResource((s) => api.experiments.groups(s).then((r) => r.groups), []);
  const [filters, setFilters] = useState<FilterValues>({
    groupId: "",
    scenarioId: "",
    controllerId: "",
    seed: "",
    priority: "all",
    reference: DEFAULT_REFERENCE,
  });

  // Newest group by default (ids are timestamps unless named explicitly).
  useEffect(() => {
    const list = groups.data;
    if (!list?.length || list.some((g) => g.group_id === filters.groupId)) return;
    const newest = [...list].sort((a, b) => (b.created_at ?? b.group_id).localeCompare(a.created_at ?? a.group_id))[0];
    setFilters((f) => ({ ...f, groupId: newest.group_id, scenarioId: newest.scenarios[0] ?? "" }));
  }, [groups.data, filters.groupId]);

  const group = groups.data?.find((g) => g.group_id === filters.groupId);
  const apiFilters: ApiFilters = useMemo(
    () => ({
      scenario_id: filters.scenarioId || null,
      controller_id: filters.controllerId || null,
      seed: filters.seed === "" ? null : Number(filters.seed),
      ambulance_priority: filters.priority === "all" ? null : filters.priority === "on",
    }),
    [filters.scenarioId, filters.controllerId, filters.priority, filters.seed],
  );
  const filterKey = JSON.stringify(apiFilters);

  const detail = useApiResource(
    group ? (s) => api.experiments.group(group.group_id, apiFilters, s) : null,
    [group?.group_id, filterKey],
  );
  const summary = useApiResource(
    group ? (s) => api.experiments.summary(group.group_id, apiFilters, filters.reference, s) : null,
    [group?.group_id, filterKey, filters.reference],
  );

  const controllerName = (id: string) => nameOf(catalog.controllers.data ?? undefined, id);
  const scenarioTitle = (id: string) => catalog.scenarios.data?.find((s) => s.scenario_id === id)?.title ?? id;

  if (groups.loading && !groups.data) return <div className="page"><Loading label="Deney grupları yükleniyor…" /></div>;
  if (groups.error) return <div className="page"><ErrorMessage error={groups.error} onRetry={groups.reload} /></div>;

  if (groups.data && groups.data.length === 0) {
    return (
      <div className="page">
        <Card title="Deney sonuçları">
          <EmptyState title="Henüz kayıtlı deney yok">
            <p>
              Sonuç klasöründe (<code>experiments/results/</code>) deney grubu bulunamadı. Bu ekran yalnızca deney sisteminin
              kaydettiği gerçek sonuçları gösterir; örnek veya tahmini sonuç üretmez.
            </p>
            <p>Deneyleri proje kök dizininde çalıştırın, ardından listeyi yenileyin:</p>
            <div className="code-block">
              <pre className="code">{RUN_COMMAND}</pre>
              <CopyButton text={RUN_COMMAND_ONE_LINE} label="Komutu kopyala" />
            </div>
            <p className="muted small">
              Ambulans önceliği karşılaştırması için <code>--scenarios ambulance_emergency --ambulance-priority both</code> ekleyin.
              Farklı bir sonuç klasörü için backend'i <code>TRAFFICMIND_RESULTS_ROOT</code> ortam değişkeniyle başlatın.
            </p>
            <button type="button" className="btn" onClick={groups.reload}><Icon name="refresh" /> Yenile</button>
          </EmptyState>
        </Card>
      </div>
    );
  }

  const summaryBody = summary.data?.summary ?? null;
  const scenarioIds = [...new Set((summaryBody?.groups ?? []).map((g) => g.scenario_id))];

  return (
    <div className="page">
      <Card title="Deney sonuçları" subtitle="Kayıtlı deney gruplarının çoklu seed karşılaştırması (salt okunur)" className="filters-card"
        actions={<button type="button" className="btn btn--ghost btn--sm" onClick={() => { groups.reload(); detail.reload(); summary.reload(); }}><Icon name="refresh" /> Yenile</button>}>
        {groups.data && (
          <ExperimentFilters groups={groups.data} group={group} values={filters} onChange={setFilters}
            scenarioTitle={scenarioTitle} controllerName={controllerName} />
        )}
      </Card>

      {group && <GroupOverview group={group} summary={summaryBody} controllerName={controllerName} />}
      <ErrorMessage error={detail.error || summary.error} onRetry={() => { detail.reload(); summary.reload(); }} />
      {(detail.loading || summary.loading) && <Loading label="Sonuçlar yükleniyor…" />}

      {summaryBody && summaryBody.groups.length === 0 && !summary.loading && (
        <Card><EmptyState title="Bu filtrelerle kayıt yok">Filtreleri genişletin.</EmptyState></Card>
      )}

      {summaryBody &&
        scenarioIds.map((scenarioId) => {
          const records = detail.data?.successful.filter((r) => r.scenario_id === scenarioId) ?? [];
          const matched = matchedComparisonGroups(summaryBody.groups.filter((g) => g.scenario_id === scenarioId), records);
          return (
          <section key={scenarioId} className="scenario-section">
            <h2 className="section-title">
              {scenarioTitle(scenarioId)} <span className="muted">· {scenarioId}</span>
            </h2>
            {matched.length > 0 ? matched.map((cohort) => <div className="scenario-section"
              key={cohort.map((r) => `${r.controller_id}-${r.duration_s}-${r.ambulance_priority}`).join("|")}>
              <p className="muted small">{cohort[0].duration_s} s · seed {cohort[0].seeds.join(", ")} · ambulans önceliği {cohort[0].ambulance_priority ? "açık" : "kapalı"}</p>
              <ComparisonCharts rows={cohort} controllerName={controllerName} />
              <AlgorithmComparison rows={cohort} controllerName={controllerName} />
            </div>) : !detail.loading && <Card><EmptyState title="Ortak talep kümesi yok">
              En az iki algoritmanın aynı seed, süre, ambulans ayarı ve doğrulanmış taleple tamamlandığı kayıtlar gerekir.
            </EmptyState></Card>}
            <PairedComparison rows={summaryBody.paired.filter((p) => p.scenario_id === scenarioId)} reference={summaryBody.reference_controller} controllerName={controllerName} />
            {detail.data && (
              <PriorityComparison records={detail.data.successful.filter((r) => r.scenario_id === scenarioId)} controllerName={controllerName} />
            )}
          </section>
          );
        })}

      {detail.data && detail.data.successful.length > 0 && <RunsTable records={detail.data.successful} controllerName={controllerName} />}
      {detail.data && <FailedRuns records={detail.data.failed} controllerName={controllerName} />}
    </div>
  );
}
