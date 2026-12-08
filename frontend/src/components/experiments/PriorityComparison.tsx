import { Bar, BarChart, CartesianGrid, Legend, Tooltip, XAxis, YAxis } from "recharts";
import type { ExperimentRecord } from "../../types/api";
import { fmtNumber, fmtPct } from "../../utils/format";
import { changePct, recordMean } from "../../utils/experiments";
import { Card } from "../common/Card";
import { ChartFrame } from "../common/ChartFrame";
import { COLORS, axisLabel, axisProps, gridProps, legendProps, tooltipProps } from "../common/chartTheme";
import { EmptyState } from "../common/States";

const CHART_METRICS = [
  { path: "emergency.total_ambulance_waiting_s", title: "Toplam ambulans beklemesi", unit: "s" },
  { path: "emergency.mean_ambulance_crossing_s", title: "Ortalama ambulans geçiş süresi", unit: "s" },
  { path: "waiting.mean_person_waiting_s", title: "Ortalama insan beklemesi (tüm trafik)", unit: "s/kişi" },
];

const METRICS: { path: string; label: string; unit: string }[] = [
  { path: "emergency.total_ambulance_waiting_s", label: "Toplam ambulans beklemesi", unit: "s" },
  { path: "emergency.max_ambulance_waiting_s", label: "Maksimum ambulans beklemesi", unit: "s" },
  { path: "emergency.mean_ambulance_crossing_s", label: "Ortalama ambulans geçiş süresi", unit: "s" },
  { path: "waiting.mean_person_waiting_s", label: "Ortalama insan beklemesi", unit: "s/kişi" },
  { path: "waiting.non_emergency_person_waiting_s", label: "Ambulans dışı insan beklemesi", unit: "kişi·s" },
  { path: "waiting.mean_vehicle_waiting_s", label: "Ortalama araç beklemesi", unit: "s/araç" },
];

interface Props {
  records: ExperimentRecord[];
  controllerName: (id: string) => string;
}

/**
 * Priority off vs on for the same controller, from the successful run
 * records (means over the seeds that ran in both settings).
 */
export function PriorityComparison({ records, controllerName }: Props) {
  const blocks: { key: string; title: string; off: ExperimentRecord[]; on: ExperimentRecord[] }[] = [];
  const keys = [...new Set(records.map((r) => `${r.scenario_id}|${r.controller_id}|${r.duration_s}`))].sort();
  for (const key of keys) {
    const members = records.filter((r) => `${r.scenario_id}|${r.controller_id}|${r.duration_s}` === key);
    const offSeeds = new Set(members.filter((r) => !r.ambulance_priority).map((r) => r.seed));
    const onSeeds = new Set(members.filter((r) => r.ambulance_priority).map((r) => r.seed));
    const shared = [...offSeeds].filter((s) => onSeeds.has(s));
    if (shared.length === 0) continue;
    const [scenario, controller, duration] = key.split("|");
    blocks.push({
      key,
      title: `${controllerName(controller)} · ${scenario} · ${duration} s · seed ${shared.sort((a, b) => a - b).join(", ")}`,
      off: members.filter((r) => !r.ambulance_priority && shared.includes(r.seed)),
      on: members.filter((r) => r.ambulance_priority && shared.includes(r.seed)),
    });
  }

  return (
    <Card title="Ambulans önceliği: açık / kapalı" subtitle="Aynı algoritma ve aynı seed'lerde öncelik ayarının etkisi">
      {blocks.length === 0 ? (
        <EmptyState title="Karşılaştırma yapılamıyor">
          Seçili filtrelerde aynı seed'lerle hem öncelik açık hem kapalı çalıştırılmış başarılı koşu yok. Deneyleri
          <code>--ambulance-priority both</code> ile çalıştırın ve öncelik filtresini “Açık ve kapalı” bırakın.
        </EmptyState>
      ) : (
        <>
          <p className="muted small">
            Değişim = (açık − kapalı) / |kapalı| × 100; bu tabloda işaret çevrilmez, negatif değer öncelik açıkken metriğin <em>düştüğünü</em> gösterir.
            Ambulans görülmeyen koşularda ambulans süreleri “—” olur.
          </p>
          <div className="priority-charts">
            {CHART_METRICS.map((m) => {
              const mixed = new Set(blocks.map((b) => b.off[0]?.duration_s)).size > 1;
              const data = blocks.map((b) => ({
                name: mixed ? `${b.title.split(" · ")[0]} · ${b.off[0]?.duration_s} s` : b.title.split(" · ")[0],
                off: recordMean(b.off, m.path).mean,
                on: recordMean(b.on, m.path).mean,
              }));
              return (
                <div key={m.path} className="priority-chart">
                  <div className="priority-chart__title">{m.title}</div>
                  <ChartFrame height={190}>
                    <BarChart data={data} margin={{ top: 6, right: 6, bottom: 0, left: 0 }}>
                      <CartesianGrid {...gridProps} />
                      <XAxis {...axisProps} dataKey="name" interval={0} tick={{ ...axisProps.tick, fontSize: 10.5 }} />
                      <YAxis {...axisProps} width={48} label={axisLabel(m.unit)} />
                      <Tooltip {...tooltipProps} cursor={{ fill: "rgba(45,212,191,0.08)" }}
                        formatter={(v: unknown) => `${fmtNumber(typeof v === "number" ? v : null, 1)} ${m.unit}`} />
                      <Legend {...legendProps} />
                      <Bar dataKey="off" name="Öncelik kapalı" fill={COLORS.neutral} radius={[3, 3, 0, 0]} isAnimationActive={false} maxBarSize={44} />
                      <Bar dataKey="on" name="Öncelik açık" fill={COLORS.person} radius={[3, 3, 0, 0]} isAnimationActive={false} maxBarSize={44} />
                    </BarChart>
                  </ChartFrame>
                </div>
              );
            })}
          </div>
          {blocks.map((block) => (
            <div key={block.key} className="paired-block">
              <div className="paired-block__title">{block.title}</div>
              <div className="table-wrap">
                <table className="table table--compact">
                  <thead>
                    <tr>
                      <th>Metrik</th>
                      <th className="num">Öncelik kapalı</th>
                      <th className="num">Öncelik açık</th>
                      <th className="num">Değişim</th>
                    </tr>
                  </thead>
                  <tbody>
                    {METRICS.map((m) => {
                      const off = recordMean(block.off, m.path).mean;
                      const on = recordMean(block.on, m.path).mean;
                      const change = changePct(on, off);
                      return (
                        <tr key={m.path}>
                          <td>{m.label} <span className="muted small">({m.unit})</span></td>
                          <td className="num">{fmtNumber(off, 1)}</td>
                          <td className="num">{fmtNumber(on, 1)}</td>
                          <td className="num cell-strong">{fmtPct(change)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </>
      )}
    </Card>
  );
}
