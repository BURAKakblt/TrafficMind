import { useState } from "react";
import { useSimulationForm } from "../../../hooks/useSimulationForm";
import { api } from "../../../services/api";
import type { ControllerInfo, ScenarioSummary, SimulationStatus } from "../../../types/api";
import { LIMITS } from "../../../types/api";
import { fmtClock, fmtInt, fmtNumber } from "../../../utils/format";
import { STATE_LABEL } from "../../../utils/labels";
import { Badge, type BadgeTone } from "../../common/Badge";
import { Card } from "../../common/Card";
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

interface Props {
  scenarios: ScenarioSummary[] | null;
  controllers: ControllerInfo[] | null;
  status: SimulationStatus | null;
  connected: boolean;
  onStatus: (status: SimulationStatus) => void;
}

type Command = "start" | "pause" | "resume" | "stop" | "reset" | "restart" | "speed";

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

  const canStart =
    connected && !active && pending === null && request !== null && Boolean(selectedController?.available);

  function changeSpeed(speed: number) {
    form.update("speed", speed);
    // Speed is the only setting the backend accepts during a run.
    if (status && state !== "idle") void run("speed", () => api.simulation.speed(speed));
  }

  return (
    <Card
      title="Simülasyon kontrolü"
      subtitle={active ? "Çalışan koşunun ayarları kilitli; yalnızca oynatma hızı değiştirilebilir." : "Senaryoyu ve algoritmayı seçip başlatın."}
      actions={<Badge tone={STATE_TONE[state]} dot>{STATE_LABEL[state]}</Badge>}
      className="control-panel"
    >
      <div className="run-progress" aria-label="Simülasyon ilerlemesi">
        <div className="run-progress__meta">
          <span>Simülasyon saati <strong>{fmtClock(status?.time_s)}</strong> / {fmtClock(status?.duration_s)}</span>
          <span>Adım {fmtInt(status?.step)}</span>
        </div>
        <div className="progress"><div className="progress__bar" style={{ width: `${Math.round((status?.progress ?? 0) * 100)}%` }} /></div>
      </div>

      <div className="button-row">
        <button type="button" className="btn btn--primary" disabled={!canStart}
          onClick={() => request && run("start", () => api.simulation.start(request))}>
          {pending === "start" ? "Başlatılıyor…" : "Başlat"}
        </button>
        <button type="button" className="btn" disabled={!connected || state !== "running" || pending !== null}
          onClick={() => run("pause", api.simulation.pause)}>Duraklat</button>
        <button type="button" className="btn" disabled={!connected || state !== "paused" || pending !== null}
          onClick={() => run("resume", api.simulation.resume)}>Devam et</button>
        <button type="button" className="btn btn--danger" disabled={!connected || !active || pending !== null}
          onClick={() => run("stop", api.simulation.stop)}>Durdur</button>
        <button type="button" className="btn btn--ghost" disabled={!connected || !status || state === "idle" || pending !== null}
          onClick={() => run("reset", () => api.simulation.reset(false))}
          title="Koşuyu kapatır, grafikleri temizler ve hazır duruma döner">Sıfırla</button>
        <button type="button" className="btn btn--ghost" disabled={!status?.config || pending !== null || !connected}
          onClick={() => run("restart", () => api.simulation.reset(true))}
          title="Son yapılandırmayla t=0'dan yeniden başlatır">Aynı ayarlarla yeniden başlat</button>
      </div>
      {!connected && <div className="alert alert--warn">Backend bağlantısı yok; komutlar gönderilemez.</div>}
      <ErrorMessage error={error} />
      {status?.state === "error" && status.error && (
        <div className="alert alert--danger">Simülasyon hatası: {status.error}</div>
      )}

      <div className="form-grid">
        <Field label="Senaryo" htmlFor="scenario">
          <select id="scenario" className="input" value={values.scenarioId} disabled={locked}
            onChange={(e) => form.update("scenarioId", e.target.value)}>
            {scenarios?.map((s) => (
              <option key={s.scenario_id} value={s.scenario_id}>{s.title}</option>
            ))}
          </select>
        </Field>
        <Field label="Oynatma hızı" htmlFor="speed"
          hint="Gerçek saniye başına simüle edilen saniye; fizik ve metrikler değişmez.">
          <select id="speed" className="input" value={values.speed} disabled={pending === "speed" || (!connected && active)}
            onChange={(e) => changeSpeed(Number(e.target.value))}>
            {[...new Set([...SPEED_PRESETS, values.speed])].sort((a, b) => a - b).map((s) => (
              <option key={s} value={s}>{fmtNumber(s, 1)}×</option>
            ))}
          </select>
        </Field>
      </div>
      {scenarios && (
        <p className="muted small scenario-desc">
          {scenarios.find((s) => s.scenario_id === values.scenarioId)?.description}
        </p>
      )}

      <div className="section-label">Kontrol algoritması</div>
      {controllers ? (
        <ControllerPicker controllers={controllers} value={values.controllerId}
          onChange={(id) => form.update("controllerId", id)} disabled={locked} />
      ) : (
        <p className="muted small">Algoritma listesi yükleniyor…</p>
      )}

      <div className="form-grid form-grid--3">
        <Field label="Seed" htmlFor="seed" error={errors.seed} hint="Trafik talebi seed'i">
          <input id="seed" className="input" inputMode="numeric" value={values.seed} disabled={locked}
            onChange={(e) => form.update("seed", e.target.value)} />
        </Field>
        <Field label="Süre (s)" htmlFor="duration" error={errors.duration}>
          <input id="duration" className="input" inputMode="decimal" value={values.duration} disabled={locked}
            onChange={(e) => form.update("duration", e.target.value)} />
        </Field>
        <Field label="Yoğunluk çarpanı" htmlFor="density" error={errors.density} hint={`Tüm geliş oranları × (en fazla ${LIMITS.density.max})`}>
          <input id="density" className="input" inputMode="decimal" value={values.density} disabled={locked}
            onChange={(e) => form.update("density", e.target.value)} />
        </Field>
      </div>

      <div className="section-label">Araç başına yolcu varsayımı</div>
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

      <label className={`toggle ${locked ? "is-disabled" : ""}`}>
        <input type="checkbox" checked={values.ambulancePriority} disabled={locked}
          onChange={(e) => form.update("ambulancePriority", e.target.checked)} />
        <span className="toggle__track"><span className="toggle__thumb" /></span>
        <span>
          <strong>Ambulans önceliği</strong>
          <span className="muted small block">Açıkken yaklaşan ambulansın yönüne güvenli geçişle yeşil verilir; kapalıyken ambulanslar yalnızca izlenir.</span>
        </span>
      </label>
    </Card>
  );
}
