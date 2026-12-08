import type { DrawnVehicle } from "../../../hooks/useInterpolatedVehicles";
import { fmtNumber } from "../../../utils/format";
import type { Transform } from "../../../utils/geometry";
import { approachLabel, VEHICLE_TYPE_LABEL } from "../../../utils/labels";

/**
 * Lengths from the vTypes (simulation/routes/basic_intersection.rou.xml and
 * simulation/scenarios/generator.py); widths are SUMO's vClass defaults.
 */
export const VEHICLE_SIZE: Record<string, { length: number; width: number }> = {
  car: { length: 4.5, width: 1.8 },
  bus: { length: 12.0, width: 2.5 },
  ambulance: { length: 5.5, width: 2.16 },
};
const FALLBACK_SIZE = { length: 4.5, width: 1.8 };

interface Props {
  vehicles: DrawnVehicle[];
  t: Transform;
  priorityVehicle: string | null;
  /** Metres per screen pixel (only the ambulance marker keeps a minimum on-screen size). */
  mpp: number;
}

/**
 * SUMO reports the front bumper position, so each shape is drawn pointing up
 * (screen −y) with its front at the origin and extends backwards (+y), then
 * rotated by the SUMO heading (0° north, clockwise = SVG rotate direction).
 */
export function VehicleLayer({ vehicles, t, priorityVehicle, mpp }: Props) {
  return (
    <g className="vehicles">
      {vehicles.map(({ vehicle: v, x, y, heading }) => {
        const size = VEHICLE_SIZE[v.type] ?? FALLBACK_SIZE;
        const isAmbulance = v.vehicle_class === "emergency" || v.type === "ambulance";
        const halted = v.speed_mps < 0.1;
        const kind = isAmbulance ? "ambulance" : v.type === "bus" ? "bus" : v.type === "car" ? "car" : "other";
        return (
          <g
            key={v.id}
            transform={`translate(${t.x(x).toFixed(2)} ${t.y(y).toFixed(2)}) rotate(${heading.toFixed(1)})`}
            className={`veh veh--${kind} ${halted ? "is-halted" : ""}`}
          >
            <title>
              {`${VEHICLE_TYPE_LABEL[v.type] ?? v.type} ${v.id}\n` +
                `Hız: ${fmtNumber(v.speed_mps * 3.6, 0)} km/sa · Yolcu: ${v.passengers}\n` +
                `Birikimli bekleme: ${fmtNumber(v.accumulated_waiting_s, 0)} s · Geliş: ${approachLabel(v.approach)}`}
            </title>
            {isAmbulance && (
              <circle
                cx={0}
                cy={size.length / 2}
                r={Math.max(size.length * 0.95, 11 * mpp)}
                className={`veh__halo ${v.id === priorityVehicle ? "is-priority" : ""}`}
                strokeWidth={(v.id === priorityVehicle ? 2.5 : 1.5) * mpp}
                strokeDasharray={v.id === priorityVehicle ? undefined : `${4 * mpp} ${3 * mpp}`}
              />
            )}
            {/* Bodies keep their real size so queued vehicles never appear to overlap. */}
            <rect
              x={-size.width / 2}
              y={0}
              width={size.width}
              height={size.length}
              rx={kind === "bus" ? 0.5 : 0.7}
              className="veh__body"
            />
            {/* Front: windshield and headlights; rear: dark tail band. */}
            <rect x={-size.width / 2 + 0.3} y={0.75} width={size.width - 0.6} height={0.75} rx={0.2} className="veh__glass" />
            <rect x={-size.width / 2 + 0.15} y={0.05} width={0.45} height={0.3} rx={0.1} className="veh__lamp" />
            <rect x={size.width / 2 - 0.6} y={0.05} width={0.45} height={0.3} rx={0.1} className="veh__lamp" />
            <rect x={-size.width / 2 + 0.15} y={size.length - 0.45} width={size.width - 0.3} height={0.3} rx={0.1} className="veh__tail" />
            {isAmbulance && (
              <path
                d={`M0 ${size.length / 2 - 1.0} V${size.length / 2 + 1.2} M-0.85 ${size.length / 2 + 0.1} H0.85`}
                className="veh__cross"
              />
            )}
          </g>
        );
      })}
    </g>
  );
}
