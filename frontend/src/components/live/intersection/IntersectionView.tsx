import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent } from "react";
import { useInterpolatedVehicles } from "../../../hooks/useInterpolatedVehicles";
import type { FrameSample } from "../../../hooks/useLiveSimulation";
import type { NetworkGeometry } from "../../../types/api";
import { cameraBounds, makeTransform, panCamera, zoomCamera, type Camera } from "../../../utils/geometry";
import { APPROACH_LABEL, phaseAxis } from "../../../utils/labels";
import { fmtClock } from "../../../utils/format";
import { Icon } from "../../common/Icon";
import { Segmented } from "../../common/Segmented";
import { NetworkLayer } from "./NetworkLayer";
import { SignalLayer } from "./SignalLayer";
import { VehicleLayer } from "./VehicleLayer";

type Zoom = "center" | "near" | "full" | "custom";

/** Half of the visible height around the junction, in metres. */
const ZOOM_HALF_HEIGHT = { center: 38, near: 65 };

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
  const [zoom, setZoom] = useState<Zoom>("center");
  const [manual, setManual] = useState<Camera | null>(null);
  const [dragging, setDragging] = useState(false);
  const drag = useRef<{ id: number; x: number; y: number; original: Camera; mpp: number } | null>(null);
  const [fullscreen, setFullscreen] = useState(false);
  const [presentation, setPresentation] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const fullscreenButton = useRef<HTMLButtonElement>(null);
  const [stageRef, size] = useElementSize<HTMLDivElement>();
  const t = useMemo(() => makeTransform(network.bounds), [network]);

  const center = network.junctions.find((j) => j.type === "traffic_light") ?? {
    x: (network.bounds.min_x + network.bounds.max_x) / 2,
    y: (network.bounds.min_y + network.bounds.max_y) / 2,
  };
  const aspect = size.width / size.height;
  const fullHeight = Math.max(t.height / 2, t.width / 2 / aspect);
  const centerX = t.x(center.x);
  const centerY = t.y(center.y);
  const camera = manual ?? (zoom === "full"
    ? { x: t.width / 2, y: t.height / 2, halfHeight: fullHeight }
    : { x: centerX, y: centerY, halfHeight: ZOOM_HALF_HEIGHT[zoom === "near" ? "near" : "center"] });
  const { x: vbX, y: vbY, width, height, mpp } = cameraBounds(camera, size);
  const halfW = width / 2;
  const halfH = height / 2;
  const resetView = (preset: Zoom = "center") => {
    setManual(null);
    setZoom(preset);
  };
  function changeZoom(multiplier: number) {
    setManual(zoomCamera(camera, multiplier, fullHeight));
    setZoom("custom");
  }
  function startDrag(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0 || event.pointerType === "touch") return;
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY, original: camera, mpp };
    setDragging(true);
  }
  function moveDrag(event: PointerEvent<HTMLDivElement>) {
    const start = drag.current;
    if (!start || start.id !== event.pointerId) return;
    const dx = event.clientX - start.x;
    const dy = event.clientY - start.y;
    if (Math.hypot(dx, dy) < 2) return;
    setManual(panCamera(start.original, dx, dy, start.mpp, t));
    setZoom("custom");
  }
  function endDrag(event: PointerEvent<HTMLDivElement>) {
    if (drag.current?.id !== event.pointerId) return;
    drag.current = null;
    setDragging(false);
  }

  const vehicles = useInterpolatedVehicles(current, previous, running);
  const frame = current?.frame ?? null;
  const scaleBar = mpp > 0.45 ? 50 : mpp > 0.22 ? 20 : 10;
  const signal = frame?.signal;
  const axis = signal?.kind === "green" ? phaseAxis(signal.phase_name) : null;
  const phase = !signal ? "Sinyal verisi bekleniyor" : axis ? `${axis} yeşili`
    : signal.kind === "yellow" ? "Güvenli geçiş · sarı" : signal.kind === "all_red" ? "Güvenli geçiş · tüm yönler kırmızı" : signal.phase_name;

  // Fullscreen keeps the same component (and its live data) mounted.
  useEffect(() => {
    const onChange = () => {
      const active = document.fullscreenElement === rootRef.current;
      setFullscreen(active);
      if (active) setPresentation(false);
    };
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, []);
  useEffect(() => {
    if (!presentation) return;
    const scroll = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    fullscreenButton.current?.focus();
    function handleKey(event: KeyboardEvent) {
      if (event.key === "Escape") setPresentation(false);
      if (event.key !== "Tab") return;
      const buttons = Array.from(rootRef.current?.querySelectorAll<HTMLButtonElement>("button:not(:disabled)") ?? []);
      const first = buttons[0];
      const last = buttons.at(-1);
      if (event.shiftKey ? document.activeElement === first : document.activeElement === last) {
        event.preventDefault();
        (event.shiftKey ? last : first)?.focus();
      }
    }
    document.addEventListener("keydown", handleKey);
    return () => {
      document.body.style.overflow = scroll;
      document.removeEventListener("keydown", handleKey);
    };
  }, [presentation]);
  const toggleFullscreen = useCallback(() => {
    if (presentation) {
      setPresentation(false);
      return;
    }
    if (document.fullscreenElement === rootRef.current) {
      void document.exitFullscreen();
      return;
    }
    // Keep the viewport-wide presentation available if native fullscreen is blocked.
    setPresentation(true);
    try {
      void rootRef.current?.requestFullscreen?.().catch(() => undefined);
    } catch {
      // The viewport presentation is already active.
    }
  }, [presentation]);

  const expanded = fullscreen || presentation;
  const fontPx = expanded ? 14 : 12;
  return (
    <div className={`intersection${expanded ? " is-fullscreen" : ""}${presentation ? " is-presentation" : ""}`}
      ref={rootRef} role={presentation ? "dialog" : undefined} aria-modal={presentation || undefined}
      aria-label={presentation ? "Tam ekran kavşak" : undefined}>
      <div className="intersection__toolbar">
        <Segmented ariaLabel="Görünüm" options={ZOOM_OPTIONS} value={zoom} onChange={resetView} />
        <div className="intersection__legend" aria-label="Lejant">
          <span className="legend-item"><i className="swatch swatch--car" />Otomobil</span>
          <span className="legend-item"><i className="swatch swatch--bus" />Otobüs</span>
          <span className="legend-item"><i className="swatch swatch--ambulance" />Ambulans</span>
          <span className="legend-item"><i className="swatch swatch--halted" />Duran araç</span>
          <span className="legend-item"><i className="swatch swatch--priority" />Öncelik</span>
        </div>
        <div className="intersection__actions" role="group" aria-label="Kamera">
          <button type="button" className="icon-btn" onClick={() => changeZoom(1.25)} disabled={camera.halfHeight >= fullHeight} aria-label="Uzaklaştır" title="Uzaklaştır"><Icon name="minus" /></button>
          <button type="button" className="icon-btn" onClick={() => changeZoom(0.8)} disabled={camera.halfHeight <= 19} aria-label="Yakınlaştır" title="Yakınlaştır"><Icon name="plus" /></button>
          <button type="button" className="icon-btn" onClick={() => resetView()} aria-label="Görünümü sıfırla" title="Görünümü sıfırla"><Icon name="reset" /></button>
          <button type="button" className="icon-btn" onClick={toggleFullscreen} ref={fullscreenButton}
          aria-label={expanded ? "Tam ekrandan çık" : "Kavşağı tam ekran göster"} title={expanded ? "Tam ekrandan çık (Esc)" : "Tam ekran"}>
          <Icon name={expanded ? "exitFullscreen" : "fullscreen"} />
          </button>
        </div>
      </div>
      <div className={`intersection__stage${dragging ? " is-dragging" : ""}`} ref={stageRef}
        onPointerDown={startDrag} onPointerMove={moveDrag} onPointerUp={endDrag}
        onPointerCancel={endDrag} onLostPointerCapture={endDrag}>
        <div className="intersection__telemetry">
          <span className={`intersection__phase intersection__phase--${signal?.kind ?? "idle"}`}><Icon name="signal" />{phase}</span>
          {frame && <span className="intersection__clock"><Icon name="clock" />{fmtClock(frame.time_s)}</span>}
          {frame?.priority_vehicle && <span className="intersection__priority"><Icon name="ambulance" />Ambulans önceliği</span>}
        </div>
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
            const lx = vertical ? centerX + vector[1] * clear : camera.x + vector[0] * along;
            const ly = vertical ? camera.y + vector[1] * along : centerY - vector[0] * (clear + font * 0.4);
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
        <span className="intersection__scenery-note">Şematik çevre</span>
      </div>
    </div>
  );
}
