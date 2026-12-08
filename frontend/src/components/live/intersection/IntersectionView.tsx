import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useInterpolatedVehicles } from "../../../hooks/useInterpolatedVehicles";
import type { FrameSample } from "../../../hooks/useLiveSimulation";
import type { NetworkGeometry } from "../../../types/api";
import { makeTransform } from "../../../utils/geometry";
import { APPROACH_LABEL } from "../../../utils/labels";
import { Icon } from "../../common/Icon";
import { Segmented } from "../../common/Segmented";
import { NetworkLayer } from "./NetworkLayer";
import { SignalLayer } from "./SignalLayer";
import { VehicleLayer } from "./VehicleLayer";

type Zoom = "center" | "near" | "full";

/** Half of the visible height around the junction, in metres. */
const ZOOM_HALF_HEIGHT: Record<Exclude<Zoom, "full">, number> = { center: 34, near: 72 };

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

/** Container size in CSS pixels (drives a viewBox that fills the box without letterboxing). */
function useElementSize<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [size, setSize] = useState({ width: 800, height: 600 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (width > 0 && height > 0) setSize({ width, height });
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return [ref, size] as const;
}

export function IntersectionView({ network, current, previous, running }: Props) {
  const [zoom, setZoom] = useState<Zoom>("near");
  const [fullscreen, setFullscreen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const [stageRef, size] = useElementSize<HTMLDivElement>();
  const t = useMemo(() => makeTransform(network.bounds), [network]);

  const center = network.junctions.find((j) => j.type === "traffic_light") ?? {
    x: (network.bounds.min_x + network.bounds.max_x) / 2,
    y: (network.bounds.min_y + network.bounds.max_y) / 2,
  };
  const cx = zoom === "full" ? t.width / 2 : t.x(center.x);
  const cy = zoom === "full" ? t.height / 2 : t.y(center.y);
  const aspect = size.width / size.height;
  // The view always fills the container; "full" fits the whole network.
  const halfH = zoom === "full" ? Math.max(t.height / 2, t.width / 2 / aspect) : ZOOM_HALF_HEIGHT[zoom];
  const halfW = halfH * aspect;
  const vbX = cx - halfW;
  const vbY = cy - halfH;
  /** Metres per CSS pixel: keeps text and markers a constant on-screen size. */
  const mpp = (halfH * 2) / size.height;

  const vehicles = useInterpolatedVehicles(current, previous, running);
  const frame = current?.frame ?? null;
  const scaleBar = zoom === "full" ? 50 : zoom === "near" ? 20 : 10;

  // Fullscreen keeps the same component (and its live data) mounted.
  useEffect(() => {
    const onChange = () => setFullscreen(document.fullscreenElement === rootRef.current);
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, []);
  const [fullscreenError, setFullscreenError] = useState(false);
  const toggleFullscreen = useCallback(() => {
    setFullscreenError(false);
    let request: Promise<void> | undefined;
    try {
      request = document.fullscreenElement
        ? document.exitFullscreen()
        : rootRef.current?.requestFullscreen?.();
    } catch {
      request = undefined;
    }
    // Unsupported or refused (permissions, embedded frames): say so instead of failing silently.
    if (!request) setFullscreenError(true);
    else request.catch(() => setFullscreenError(true));
  }, []);

  const fontPx = fullscreen ? 14 : 12;
  return (
    <div className={`intersection ${fullscreen ? "is-fullscreen" : ""}`} ref={rootRef}>
      <div className="intersection__toolbar">
        <Segmented ariaLabel="Görünüm" options={ZOOM_OPTIONS} value={zoom} onChange={setZoom} />
        <div className="intersection__legend" aria-label="Lejant">
          <span className="legend-item"><i className="swatch swatch--car" />Otomobil</span>
          <span className="legend-item"><i className="swatch swatch--bus" />Otobüs</span>
          <span className="legend-item"><i className="swatch swatch--ambulance" />Ambulans</span>
          <span className="legend-item"><i className="swatch swatch--halted" />Duran araç</span>
          <span className="legend-item"><i className="swatch swatch--priority" />Öncelik</span>
        </div>
        <button type="button" className="icon-btn" onClick={toggleFullscreen}
          aria-label={fullscreen ? "Tam ekrandan çık" : "Kavşağı tam ekran göster"} title={fullscreen ? "Tam ekrandan çık (Esc)" : "Tam ekran"}>
          <Icon name={fullscreen ? "exitFullscreen" : "fullscreen"} />
        </button>
      </div>
      {fullscreenError && <div className="alert alert--warn" role="status">Tarayıcı tam ekran görünümüne izin vermedi.</div>}
      <div className="intersection__stage" ref={stageRef}>
        <svg
          className="intersection__svg"
          viewBox={`${vbX} ${vbY} ${halfW * 2} ${halfH * 2}`}
          preserveAspectRatio="xMidYMid meet"
          role="img"
          aria-label="SUMO kavşak ağı ve canlı araç konumları"
        >
          <rect x={vbX} y={vbY} width={halfW * 2} height={halfH * 2} className="intersection__bg" />
          <NetworkLayer network={network} t={t} showArrows={mpp < 0.3} />
          <SignalLayer network={network} t={t} state={frame?.signal.state ?? null} mpp={mpp} />
          <VehicleLayer vehicles={vehicles} t={t} priorityVehicle={frame?.priority_vehicle ?? null} mpp={mpp} />

          {Object.keys(network.approaches).map((name) => {
            const vector = APPROACH_VECTOR[name];
            if (!vector) return null;
            const font = fontPx * mpp;
            // Beside the road on the incoming side (right-hand traffic:
            // north_in is west of the centre line, east_in north of it, …),
            // clear of the outer lane edge (~10 m from the centre line).
            const clear = 11 + 10 * mpp;
            const along = Math.min(halfH, halfW) - 4 * font;
            const vertical = vector[0] === 0;
            const lx = vertical ? cx + vector[1] * clear : cx + vector[0] * along;
            const ly = vertical ? cy + vector[1] * along : cy - vector[0] * (clear + font * 0.4);
            const anchor = vertical ? (vector[1] < 0 ? "end" : "start") : "middle";
            return (
              <text key={name} x={lx} y={ly} className="intersection__label" fontSize={font}
                textAnchor={anchor} dominantBaseline="middle">
                {(APPROACH_LABEL[name] ?? name).toLocaleUpperCase("tr-TR")}
              </text>
            );
          })}

          <g transform={`translate(${vbX + 16 * mpp} ${vbY + halfH * 2 - 18 * mpp})`} className="intersection__scale">
            <line x1={0} y1={0} x2={scaleBar} y2={0} strokeWidth={1.5 * mpp} />
            <line x1={0} y1={-4 * mpp} x2={0} y2={4 * mpp} strokeWidth={1.5 * mpp} />
            <line x1={scaleBar} y1={-4 * mpp} x2={scaleBar} y2={4 * mpp} strokeWidth={1.5 * mpp} />
            <text x={scaleBar / 2} y={-7 * mpp} fontSize={11 * mpp} textAnchor="middle">{`${scaleBar} m`}</text>
          </g>
          <g transform={`translate(${vbX + halfW * 2 - 22 * mpp} ${vbY + 30 * mpp})`} className="intersection__compass">
            <path d={`M0 ${-11 * mpp} L${6 * mpp} ${5 * mpp} L0 ${1.5 * mpp} L${-6 * mpp} ${5 * mpp} Z`} />
            <text y={-15 * mpp} fontSize={11 * mpp} textAnchor="middle">K</text>
          </g>
        </svg>
        {!frame && <div className="intersection__overlay">Simülasyon başlatıldığında araçlar gerçek konumlarıyla burada görünür.</div>}
      </div>
    </div>
  );
}
