import { useMemo } from "react";
import type { NetworkGeometry, SignalFrame } from "../../types/api";
import { fmtNumber } from "../../utils/format";
import { APPROACH_ORDER, CONTROL_MODE_LABEL, SIGNAL_KIND_LABEL, approachLabel, phaseAxis } from "../../utils/labels";
import { LIGHT_LABEL, TURN_ARROW, TURN_LABEL, lightColor } from "../../utils/signal";
import { Card } from "../common/Card";

interface Props {
  signal: SignalFrame | null;
  network: NetworkGeometry | null;
}

/** Live signal state per approach and turn, from SignalFrame.state and the TLS link map. */
export function SignalStatus({ signal, network }: Props) {
  const links = useMemo(() => {
    const signals = network?.traffic_lights[0]?.signals ?? [];
    const byApproach = new Map<string, typeof signals>();
    for (const s of signals) {
      const key = s.approach ?? "?";
      byApproach.set(key, [...(byApproach.get(key) ?? []), s]);
    }
    return byApproach;
  }, [network]);

  const axis = signal ? phaseAxis(signal.phase_name) : null;
  return (
    <Card title="Trafik ışığı" subtitle={signal ? CONTROL_MODE_LABEL[signal.mode] ?? signal.mode : "Veri yok"}>
      {signal ? (
        <>
          <div className="signal-head">
            <span className={`signal-kind signal-kind--${signal.kind}`}>{SIGNAL_KIND_LABEL[signal.kind] ?? signal.kind}</span>
            <span className="signal-axis">{axis ? `${axis} ekseni` : "Ara faz"}</span>
            <span className="muted small">
              {fmtNumber(signal.elapsed_s, 0)} s{signal.duration_s !== null ? ` / ${fmtNumber(signal.duration_s, 0)} s` : ""}
            </span>
          </div>
          <div className="signal-grid">
            {APPROACH_ORDER.map((name) => (
              <div key={name} className="signal-row">
                <span className="signal-row__name">{approachLabel(name)}</span>
                <span className="signal-row__links">
                  {(links.get(name) ?? []).map((s) => {
                    const color = lightColor(signal.state[s.link_index]);
                    return (
                      <span key={s.link_index} className={`link-chip light-chip--${color}`}
                        title={`${TURN_LABEL[s.turn] ?? s.turn}: ${LIGHT_LABEL[color]}`}>
                        {TURN_ARROW[s.turn] ?? s.turn}
                      </span>
                    );
                  })}
                </span>
              </div>
            ))}
          </div>
          {signal.pending_phase_index !== null && (
            <p className="muted small">Bekleyen faz talebi: {signal.pending_phase_index} (güvenlik geçişi tamamlanınca uygulanır)</p>
          )}
        </>
      ) : (
        <p className="muted">Simülasyon çalışmıyor.</p>
      )}
    </Card>
  );
}
