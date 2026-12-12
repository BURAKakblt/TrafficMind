import { memo, useMemo } from "react";
import type { NetworkGeometry } from "../../../types/api";
import type { Transform } from "../../../utils/geometry";
import { approachLabel } from "../../../utils/labels";
import { LIGHT_LABEL, TURN_LABEL, lightColor } from "../../../utils/signal";

interface Props {
  network: NetworkGeometry;
  t: Transform;
  /** Live SUMO state string; null before the first frame (lights shown off). */
  state: string | null;
  /** Metres per screen pixel, so the lights keep a readable on-screen size. */
  mpp: number;
}

interface Head {
  key: string;
  linkIndex: number;
  x: number;
  y: number;
  title: string;
}

/** Target on-screen radius; clamped so lights never leave their lane slot. */
const RADIUS_PX = 6;
const MIN_RADIUS_M = 0.55;
const MAX_RADIUS_M = 1.45;

/**
 * One light per signal link, placed just past the real stop line
 * (SignalHead.x/y) in the junction mouth, where queued vehicles never cover
 * it, and spread across the lane width when several links share the lane.
 */
interface PlacedHead extends Head {
  r: number;
}

export const SignalLayer = memo(function SignalLayer({ network, t, state, mpp }: Props) {
  const wanted = Math.min(MAX_RADIUS_M, Math.max(MIN_RADIUS_M, RADIUS_PX * mpp));
  const heads = useMemo<PlacedHead[]>(() => {
    const lanes = new Map(network.edges.flatMap((e) => e.lanes.map((l) => [l.id, l] as const)));
    const tls = network.traffic_lights[0];
    if (!tls) return [];
    const byLane = new Map<string, typeof tls.signals>();
    for (const s of tls.signals) byLane.set(s.from_lane, [...(byLane.get(s.from_lane) ?? []), s]);
    const result: PlacedHead[] = [];
    for (const [laneId, signals] of byLane) {
      const lane = lanes.get(laneId);
      const heading = ((lane?.heading_deg ?? 0) * Math.PI) / 180;
      const fx = Math.sin(heading);
      const fy = Math.cos(heading);
      const px = Math.cos(heading);
      const py = -Math.sin(heading);
      const slot = (lane?.width_m ?? 3.2) / signals.length;
      const r = Math.min(wanted, slot * 0.46);
      signals.forEach((s, k) => {
        // (px, py) points to the driver's right; links come ordered r, s, l.
        const across = ((signals.length - 1) / 2 - k) * slot;
        const ahead = r + 0.35;
        result.push({
          key: `${tls.id}-${s.link_index}`,
          linkIndex: s.link_index,
          x: s.x + fx * ahead + px * across,
          y: s.y + fy * ahead + py * across,
          r,
          title: `${approachLabel(s.approach)} · ${TURN_LABEL[s.turn] ?? s.turn} · bağlantı ${s.link_index}`,
        });
      });
    }
    return result;
  }, [network, wanted]);

  return (
    <g className="signals">
      {heads.map((h) => {
        const color = lightColor(state?.[h.linkIndex]);
        return (
          <circle key={h.key} data-link-index={h.linkIndex} data-signal-state={state?.[h.linkIndex]}
            cx={t.x(h.x)} cy={t.y(h.y)} r={h.r} className={`light light--${color}`} strokeWidth={h.r * 0.27}>
            <title>{`${h.title}: ${state ? LIGHT_LABEL[color] : "veri yok"}`}</title>
          </circle>
        );
      })}
    </g>
  );
});
