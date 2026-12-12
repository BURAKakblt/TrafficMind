import { useState } from "react";
import { Card } from "../common/Card";
import { EmptyState, ErrorMessage, Loading } from "../common/States";
import { Field } from "../live/controls/Field";
import { useApiResource } from "../../hooks/useApiResource";
import { api } from "../../services/api";
import type { ScientificDelta } from "../../types/scientific";
import type { FilterValues } from "./ExperimentFilters";

const PERSON = "waiting.mean_person_waiting_s";
const number = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 });
const fmt = (value: number | null) => value === null ? "—" : number.format(value);
const signed = (value: number) => value > 0 ? `+${fmt(value)}` : fmt(value);

function Change({ delta }: { delta: ScientificDelta }) {
  const p = delta.improvement_pct;
  const absolute = delta.candidate_minus_reference.mean;
  if (absolute === null) return <span className="muted">Ölçüm yok</span>;
  if (p === null) return <span className="muted">Δ {signed(absolute)} (yüzde tanımsız)</span>;
  return <span className={p > 0 ? "scientific-positive" : p < 0 ? "scientific-negative" : "muted"}>
    {signed(p)}%
  </span>;
}

export function ScientificResults({ filters, controllerName }: {
  filters: FilterValues;
  controllerName: (id: string) => string;
}) {
  const { groupId, scenarioId, seed, priority, reference } = filters;
  const [metric, setMetric] = useState(PERSON);
  const state = useApiResource((signal) => api.experiments.scientific(groupId, {
    scenario_id: scenarioId, seed, priority, reference, metric,
  }, signal), [groupId, scenarioId, seed, priority, reference, metric]);
  const study = state.data;

  return (
    <Card title="Nihai bilimsel değerlendirme" subtitle="S10 · 300 saniyelik koşular · ortak trafik talebi">
      <div className="scientific-toolbar">
        <Field label="Performans metriği" htmlFor="f-metric">
          <select id="f-metric" className="input" value={metric} onChange={(event) => setMetric(event.target.value)}>
            {Object.entries(study?.metrics ?? { [PERSON]: ["İnsan beklemesi"] }).map(([key, [label]]) =>
              <option value={key} key={key}>{label}</option>)}
          </select>
        </Field>
        <div className="scientific-downloads">
          <a className="btn btn--ghost" href={api.experiments.download(groupId, "results.csv")}>CSV indir</a>
          <a className="btn btn--ghost" href={api.experiments.download(groupId, "results.json")}>JSON indir</a>
        </div>
      </div>
      <ErrorMessage error={state.error} onRetry={state.reload} />
      {state.loading && <Loading label="Eşleşmiş sonuçlar hesaplanıyor…" />}
      {study && !state.loading && !state.error && <>
        <div className="scientific-grid">
          {Object.entries(study.person_vs).map(([id, delta]) => <div className="scientific-tile" key={id}>
            <small>İnsan beklemesi · {controllerName(id)} referansı</small><strong><Change delta={delta} /></strong>
          </div>)}
          <div className="scientific-tile"><small>Başarılı koşu · tüm protokol</small>
            <strong>{study.totals.completed}/{study.totals.attempted}</strong></div>
          <div className="scientific-tile"><small>Trafik seed’i · tüm protokol</small><strong>{study.totals.seeds}</strong></div>
          <div className="scientific-tile"><small>Senaryo · tüm protokol</small><strong>{study.totals.scenarios}</strong></div>
        </div>
        <p className="muted small">{study.successful}/{study.attempted} başarılı filtrelenmiş koşu · {study.cohorts} ortak senaryo/seed grubu. Yeşil iyileşme, kırmızı kötüleşme gösterir.</p>
        {study.cohorts === 0 ? <EmptyState title="Eşleşen sonuç bulunamadı">
          Senaryo, seed ve öncelik filtrelerini kontrol edin.
        </EmptyState> : <>
          <h3>{study.metrics[metric][0]} <span className="muted">· {study.metrics[metric][1]}</span></h3>
          {Object.values(study.stats).every((stat) => stat.mean === null) ?
            <EmptyState title="Bu metrik seçili koşulda ölçülmedi" /> :
            <div className="scientific-bars" aria-label="Algoritma ortalamaları">
              {Object.entries(study.stats).map(([id, stat]) => {
                const maximum = Math.max(1, ...Object.values(study.stats).map((entry) => entry.mean ?? 0));
                const comparison = study.vs_reference[id];
                return <div className="scientific-bar" key={id}>
                  <strong>{controllerName(id)}</strong>
                  <div className="scientific-track" aria-hidden="true">
                    <i className={id === "human_centric_dqn" ? "is-human" : undefined}
                      style={{ width: `${100 * (stat.mean ?? 0) / maximum}%` }} />
                  </div>
                  <span>{fmt(stat.mean)} · {comparison ? <Change delta={comparison} /> : "referans"}</span>
                  <small className="muted">{stat.n} seed{stat.ci95 && ` · %95 GA [${stat.ci95.map(fmt).join(" · ")}]`}</small>
                </div>;
              })}
            </div>}
          <details className="scientific-details" open>
            <summary>Performans ödünleşimleri · {controllerName(reference)} referansı</summary>
            {reference === "human_centric_dqn" ? <p className="muted">Human-Centric karşılaştırması için başka bir referans seçin.</p> :
              <dl className="tech-list">
                {Object.entries(study.tradeoffs).map(([key, panel]) => {
                  const row = panel.human_vs[reference];
                  return <div key={key}><dt>{study.metrics[key][0]}</dt><dd>
                    {fmt(row.candidate)} / {fmt(row.reference)} {study.metrics[key][1]}
                    {study.metrics[key][2] !== null && <> · <Change delta={row} /></>}
                  </dd></div>;
                })}
                {study.transit.cohorts > 0 && <div><dt>Toplu taşıma · insan beklemesi</dt>
                  <dd><Change delta={study.transit.person_vs[reference]} /></dd></div>}
              </dl>}
            <p className="muted small">Fairness müdahalesi, her aracın 90 saniye içinde geçeceğini garanti etmez.</p>
          </details>
          {study.ambulance && <details className="scientific-details">
            <summary>Ambulans beklemesi · öncelik açık ve kapalı</summary>
            <dl className="tech-list">{Object.entries(study.ambulance).map(([id, row]) =>
              <div key={id}><dt>{controllerName(id)}</dt><dd>{fmt(row.reference)} → {fmt(row.candidate)} s · <Change delta={row} /></dd></div>)}</dl>
          </details>}
        </>}
      </>}
    </Card>
  );
}
