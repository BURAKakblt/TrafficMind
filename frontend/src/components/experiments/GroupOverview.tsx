import type { ExperimentGroupInfo, SummaryBody } from "../../types/api";
import { fmtDateTime, fmtInt } from "../../utils/format";
import { Badge } from "../common/Badge";
import { Card } from "../common/Card";
import { Kpi } from "../common/Kpi";

export function GroupOverview({ group, summary, controllerName }: { group: ExperimentGroupInfo; summary: SummaryBody | null; controllerName: (id: string) => string }) {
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
        <Kpi icon="queue" label="Toplam koşu" value={fmtInt(group.runs)} scope={`${group.scenarios.length} senaryo · seed ${group.seeds.join(", ") || "—"}`} />
        <Kpi icon="check" label="Başarılı koşu" value={fmtInt(group.successful)} scope="İstatistiklere dahil" />
        <Kpi icon="close" label="Başarısız koşu" value={fmtInt(group.failed)} scope={group.failed > 0 ? "Aşağıda ayrıca listelenir" : "Başarısız koşu yok"} />
        <Kpi icon="sliders" label="Karşılaştırılan algoritma" value={fmtInt(group.controllers.length)} scope={group.controllers.map(controllerName).join(", ")} />
      </div>
      <p className="muted small">
        Talep tutarlılığı: aynı senaryo, seed ve sürede tüm algoritmalar aynı trafik talebini (parmak izi ve rota dosyası SHA-256) kullanmalıdır.
        İstatistiklere yalnızca başarılı koşular girer.
      </p>
    </Card>
  );
}
