import type { ExperimentGroupInfo, SummaryBody } from "../../types/api";
import { fmtDateTime, fmtInt } from "../../utils/format";
import { Badge } from "../common/Badge";
import { Card } from "../common/Card";
import { Stat } from "../common/Stat";

export function GroupOverview({ group, summary }: { group: ExperimentGroupInfo; summary: SummaryBody | null }) {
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
      <div className="stat-grid">
        <Stat label="Koşu" value={fmtInt(group.runs)} />
        <Stat label="Başarılı" value={fmtInt(group.successful)} tone="accent" />
        <Stat label="Başarısız" value={fmtInt(group.failed)} tone={group.failed > 0 ? "danger" : "default"} />
        <Stat label="Senaryo" value={fmtInt(group.scenarios.length)} />
        <Stat label="Algoritma" value={fmtInt(group.controllers.length)} />
        <Stat label="Seed'ler" value={group.seeds.join(", ") || "—"} />
      </div>
      <p className="muted small">
        Talep tutarlılığı: aynı senaryo, seed ve sürede tüm algoritmalar aynı trafik talebini (parmak izi ve rota dosyası SHA-256) kullanmalıdır.
        İstatistiklere yalnızca başarılı koşular girer.
      </p>
    </Card>
  );
}
