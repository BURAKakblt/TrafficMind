import { useState } from "react";
import { useApiResource } from "../../hooks/useApiResource";
import { api } from "../../services/api";
import { Card } from "../common/Card";
import { EmptyState, ErrorMessage, Loading } from "../common/States";
import { Field } from "../live/controls/Field";
import type { FilterValues } from "./ExperimentFilters";

const PERSON = "waiting.mean_person_waiting_s";
const format = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 });
const fmt = (n: number | null) => n === null ? "—" : format.format(n);

export function V2Results({ filters, controllerName }: {
  filters: FilterValues;
  controllerName: (id: string) => string;
}) {
  const { scenarioId, controllerId, seed, priority, reference } = filters;
  const [metric, setMetric] = useState(PERSON);
  const [version, setVersion] = useState("all");
  const state = useApiResource((signal) => api.experiments.researchV2({
    scenario_id: scenarioId, seed, priority, reference, metric,
  }, signal), [scenarioId, seed, priority, reference, metric]);
  const data = state.data;
  const visible = Object.entries(data?.rows ?? {}).filter(([id]) =>
    (!controllerId || id === controllerId || id === reference) &&
    (version === "all" || id === reference || id.startsWith("v2_") === (version === "v2")));
  const maximum = Math.max(1, ...visible.map(([, row]) => row.mean ?? 0));
  const higherIsBetter = data?.metrics[metric]?.[2];
  const ranked = visible.filter(([, row]) => row.mean !== null);
  const best = higherIsBetter == null ? [] : ranked.filter(([, row]) => (
    ranked.every(([, other]) => higherIsBetter ? row.mean! >= other.mean! : row.mean! <= other.mean!)
  )).map(([id]) => id);
  const name = (id: string) => {
    if (id === data?.candidate) return data.candidate_qualified ? "TrafficMind V2" : "V2 araştırma adayı";
    if (id.startsWith("v2_pressure")) return "Yaklaşım baskısı";
    return controllerName(id);
  };

  return <Card title="V1 ve V2 · Bağımsız karşılaştırma"
    subtitle="Trafik seed’leri 6000–6019 · ortak rotalar · 300 s">
    <div className="scientific-toolbar">
      <Field label="Performans metriği" htmlFor="v2-metric">
        <select className="input" id="v2-metric" value={metric} onChange={(e) => setMetric(e.target.value)}>
          {Object.entries(data?.metrics ?? { [PERSON]: ["İnsan beklemesi"] }).map(([id, [label]]) =>
            <option key={id} value={id}>{label}</option>)}
        </select>
      </Field>
      <Field label="Model sürümü" htmlFor="v2-version">
        <select className="input" id="v2-version" value={version} onChange={(e) => setVersion(e.target.value)}>
          <option value="all">Tümü</option>
          <option value="v1">V1 ve klasik referanslar</option>
          <option value="v2">V2 araştırma kolları</option>
        </select>
      </Field>
      <div className="scientific-downloads">
        <a className="btn btn--ghost" href={api.experiments.download("v2-final-v1", "results.csv")}>CSV indir</a>
        <a className="btn btn--ghost" href={api.experiments.download("v2-final-v1", "runs.jsonl")}>JSONL indir</a>
      </div>
    </div>
    {state.loading && <Loading label="Eşleşen koşular hesaplanıyor…" />}
    <ErrorMessage error={state.error} onRetry={state.reload} />
    {data && !state.loading && !state.error && <>
      <div className="scientific-grid">
        <div className="scientific-tile"><small>Önerilen kontrolcü</small><strong>{name(data.recommendation)}</strong></div>
        <div className="scientific-tile"><small>Başarılı koşu · seçili filtre</small><strong>{data.successful}/{data.attempted}</strong></div>
        <div className="scientific-tile"><small>Eşleşen trafik grubu</small><strong>{data.measured_cohorts}</strong></div>
        {best.length > 0 && <div className="scientific-tile">
          <small>Seçili metrikte en iyi</small><strong>{best.map(name).join(", ")}</strong>
        </div>}
      </div>
      {!data.candidate_qualified && <p className="muted small">V2 adayı yayınlama eşiklerinin tamamını karşılamadı. Araştırma sonuçları aşağıda yer alıyor.</p>}
      {data.measured_cohorts === 0 ? <EmptyState title="Eşleşen ölçüm bulunamadı" /> : <>
        <h3>{data.metrics[metric][0]} · {data.metrics[metric][1]}</h3>
        <div className="scientific-bars" aria-label="V1 ve V2 metrik ortalamaları">
          {visible.map(([id, row]) => <div key={id} className="scientific-bar">
            <strong>{name(id)}</strong>
            <div className="scientific-track" aria-hidden="true"><i className={id === data.candidate ? "is-human" : undefined}
              style={{ width: `${100 * (row.mean ?? 0) / maximum}%` }} /></div>
            <span>{fmt(row.mean)} · {id === reference ? "referans" :
              row.improvement_pct === null ? `Δ ${fmt(row.difference.mean)}` :
              <span className={row.improvement_pct > 0 ? "scientific-positive" : row.improvement_pct < 0 ? "scientific-negative" : "muted"}>
                {row.improvement_pct > 0 ? "+" : ""}{fmt(row.improvement_pct)}%
              </span>}</span>
            <small className="muted">{row.n} seed{row.ci95 ? ` · %95 GA [${row.ci95.map(fmt).join(" · ")}]` : ""}</small>
          </div>)}
        </div>
      </>}
      {data.ambulance && <details className="scientific-details">
        <summary>Ambulans beklemesi · öncelik kapalı → açık</summary>
        <dl className="tech-list">{Object.entries(data.ambulance).map(([id, row]) =>
          <div key={id}><dt>{name(id)}</dt><dd>{fmt(row.off.mean)} → {fmt(row.on.mean)} s</dd></div>)}</dl>
      </details>}
      <p className="muted small">Referans, sürüm ve algoritma filtrelerinden bağımsız olarak tabloda görünür. S10 sonuçlarına deney grubu seçicisinden ulaşılabilir.</p>
    </>}
  </Card>;
}
