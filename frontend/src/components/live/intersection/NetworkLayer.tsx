import { memo } from "react";
import type { NetworkGeometry } from "../../../types/api";
import { toPath, type Transform } from "../../../utils/geometry";

interface Props {
  network: NetworkGeometry;
  t: Transform;
}

/**
 * Static roads from GET /api/network: every lane is stroked with its real
 * width along its real shape.  A slightly wider dark under-stroke per edge
 * plus lanes drawn 0.16 m narrower leaves thin gaps that read as lane lines.
 */
export const NetworkLayer = memo(function NetworkLayer({ network, t }: Props) {
  const center = network.junctions.find((j) => j.type === "traffic_light");
  return (
    <g className="net">
      {network.junctions
        .filter((j) => j.shape.length > 2)
        .map((j) => (
          <path key={j.id} d={toPath(j.shape, t, true)} className={j.type === "traffic_light" ? "net__junction net__junction--tls" : "net__junction"} />
        ))}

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

      {center && <circle cx={t.x(center.x)} cy={t.y(center.y)} r={0.9} className="net__center" />}
    </g>
  );
});
