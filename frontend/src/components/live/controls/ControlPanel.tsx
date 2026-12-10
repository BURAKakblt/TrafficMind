import { useState } from "react";
import { useSimulationForm } from "../../../hooks/useSimulationForm";
import { api } from "../../../services/api";
import type { ControllerInfo, ScenarioSummary, SimulationStatus } from "../../../types/api";
import { LIMITS } from "../../../types/api";
import { fmtClock, fmtInt, fmtNumber } from "../../../utils/format";
import { STATE_LABEL, cleanDescription } from "../../../utils/labels";
import { Badge, type BadgeTone } from "../../common/Badge";
import { Card } from "../../common/Card";
import { Collapsible } from "../../common/Collapsible";
import { Icon, type IconName } from "../../common/Icon";
import { ErrorMessage } from "../../common/States";
import { ControllerPicker } from "./ControllerPicker";
import { Field } from "./Field";

const SPEED_PRESETS = [0.5, 1, 2, 5, 10, 20, 50, 100];

const STATE_TONE: Record<string, BadgeTone> = {
  idle: "muted",
  running: "ok",
  paused: "warn",
  stopped: "info",
  completed: "accent",
  error: "danger",
};

/** Turkish labels for controller parameters (unknown ones show their key). */
const PARAM_LABEL: Record<string, string> = {
  green_s: "Yeşil süresi (s)",
  min_green_s: "Minimum yeşil (s)",
  max_green_s: "Maksimum yeşil (s)",
  decision_interval_s: "Karar aralığı (s)",
  queue_weight: "Kuyruk ağırlığı",
  moving_weight: "Hareketli araç ağırlığı",
  switch_margin: "Geçiş eşiği",
  max_red_s: "En uzun kırmızı (s)",
  model_dir: "Model klasörü",
};

interface Props {
  scenarios: ScenarioSummary[] | null;
  controllers: ControllerInfo[] | null;
  status: SimulationStatus | null;
  connected: boolean;
  onStatus: (status: SimulationStatus) => void;
}

type Command = "start" | "pause" | "resume" | "stop" | "reset" | "restart" | "speed";

interface CommandButton {
  command: Command;
  label: string;
  icon: IconName;
  tooltip: string;
  variant: string;
  enabled: boolean;
  action: () => Promise<SimulationStatus>;
}

export function ControlPanel({ scenarios, controllers, status, connected, onStatus }: Props) {
  const state = status?.state ?? "idle";
  const active = state === "running" || state === "paused";
  const form = useSimulationForm(
    scenarios,
    controllers,
    active ? (status?.config ?? null) : null,
    active ? (status?.speed ?? null) : null,
  );
  const { values, errors, request } = form;
  const [pending, setPending] = useState<Command | null>(null);
  const [error, setError] = useState<unknown>(null);

  const selectedController = controllers?.find((c) => c.controller_id === values.controllerId);
  const locked = active || pending !== null;
  const idleOk = connected && pending === null;

  async function run(command: Command, action: () => Promise<SimulationStatus>) {
    setPending(command);
    setError(null);
    try {
      onStatus(await action());
    } catch (err) {
      setError(err);
    } finally {
      setPending(null);
    }
  }

  function changeSpeed(speed: number) {
    form.update("speed", speed);
    // Speed is the only setting the backend accepts during a run.
    if (status && state !== "idle") void run("speed", () => api.simulation.speed(speed));
  }

  // Same enable rules as before; only the presentation changed.
  const buttons: CommandButton[] = [
    {
      command: "start", label: pending === "start" ? "Başlatılıyor…" : "Başlat", icon: "play", variant: "btn--primary",
      tooltip: "Seçili senaryo ve algoritmayla yeni simülasyon başlat",
      enabled: idleOk && !active && request !== null && Boolean(selectedController?.available),
      action: () => api.simulation.start(request!),
    },
    {
      command: "pause", label: "Duraklat", icon: "pause", variant: "", tooltip: "Simülasyonu duraklat",
      enabled: idleOk && state === "running", action: api.simulation.pause,
    },
    {
      command: "resume", label: "Devam Et", icon: "play", variant: "", tooltip: "Duraklatılan simülasyonu sürdür",
      enabled: idleOk && state === "paused", action: api.simulation.resume,
    },
    {
      command: "stop", label: "Durdur", icon: "stop", variant: "btn--danger", tooltip: "Simülasyonu bitir; son metrikler korunur",
      enabled: idleOk && active, action: api.simulation.stop,
    },
    {
      command: "reset", label: "Sıfırla", icon: "reset", variant: "btn--ghost",
      tooltip: "Koşuyu kapatır, grafikleri temizler ve hazır duruma döner",
      enabled: idleOk && Boolean(status) && state !== "idle", action: () => api.simulation.reset(false),
    },
    {
      command: "restart", label: "Yeniden", icon: "restart", variant: "btn--ghost",
      tooltip: "Son ayarlarla simülasyonu baştan (t = 0) yeniden başlat",
      enabled: idleOk && Boolean(status?.config), action: () => api.simulation.reset(true),
    },
  ];

  const paramKeys = Object.keys(form.paramDefaults ?? {});
  const advancedErrors = Boolean(errors.seed || errors.duration || errors.density || errors.car || errors.bus || errors.ambulance || errors.params);

  return (
    <Card className="control-panel" title="Simülasyon kontrolü"
      actions={<Badge tone={STATE_TONE[state]} dot>{STATE_LABEL[state]}</Badge>}>
      <div className="run-progress" aria-label="Simülasyon ilerlemesi">
        <div className="run-progress__meta">
          <span className="run-progress__clock">
            <strong>{fmtClock(status?.time_s)}</strong> <span className="muted">/ {fmtClock(status?.duration_s)}</span>
          </span>
          <span className="muted">Adım {fmtInt(status?.step)}</span>
        </div>
        <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={100}
          aria-valuenow={Math.round((status?.progress ?? 0) * 100)} aria-label="İlerleme">
          <div className="progress__bar" style={{ width: `${Math.round((status?.progress ?? 0) * 100)}%` }} />
        </div>
      </div>

      <div className="cmd-grid">
        {buttons.map((b) => (
          <button key={b.command} type="button" className={`btn btn--cmd ${b.variant}`} disabled={!b.enabled}
            title={b.tooltip} aria-label={b.tooltip === b.label ? b.label : `${b.label}: ${b.tooltip}`}
            onClick={() => run(b.command, b.action)}>
            <Icon name={b.icon} />
            <span>{b.label}</span>
          </button>
        ))}
      </div>
      {!connected && <div className="alert alert--warn" role="status">Backend bağlantısı yok; komutlar gönderilemez.</div>}
      {active && <p className="hint-line">Koşu sürerken ayarlar kilitlidir; yalnızca oynatma hızı değiştirilebilir.</p>}
      <ErrorMessage error={error} />
      {status?.state === "error" && status.error && (
        <div className="alert alert--danger" role="alert">Simülasyon hatası: {status.error}</div>
      )}

      <Field label="Trafik senaryosu" htmlFor="scenario">
        <select id="scenario" className="input" value={values.scenarioId} disabled={locked}
          onChange={(e) => form.update("scenarioId", e.target.value)}>
          {scenarios?.map((s) => <option key={s.scenario_id} value={s.scenario_id}>{s.title}</option>)}
        </select>
      </Field>
      {scenarios && (
        <p className="scenario-desc">{cleanDescription(scenarios.find((s) => s.scenario_id === values.scenarioId)?.description)}</p>
      )}

      <div className="field">
        <span className="field__label">Kontrol algoritması</span>
        {controllers ? (
          <ControllerPicker controllers={controllers} value={values.controllerId}
            onChange={(id) => {
              form.update("controllerId", id);
              if (controllers.some((entry) => entry.controller_id === id && entry.model)) {
                form.update("ambulancePriority", true);
              }
            }} disabled={locked} />
        ) : (
          <p className="muted small">Algoritma listesi yükleniyor…</p>
        )}
      </div>

      <div className="form-row">
        <Field label="Oynatma hızı" htmlFor="speed">
          <select id="speed" className="input" value={values.speed} disabled={pending === "speed" || (!connected && active)}
            title="Gerçek saniye başına simüle edilen saniye; fizik ve metrikler değişmez"
            onChange={(e) => changeSpeed(Number(e.target.value))}>
            {[...new Set([...SPEED_PRESETS, values.speed])].sort((a, b) => a - b).map((s) => (
              <option key={s} value={s}>{fmtNumber(s, 1)}×</option>
            ))}
          </select>
        </Field>
        <label className={`toggle ${locked ? "is-disabled" : ""}`}
          title="Açıkken yaklaşan ambulansın yönüne güvenli geçişle yeşil verilir; kapalıyken ambulanslar yalnızca izlenir">
          <input type="checkbox" checked={values.ambulancePriority} disabled={locked}
            onChange={(e) => form.update("ambulancePriority", e.target.checked)} />
          <span className="toggle__track"><span className="toggle__thumb" /></span>
          <span className="toggle__text">Ambulans önceliği<span className="toggle__state">{values.ambulancePriority ? "Açık" : "Kapalı"}</span></span>
        </label>
      </div>

      <Collapsible
        className={advancedErrors ? "has-error" : ""}
        title={<><Icon name="sliders" /> Gelişmiş ayarlar</>}
        summary={`seed ${values.seed || "—"} · ${values.duration || "—"} s · yoğunluk ×${values.density || "—"}${advancedErrors ? " · hatalı alan var" : ""}`}
      >
        <div className="form-grid form-grid--3">
          <Field label="Seed" htmlFor="seed" error={errors.seed} hint="Trafik talebi">
            <input id="seed" className="input" inputMode="numeric" value={values.seed} disabled={locked}
              onChange={(e) => form.update("seed", e.target.value)} />
          </Field>
          <Field label="Süre (s)" htmlFor="duration" error={errors.duration} hint={`en fazla ${fmtInt(LIMITS.duration.max)}`}>
            <input id="duration" className="input" inputMode="decimal" value={values.duration} disabled={locked}
              onChange={(e) => form.update("duration", e.target.value)} />
          </Field>
          <Field label="Yoğunluk ×" htmlFor="density" error={errors.density} hint={`0–${LIMITS.density.max}`}>
            <input id="density" className="input" inputMode="decimal" value={values.density} disabled={locked}
              onChange={(e) => form.update("density", e.target.value)} />
          </Field>
        </div>
        <div className="section-label">Araç başına yolcu</div>
        <div className="form-grid form-grid--3">
          {(["car", "bus", "ambulance"] as const).map((key) => (
            <Field key={key} label={key === "car" ? "Otomobil" : key === "bus" ? "Otobüs" : "Ambulans"}
              htmlFor={`p-${key}`} error={errors[key]}
              hint={`${LIMITS.passengers[key].min}–${LIMITS.passengers[key].max} kişi`}>
              <input id={`p-${key}`} className="input" inputMode="numeric" value={values.passengers[key]}
                disabled={locked} onChange={(e) => form.updatePassenger(key, e.target.value)} />
            </Field>
          ))}
        </div>
        {paramKeys.length > 0 && (
          <>
            <div className="section-label section-label--row">
              <span>{selectedController?.display_name ?? "Algoritma"} parametreleri</span>
              {!locked && (
                <button type="button" className="link-btn" onClick={form.resetParams}>Varsayılanlar</button>
              )}
            </div>
            <div className="form-grid">
              {paramKeys.map((key) => (
                <Field key={key} label={PARAM_LABEL[key] ?? key} htmlFor={`cp-${key}`} error={errors.params?.[key]}
                  hint={Array.isArray(form.paramDefaults?.[key]) ? "Tek değer veya grup başına virgülle" : undefined}>
                  <input id={`cp-${key}`} className="input" value={values.controllerParams[key] ?? ""} disabled={locked}
                    onChange={(e) => form.updateParam(key, e.target.value)} />
                </Field>
              ))}
            </div>
            <p className="muted small">Yalnızca varsayılandan farklı değerler gönderilir; geçerlilik backend'de denetlenir.</p>
          </>
        )}
      </Collapsible>
    </Card>
  );
}
