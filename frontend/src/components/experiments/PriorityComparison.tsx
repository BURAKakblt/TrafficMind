import type { ExperimentRecord } from "../../types/api";
import { fmtNumber, fmtPct } from "../../utils/format";
import { changePct, recordMean } from "../../utils/experiments";
import { Card } from "../common/Card";
import { EmptyState } from "../common/States";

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
