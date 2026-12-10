import { memo, useMemo } from "react";
import type { NetworkGeometry } from "../../../types/api";
import { toPath, type Transform } from "../../../utils/geometry";

interface Props {
  network: NetworkGeometry;
  t: Transform;
  /** Lane arrows are only drawn when they are large enough to read. */
  showArrows: boolean;
}

/** Arrow distance upstream of the stop line (m). */
const ARROW_OFFSET_M = 9;

/**
 * Pavement arrow in local coordinates: drawn pointing "up" (−y = direction of
 * travel), about 4.4 m long, then rotated by the lane heading.  The turns come
 * from the real signal links of that lane (SignalHead.turn).
 */
function arrowPath(turns: Set<string>): string {
  const parts = ["M0 2.2 V0"];
  if (turns.has("s")) parts.push("M0 0 V-2.2 M-0.7 -1.3 L0 -2.2 L0.7 -1.3");
  if (turns.has("r")) parts.push("M0 0.4 Q0 -0.7 1.2 -0.7 M0.7 -1.3 L1.4 -0.7 L0.7 -0.1");
  if (turns.has("l")) parts.push("M0 0.4 Q0 -0.7 -1.2 -0.7 M-0.7 -1.3 L-1.4 -0.7 L-0.7 -0.1");
  return parts.join(" ");
}

/**
 * Static roads from GET /api/network: every lane is stroked with its real
 * width along its real shape.  A slightly wider dark under-stroke per edge
 * plus lanes drawn 0.16 m narrower leaves thin gaps that read as lane lines.
 */
export const NetworkLayer = memo(function NetworkLayer({ network, t, showArrows }: Props) {
  const center = network.junctions.find((j) => j.type === "traffic_light");
  const turnsByLane = useMemo(() => {
    const map = new Map<string, Set<string>>();
    for (const s of network.traffic_lights[0]?.signals ?? []) {
      map.set(s.from_lane, (map.get(s.from_lane) ?? new Set()).add(s.turn));
    }
    return map;
  }, [network]);
  return (
    <g className="net">
      {center && (
        <g transform={`translate(${t.x(center.x)} ${t.y(center.y)})`} className="net__scenery" aria-hidden="true">
          {[[1, 1], [-1, 1], [-1, -1], [1, -1]].map(([x, y], index) => (
            <g key={index} transform={`scale(${x} ${y})`}>
              <rect x={12.7} y={12.7} width={42} height={29} rx={4} className="scenery__plot" />
              <path d="M15 35V17h36" className="scenery__walk" />
              {index % 2 === 0 ? (
                <>
                  <rect x={23} y={20} width={18} height={11} rx={1.2} className="scenery__roof" />
                  <path d="M25 23h14M25 25h8" className="scenery__roof-detail" />
                  <rect x={43} y={26} width={7} height={7} rx={1} className="scenery__roof" />
                </>
              ) : <path d="M23 26h16v12H23z" className="scenery__garden" />}
              {[[18, 20], [18, 27], [18, 34], [27, 35], [44, 19], [49, 37]].map(([tx, ty]) => (
                <g key={tx + "," + ty}>
                  <circle cx={tx + 0.45} cy={ty + 0.55} r={1.65} className="scenery__tree-shadow" />
                  <circle cx={tx} cy={ty} r={1.55} className="scenery__tree" />
                </g>
              ))}
            </g>
          ))}
        </g>
      )}
      {network.junctions
        .filter((j) => j.shape.length > 2)
        .map((j) => (
          <path key={j.id} d={toPath(j.shape, t, true)} className={j.type === "traffic_light" ? "net__junction net__junction--tls" : "net__junction"} />
        ))}

      {network.edges.flatMap((edge) => edge.lanes.map((lane) => (
        <path key={`curb-${lane.id}`} d={toPath(lane.shape, t)} className="net__curb" strokeWidth={lane.width_m + 1.55} />
      )))}
      {network.edges.map((edge) =>
        edge.lanes.map((lane) => (
          <path
            key={`under-${lane.id}`}
            d={toPath(lane.shape, t)}
            className="net__lane-under"
            strokeWidth={lane.width_m + 0.3}
          />
        )),
      )}
      {network.edges.map((edge) =>
        edge.lanes.map((lane) => (
          <path
            key={lane.id}
            d={toPath(lane.shape, t)}
            className={`net__lane net__lane--${edge.role}`}
            strokeWidth={lane.width_m - 0.16}
          >
            <title>{`${lane.id} · ${lane.width_m} m · ${lane.length_m} m`}</title>
          </path>
        )),
      )}

      {/* Turning paths inside the junction (internal lanes). */}
      {network.internal_lanes.map((lane) => (
        <path key={lane.id} d={toPath(lane.shape, t)} className="net__internal" />
      ))}

      {/* Stop lines: across the end of each approach lane. */}
      {network.edges
        .filter((e) => e.role === "approach")
        .flatMap((edge) =>
          edge.lanes.map((lane) => {
            const [x, y] = lane.shape[lane.shape.length - 1];
            const rad = (lane.heading_deg * Math.PI) / 180;
            // Perpendicular to the travel direction, in SUMO coordinates.
            const px = Math.cos(rad) * (lane.width_m / 2);
            const py = -Math.sin(rad) * (lane.width_m / 2);
            return (
              <line
                key={`stop-${lane.id}`}
                x1={t.x(x - px)}
                y1={t.y(y - py)}
                x2={t.x(x + px)}
                y2={t.y(y + py)}
                className="net__stopline"
              />
            );
          }),
        )}

      {showArrows &&
        network.edges
          .filter((e) => e.role === "approach")
          .flatMap((edge) =>
            edge.lanes.map((lane) => {
              const turns = turnsByLane.get(lane.id);
              if (!turns || lane.shape.length < 2) return null;
              const [x, y] = lane.shape[lane.shape.length - 1];
              const rad = (lane.heading_deg * Math.PI) / 180;
              const ax = x - Math.sin(rad) * ARROW_OFFSET_M;
              const ay = y - Math.cos(rad) * ARROW_OFFSET_M;
              return (
                <path
                  key={`arrow-${lane.id}`}
                  d={arrowPath(turns)}
                  transform={`translate(${t.x(ax).toFixed(2)} ${t.y(ay).toFixed(2)}) rotate(${lane.heading_deg})`}
                  className="net__arrow"
                />
              );
            }),
          )}

    </g>
  );
});
