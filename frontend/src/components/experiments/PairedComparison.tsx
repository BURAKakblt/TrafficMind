import type { PairedRow } from "../../types/api";
import { fmtPct } from "../../utils/format";
import { metricLabel } from "../../utils/labels";
import { Card } from "../common/Card";
import { EmptyState } from "../common/States";

const SHOWN = [
  "waiting.mean_vehicle_waiting_s",
  "waiting.mean_person_waiting_s",
  "waiting.total_person_waiting_s",
  "fairness.p95_vehicle_waiting_s",
  "fairness.max_vehicle_waiting_s",
  "queue.mean_queue_vehicles",
  "queue.max_queue_length_m",
  "throughput.crossed_vehicles",
  "throughput.crossed_passengers",
  "demand.mean_demand_delay_person_s",
  "emissions.co2_g",
  "emergency.total_ambulance_waiting_s",
];

interface Props {
  rows: PairedRow[];
  reference: string;
  controllerName: (id: string) => string;
}

function tone(value: number | null): string {
  if (value === null || Math.abs(value) < 0.05) return "";
  return value > 0 ? "text-good" : "text-bad";
}

/** Improvement with a direction symbol so the meaning does not rely on colour alone. */
function Improvement({ value }: { value: number | null }) {
  const symbol = value === null || Math.abs(value) < 0.05 ? "" : value > 0 ? "▲ " : "▼ ";
  return <>{symbol}{fmtPct(value)}</>;
}

/** Seed-paired improvement vs the reference controller (summary.paired). */
export function PairedComparison({ rows, reference, controllerName }: Props) {
  const blocks = new Map<string, PairedRow[]>();
  for (const row of rows) {
    if (!SHOWN.includes(row.metric)) continue;
    const key = `${row.controller_id}|${row.ambulance_priority}|${row.duration_s}`;
    blocks.set(key, [...(blocks.get(key) ?? []), row]);
  }

  return (
    <Card title={`${controllerName(reference)} referansına göre değişim`} subtitle="Aynı seed'lerle eşleştirilmiş karşılaştırma">
      <div className="explain">
        <strong>Yüzdeler nasıl okunur?</strong> <span className="text-good">▲ pozitif = referanstan daha iyi</span>, <span className="text-bad">▼ negatif = daha kötü</span>. Değişim = (algoritma − referans) / |referans| × 100. Tabloda bu değişim
        <em> iyileşme</em> olarak gösterilir: bekleme, kuyruk, gecikme ve CO₂ gibi düşük olması iyi metriklerde işaret ters çevrilir;
        geçen araç/yolcu gibi yüksek olması iyi metriklerde aynen kalır. Böylece <span className="text-good">pozitif değer her zaman
        referanstan daha iyi</span>, <span className="text-bad">negatif değer daha kötü</span> demektir. Eşleştirme yalnızca aynı senaryo,
        seed, süre ve öncelik ayarında ve aynı trafik talebi (parmak izi + rota SHA-256) kullanıldıysa yapılır. Az sayıda seed genel başarı kanıtı değildir.
      </div>
      {blocks.size === 0 ? (
        <EmptyState title="Eşleştirilmiş karşılaştırma yok">
          Seçili filtrelerde referans algoritmayla ({controllerName(reference)}) aynı seed'de eşleşen başarılı koşu bulunmuyor.
          Algoritma filtresi referansı dışlıyorsa “Tüm algoritmalar”ı seçin.
        </EmptyState>
      ) : (
        [...blocks.entries()].map(([key, items]) => {
          const first = items[0];
          const seeds = Object.keys(first.improvement_pct_by_seed);
          return (
            <div key={key} className="paired-block">
              <div className="paired-block__title">
                {controllerName(first.controller_id)} <span className="muted">· öncelik {first.ambulance_priority ? "açık" : "kapalı"} · {first.duration_s} s · {first.n_pairs} eşleşme</span>
              </div>
              <div className="table-wrap">
                <table className="table table--compact">
                  <thead>
                    <tr>
                      <th>Metrik</th>
                      <th className="num">Ortalama iyileşme</th>
                      <th className="num" title="İyileşme yüzdelerinin seed'ler arası standart sapması (yüzde puanı)">Std (puan)</th>
                      <th className="num">Daha iyi / kötü / eşit</th>
                      {seeds.map((s) => <th key={s} className="num">seed {s}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {SHOWN.map((metric) => items.find((r) => r.metric === metric)).filter((r): r is PairedRow => Boolean(r)).map((row) => (
                      <tr key={row.metric}>
                        <td className={row.metric.includes("person") || row.metric.includes("passengers") ? "cell-human" : ""}>{metricLabel(row.metric)} <span className="muted small">({row.direction === "lower_is_better" ? "düşük iyi" : "yüksek iyi"})</span></td>
                        <td className={`num cell-strong ${tone(row.mean_improvement_pct)}`}><Improvement value={row.mean_improvement_pct} /></td>
                        <td className="num">{row.std_improvement_pct === null ? "—" : fmtPct(row.std_improvement_pct, 1, false)}</td>
                        <td className="num">{row.better} / {row.worse} / {row.ties}</td>
                        {seeds.map((s) => {
                          const v = row.improvement_pct_by_seed[s] ?? null;
                          return <td key={s} className={`num ${tone(v)}`}><Improvement value={v} /></td>;
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          );
        })
      )}
    </Card>
  );
}
