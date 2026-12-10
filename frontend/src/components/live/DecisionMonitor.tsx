import type { ControllerInfo, SimulationFrame } from "../../types/api";
import { fmtInt, fmtNumber } from "../../utils/format";
import { Badge } from "../common/Badge";
import { Card } from "../common/Card";
import { Collapsible } from "../common/Collapsible";
import { Stat } from "../common/Stat";

const ACTIONS = ["Koru", "Kuzey–güney yeşili", "Doğu–batı yeşili"];
const STATUS: Record<string, string> = {
  already_active: "Aktif faz korundu", transition_started: "Güvenli geçiş başladı",
  queued: "Minimum yeşil bekleniyor", redirected: "Geçiş hedefi güncellendi", rejected: "Talep reddedildi",
};
const PHASES: Record<string, string> = {
  "north-south-green": "Kuzey–güney yeşili", "east-west-green": "Doğu–batı yeşili",
};
const phaseName = (phase: string | null) => phase ? PHASES[phase] ?? phase : "—";
const actionName = (id: number | null) => id === null ? "—" : ACTIONS[id] ?? "—";

export function DecisionMonitor({ controller, frame }: { controller?: ControllerInfo; frame: SimulationFrame | null }) {
  const model = controller?.model;
  const event = frame?.policy_decision;
  if (!model && !event) return null;
  return (
    <div className="policy-layout">
      <Card title="Model kararları" className="policy-card" subtitle={controller?.display_name ?? event?.controller_id}
        actions={event && <Badge tone={event.ambulance_priority || event.fairness_intervention ? "warn" : "accent"} dot>
          {event.ambulance_priority ? "Ambulans devrede" : event.fairness_intervention ? "Adalet müdahalesi" : "Politika kararı"}
        </Badge>}>
        {event ? (
          <div className="stat-grid">
            <Stat label="Karar zamanı" value={fmtNumber(event.time_s, 0)} unit="s" />
            <Stat label="Ajan önerisi" value={event.ambulance_priority ? "Ajan çağrılmadı" : actionName(event.proposed_action)} />
            <Stat label="Sinyale iletilen aksiyon" value={actionName(event.applied_action)} />
            <Stat label="Karar anındaki faz" value={phaseName(event.current_phase)} />
            <Stat label="Talep edilen faz" value={phaseName(event.requested_phase)} />
            <Stat label="Güvenlik durumu" value={event.request_status ? STATUS[event.request_status] ?? event.request_status : "Faz talebi yok"} />
            <Stat label="Canlı sinyal fazı" value={phaseName(frame?.signal.phase_name ?? null)} />
            <Stat label="Müdahale nedeni" value={event.fairness_intervention
              ? `Yön ${fmtNumber(event.fairness_intervention.unserved_s, 0)} s hizmet alamadı`
              : event.ambulance_priority ? event.reason.replace(/^emergency: /, "") : "Müdahale yok"} />
          </div>
        ) : <p className="muted">İlk model kararı bekleniyor.</p>}
      </Card>
      {model && <section className="card model-card"><Collapsible title="Model paketi" summary={model.version ?? undefined}>
        <div className="stat-grid">
          <Stat label="Algoritma ve cihaz" value={`${model.algorithm} · ${model.device?.toUpperCase() ?? "—"}`} />
          <Stat label="Gözlem" value={`${fmtInt(model.observation_size)} özellik · ${model.observation_profile}`} />
          <Stat label="Gizli katmanlar" value={model.network?.join(" × ") ?? "—"} />
          <Stat label="Ajan seed’i" value={fmtInt(model.training_seed)} />
          <Stat label="Seçilen checkpoint" value={`${fmtInt(model.checkpoint)} / ${fmtInt(model.training_budget)}`} unit="adım" />
          <Stat label="Karar aralığı" value={fmtInt(model.decision_interval_s)} unit="s" />
          <Stat label="Ödül" value={model.reward?.fairness_weight === undefined ? "Araç beklemesi" : "Kişi beklemesi ve soft adalet"} />
          <Stat label="Adalet" value={model.fairness.enabled
            ? `Soft ${fmtNumber(model.reward?.fairness_weight, 1)} · ${fmtInt(model.soft_threshold_s)} s · hard ${fmtInt(model.fairness.max_unserved_s)} s`
            : "Kapalı"} />
        </div>
      </Collapsible></section>}
    </div>
  );
}
