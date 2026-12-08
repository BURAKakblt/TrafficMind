import { useMemo } from "react";
import type { NetworkGeometry, SignalFrame } from "../../types/api";
import { fmtNumber } from "../../utils/format";
import { APPROACH_ORDER, CONTROL_MODE_LABEL, approachLabel, phaseAxis } from "../../utils/labels";
import { LIGHT_LABEL, TURN_ARROW, TURN_LABEL, lightColor } from "../../utils/signal";
import { Card } from "../common/Card";
import { Icon } from "../common/Icon";

interface Props {
  signal: SignalFrame | null;
  network: NetworkGeometry | null;
}

const TURN_ORDER = ["l", "s", "r", "t"];

function transitionText(kind: string): { text: string; tone: string } {
  if (kind === "yellow") return { text: "Güvenli geçiş: sarı ışık", tone: "yellow" };
  if (kind === "all_red") return { text: "Güvenli geçiş: tüm yönler kırmızı", tone: "red" };
  return { text: "Geçiş yok · yeşil faz sürüyor", tone: "green" };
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
    for (const list of byApproach.values()) list.sort((a, b) => TURN_ORDER.indexOf(a.turn) - TURN_ORDER.indexOf(b.turn));
    return byApproach;
  }, [network]);

  const axis = signal ? phaseAxis(signal.phase_name) : null;
  const transition = signal ? transitionText(signal.kind) : null;
  return (
    <Card title={<><Icon name="signal" /> Trafik ışığı</>} subtitle={signal ? CONTROL_MODE_LABEL[signal.mode] ?? signal.mode : undefined} className="status-card">
      {signal ? (
        <>
          <div className="signal-summary">
            <div>
              <div className="kv-label">Aktif faz</div>
              <div className="signal-axis">{axis ? `${axis} yeşili` : "Ara faz"}</div>
            </div>
            <div>
              <div className="kv-label">Geçen süre</div>
              <div className="signal-time">
                {fmtNumber(signal.elapsed_s, 0)} s{signal.duration_s !== null && <span className="muted"> / {fmtNumber(signal.duration_s, 0)} s</span>}
              </div>
            </div>
            <span className={`signal-kind signal-kind--${transition!.tone}`}>{transition!.text}</span>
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
                        title={`${approachLabel(name)} · ${TURN_LABEL[s.turn] ?? s.turn}: ${LIGHT_LABEL[color]}`}
                        aria-label={`${approachLabel(name)} ${TURN_LABEL[s.turn] ?? s.turn}: ${LIGHT_LABEL[color]}`}>
                        {TURN_ARROW[s.turn] ?? s.turn}
                      </span>
                    );
                  })}
                </span>
              </div>
            ))}
          </div>
          {signal.pending_phase_index !== null && (
            <p className="muted small">Bekleyen faz talebi var; güvenli geçiş tamamlanınca uygulanacak.</p>
          )}
        </>
      ) : (
        <p className="status-empty">Simülasyon çalışmıyor; ışık durumu koşu başlayınca görünür.</p>
      )}
    </Card>
  );
}
