import { useMemo, useState } from "react";
import { useInterpolatedVehicles } from "../../../hooks/useInterpolatedVehicles";
import type { FrameSample } from "../../../hooks/useLiveSimulation";
import type { NetworkGeometry } from "../../../types/api";
import { makeTransform } from "../../../utils/geometry";
import { APPROACH_LABEL } from "../../../utils/labels";
import { Segmented } from "../../common/Segmented";
import { NetworkLayer } from "./NetworkLayer";
import { SignalLayer } from "./SignalLayer";
import { VehicleLayer } from "./VehicleLayer";

type Zoom = "center" | "near" | "full";

/** Half-width of the visible square around the junction, in metres. */
const ZOOM_RADIUS: Record<Exclude<Zoom, "full">, number> = { center: 60, near: 130 };

const ZOOM_OPTIONS: { value: Zoom; label: string }[] = [
  { value: "center", label: "Kavşak" },
  { value: "near", label: "Yaklaşımlar" },
  { value: "full", label: "Tüm ağ" },
];

/** Screen direction of each approach from the junction centre (north is up). */
const APPROACH_VECTOR: Record<string, [number, number]> = {
  north: [0, -1],
  south: [0, 1],
  east: [1, 0],
  west: [-1, 0],
};

interface Props {
  network: NetworkGeometry;
  current: FrameSample | null;
  previous: FrameSample | null;
  running: boolean;
}

export function IntersectionView({ network, current, previous, running }: Props) {
  const [zoom, setZoom] = useState<Zoom>("near");
  const t = useMemo(() => makeTransform(network.bounds), [network]);
  const center = network.junctions.find((j) => j.type === "traffic_light") ?? {
    x: (network.bounds.min_x + network.bounds.max_x) / 2,
    y: (network.bounds.min_y + network.bounds.max_y) / 2,
  };
  const cx = t.x(center.x);
  const cy = t.y(center.y);
  const radius = zoom === "full" ? Math.max(t.width, t.height) / 2 : ZOOM_RADIUS[zoom];
  const viewBox = zoom === "full" ? `0 0 ${t.width} ${t.height}` : `${cx - radius} ${cy - radius} ${radius * 2} ${radius * 2}`;
  // Keep text and markers readable at every zoom level.
  const unit = radius / 100;

  const vehicles = useInterpolatedVehicles(current, previous, running);
  const frame = current?.frame ?? null;
  const scaleBar = zoom === "full" ? 50 : zoom === "near" ? 20 : 10;
  const vbX = zoom === "full" ? 0 : cx - radius;
  const vbY = zoom === "full" ? 0 : cy - radius;
  const size = radius * 2;

  return (
    <div className="intersection">
      <div className="intersection__toolbar">
        <Segmented ariaLabel="Görünüm" options={ZOOM_OPTIONS} value={zoom} onChange={setZoom} />
        <div className="intersection__legend">
          <span className="legend-item"><i className="swatch swatch--car" />Otomobil</span>
          <span className="legend-item"><i className="swatch swatch--bus" />Otobüs</span>
          <span className="legend-item"><i className="swatch swatch--ambulance" />Ambulans</span>
          <span className="legend-item"><i className="swatch swatch--halted" />Duran araç</span>
        </div>
      </div>
      <svg
        className="intersection__svg"
        viewBox={viewBox}
        preserveAspectRatio="xMidYMid meet"
        role="img"
        aria-label="SUMO kavşak ağı ve canlı araç konumları"
      >
        <rect x={vbX} y={vbY} width={size} height={size} className="intersection__bg" />
        <NetworkLayer network={network} t={t} />
        <SignalLayer network={network} t={t} state={frame?.signal.state ?? null} />
        <VehicleLayer vehicles={vehicles} t={t} priorityVehicle={frame?.priority_vehicle ?? null} />

        {Object.keys(network.approaches).map((name) => {
          const vector = APPROACH_VECTOR[name];
          if (!vector) return null;
          const distance = radius * 0.86;
          // Labels sit beside the road on the side of its incoming lanes
          // (right-hand traffic: north_in lies west of the centre line,
          // east_in north of it, …) and are anchored away from the road.
          const gap = 9 * unit;
          const vertical = vector[0] === 0;
          const lx = cx + vector[0] * distance + (vertical ? vector[1] * gap : 0);
          const ly = cy + vector[1] * distance + (vertical ? 0 : -vector[0] * gap * 1.2);
          const anchor = vertical ? (vector[1] < 0 ? "end" : "start") : "middle";
          return (
            <text key={name} x={lx} y={ly} className="intersection__label" fontSize={4.2 * unit} textAnchor={anchor} dominantBaseline="middle">
              {(APPROACH_LABEL[name] ?? name).toLocaleUpperCase("tr-TR")}
            </text>
          );
        })}

        <g transform={`translate(${vbX + 6 * unit} ${vbY + size - 8 * unit})`} className="intersection__scale">
          <line x1={0} y1={0} x2={scaleBar} y2={0} strokeWidth={0.6 * unit} />
          <line x1={0} y1={-1.5 * unit} x2={0} y2={1.5 * unit} strokeWidth={0.6 * unit} />
          <line x1={scaleBar} y1={-1.5 * unit} x2={scaleBar} y2={1.5 * unit} strokeWidth={0.6 * unit} />
          <text x={scaleBar / 2} y={-2.5 * unit} fontSize={3.4 * unit} textAnchor="middle">{`${scaleBar} m`}</text>
        </g>
        <g transform={`translate(${vbX + size - 9 * unit} ${vbY + 10 * unit})`} className="intersection__compass">
          <path d={`M0 ${-5 * unit} L${2.4 * unit} ${2 * unit} L0 ${0.6 * unit} L${-2.4 * unit} ${2 * unit} Z`} />
          <text y={-7 * unit} fontSize={3.4 * unit} textAnchor="middle">K</text>
        </g>
      </svg>
      {!frame && <div className="intersection__overlay">Simülasyon başlatıldığında araçlar burada gerçek konumlarıyla görünür.</div>}
    </div>
  );
}
