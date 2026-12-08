import type { ExperimentGroupInfo, SummaryBody } from "../../types/api";
import { fmtDateTime, fmtInt } from "../../utils/format";
import { Badge } from "../common/Badge";
import { Card } from "../common/Card";
import { Kpi } from "../common/Kpi";
import { comparedControllers } from "../../utils/experiments";

export function GroupOverview({ group, summary, controllerName }: { group: ExperimentGroupInfo; summary: SummaryBody | null; controllerName: (id: string) => string }) {
  // A controller whose runs all failed is not part of the comparison.
  const compared = summary ? comparedControllers(summary.groups) : [];
  const failedOnly = summary
    ? [...new Set(summary.groups.map((g) => g.controller_id))].filter((c) => !compared.includes(c))
    : [];
  const consistency = summary?.demand_consistency ?? [];
  const inconsistent = consistency.filter((c) => c.consistent === false).length;
  const unknown = consistency.filter((c) => c.consistent === null).length;
  return (
    <Card
      title={`Grup: ${group.group_id}`}
      subtitle={`Oluşturulma: ${fmtDateTime(group.created_at)}`}
      actions={
        inconsistent > 0 ? <Badge tone="danger">{inconsistent} talep tutarsızlığı</Badge>
          : consistency.length > 0 ? <Badge tone="ok">Talep tutarlı{unknown ? ` (${unknown} bilinmiyor)` : ""}</Badge> : null
      }
    >
      <div className="kpi-strip kpi-strip--4">
        <Kpi icon="queue" label="Toplam koşu (grup)" value={fmtInt(group.runs)} scope={`${group.scenarios.length} senaryo · seed ${group.seeds.join(", ") || "—"}`} />
        <Kpi icon="check" label="Başarılı koşu" value={fmtInt(group.successful)} scope="İstatistiklere dahil" />
        <Kpi icon="close" label="Başarısız koşu" value={fmtInt(group.failed)} scope={group.failed > 0 ? "Aşağıda ayrıca listelenir" : "Başarısız koşu yok"} />
        <Kpi icon="sliders" label="Karşılaştırılan algoritma" value={summary ? fmtInt(compared.length) : "—"}
          scope={summary
            ? `${compared.map(controllerName).join(", ") || "yok"}${failedOnly.length ? ` · yalnızca başarısız: ${failedOnly.map(controllerName).join(", ")}` : ""}`
            : "yükleniyor"} />
      </div>
      <p className="muted small">
        Talep tutarlılığı: aynı senaryo, seed ve sürede tüm algoritmalar aynı trafik talebini (parmak izi ve rota dosyası SHA-256) kullanmalıdır.
        İstatistiklere yalnızca başarılı koşular girer.
      </p>
    </Card>
  );
}
