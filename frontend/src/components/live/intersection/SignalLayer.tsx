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
}

interface Head {
  key: string;
  linkIndex: number;
  x: number;
  y: number;
  title: string;
}

const RADIUS = 0.8;
const UPSTREAM_M = 1.8;

/**
 * One light per signal link, placed just upstream of the real stop line
 * (SignalHead.x/y) and spread across the lane when several links share it.
 */
export const SignalLayer = memo(function SignalLayer({ network, t, state }: Props) {
  const heads = useMemo<Head[]>(() => {
    const lanes = new Map(network.edges.flatMap((e) => e.lanes.map((l) => [l.id, l] as const)));
    const tls = network.traffic_lights[0];
    if (!tls) return [];
    const byLane = new Map<string, typeof tls.signals>();
    for (const s of tls.signals) byLane.set(s.from_lane, [...(byLane.get(s.from_lane) ?? []), s]);
    const result: Head[] = [];
    for (const [laneId, signals] of byLane) {
      const lane = lanes.get(laneId);
      const heading = ((lane?.heading_deg ?? 0) * Math.PI) / 180;
      const fx = Math.sin(heading);
      const fy = Math.cos(heading);
      const px = Math.cos(heading);
      const py = -Math.sin(heading);
      const spacing = Math.min(1.4, (lane?.width_m ?? 3.2) / Math.max(signals.length, 1));
      signals.forEach((s, k) => {
        const offset = (k - (signals.length - 1) / 2) * spacing;
        result.push({
          key: `${tls.id}-${s.link_index}`,
          linkIndex: s.link_index,
          x: s.x - fx * UPSTREAM_M + px * offset,
          y: s.y - fy * UPSTREAM_M + py * offset,
          title: `${approachLabel(s.approach)} · ${TURN_LABEL[s.turn] ?? s.turn} · bağlantı ${s.link_index}`,
        });
      });
    }
    return result;
  }, [network]);

  return (
    <g className="signals">
      {heads.map((h) => {
        const color = lightColor(state?.[h.linkIndex]);
        return (
          <circle key={h.key} cx={t.x(h.x)} cy={t.y(h.y)} r={RADIUS} className={`light light--${color}`}>
            <title>{`${h.title}: ${state ? LIGHT_LABEL[color] : "veri yok"}`}</title>
          </circle>
        );
      })}
    </g>
  );
});
