import { memo } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { MeanPoint, TimePoint } from "../../hooks/useLiveSimulation";
import type { SimulationFrame } from "../../types/api";
import { fmtClock, fmtNumber } from "../../utils/format";
import { APPROACH_ORDER, approachLabel } from "../../utils/labels";
import { MAX_SERIES_POINTS } from "../../utils/series";
import { Card } from "../common/Card";
import { ChartFrame } from "../common/ChartFrame";
import { COLORS, axisProps, gridProps, legendProps, tooltipProps } from "../common/chartTheme";
import { EmptyState } from "../common/States";

interface Props {
  series: TimePoint[];
  means: MeanPoint[];
  frame: SimulationFrame | null;
}

const timeAxis = {
  ...axisProps,
  dataKey: "t",
  type: "number" as const,
  domain: ["dataMin", "dataMax"] as [string, string],
  tickFormatter: (v: number) => fmtClock(v),
};

const labelTime = (v: unknown) => `t = ${fmtClock(Number(v))}`;
const value = (digits: number) => (v: unknown) => fmtNumber(typeof v === "number" ? v : null, digits);

/** Recharts re-renders are the expensive part: animations off, memoised by data identity. */
export const LiveCharts = memo(function LiveCharts({ series, means, frame }: Props) {
  if (series.length === 0) {
    return (
      <Card title="Canlı performans grafikleri">
        <EmptyState title="Henüz veri yok">
          Grafikler simülasyon başladığında WebSocket ile gelen gerçek verilerle dolar. Sıfırlama veya yeni başlatma önceki verileri temizler.
        </EmptyState>
      </Card>
    );
  }

  const approaches = APPROACH_ORDER.filter((a) => frame?.approaches[a]).map((name) => {
    const a = frame!.approaches[name];
    return {
      name: approachLabel(name),
      vehicles: a.vehicle_count,
      passengers: a.passenger_count,
      queueVehicles: a.queue_vehicles,
      queueLength: a.queue_length_m,
    };
  });

  return (
    <div className="chart-grid">
      <Card title="Birikimli bekleme" subtitle="Toplam araç beklemesi (araç·s) ve insan beklemesi (kişi·s)">
        <ChartFrame>
          <LineChart data={series} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid {...gridProps} />
            <XAxis {...timeAxis} />
            <YAxis {...axisProps} width={52} tickFormatter={value(0)} />
            <Tooltip {...tooltipProps} labelFormatter={labelTime} formatter={value(0)} />
            <Legend {...legendProps} />
            <Line type="monotone" dataKey="vehicleWaiting" name="Araç beklemesi (araç·s)" stroke={COLORS.vehicle} dot={false} strokeWidth={2} isAnimationActive={false} />
            <Line type="monotone" dataKey="personWaiting" name="İnsan beklemesi (kişi·s)" stroke={COLORS.person} dot={false} strokeWidth={2} isAnimationActive={false} />
          </LineChart>
        </ChartFrame>
      </Card>

      <Card title="Ortalama bekleme" subtitle="B07 raporundan: araç başına ve kişi başına ortalama (s)">
        {means.length === 0 ? (
          <EmptyState title="Rapor bekleniyor" />
        ) : (
          <ChartFrame>
            <LineChart data={means} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
              <CartesianGrid {...gridProps} />
              <XAxis {...timeAxis} />
              <YAxis {...axisProps} width={44} tickFormatter={value(0)} />
              <Tooltip {...tooltipProps} labelFormatter={labelTime} formatter={value(2)} />
              <Legend {...legendProps} />
              <Line type="monotone" dataKey="meanVehicleWaiting" name="Araç (s/araç)" stroke={COLORS.vehicle} dot={false} strokeWidth={2} isAnimationActive={false} connectNulls={false} />
              <Line type="monotone" dataKey="meanPersonWaiting" name="İnsan (s/kişi)" stroke={COLORS.person} dot={false} strokeWidth={2} isAnimationActive={false} connectNulls={false} />
            </LineChart>
          </ChartFrame>
        )}
      </Card>

      <Card title="Anlık bekleyenler" subtitle="Duran araç ve içlerindeki insan sayısı">
        <ChartFrame>
          <AreaChart data={series} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid {...gridProps} />
            <XAxis {...timeAxis} />
            <YAxis {...axisProps} width={40} allowDecimals={false} />
            <Tooltip {...tooltipProps} labelFormatter={labelTime} formatter={value(0)} />
            <Legend {...legendProps} />
            <Area type="stepAfter" dataKey="haltedPassengers" name="Bekleyen insan" stroke={COLORS.person} fill={COLORS.person} fillOpacity={0.15} isAnimationActive={false} />
            <Area type="stepAfter" dataKey="haltedVehicles" name="Duran araç" stroke={COLORS.vehicle} fill={COLORS.vehicle} fillOpacity={0.2} isAnimationActive={false} />
          </AreaChart>
        </ChartFrame>
      </Card>

      <Card title="Kavşaktan geçişler" subtitle="Birikimli geçen araç ve yolcu">
        <ChartFrame>
          <LineChart data={series} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid {...gridProps} />
            <XAxis {...timeAxis} />
            <YAxis {...axisProps} width={44} allowDecimals={false} />
            <Tooltip {...tooltipProps} labelFormatter={labelTime} formatter={value(0)} />
            <Legend {...legendProps} />
            <Line type="monotone" dataKey="crossedVehicles" name="Geçen araç" stroke={COLORS.vehicle} dot={false} strokeWidth={2} isAnimationActive={false} />
            <Line type="monotone" dataKey="crossedPassengers" name="Geçen yolcu" stroke={COLORS.person} dot={false} strokeWidth={2} isAnimationActive={false} />
          </LineChart>
        </ChartFrame>
      </Card>

      <Card title="Yönlere göre araç ve yolcu" subtitle="Giriş yollarında şu an bulunan">
        <ChartFrame>
          <BarChart data={approaches} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid {...gridProps} />
            <XAxis {...axisProps} dataKey="name" />
            <YAxis {...axisProps} width={40} allowDecimals={false} />
            <Tooltip {...tooltipProps} cursor={{ fill: "rgba(79,143,247,0.08)" }} />
            <Legend {...legendProps} />
            <Bar dataKey="vehicles" name="Araç" fill={COLORS.vehicle} radius={[3, 3, 0, 0]} isAnimationActive={false} />
            <Bar dataKey="passengers" name="Yolcu" fill={COLORS.person} radius={[3, 3, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </ChartFrame>
      </Card>

      <Card title="Yönlere göre kuyruk" subtitle="Durma çizgisinden en arkadaki bekleyen araca (m) ve kuyruktaki araç">
        <ChartFrame>
          <BarChart data={approaches} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid {...gridProps} />
            <XAxis {...axisProps} dataKey="name" />
            <YAxis {...axisProps} yAxisId="m" width={40} />
            <YAxis {...axisProps} yAxisId="n" orientation="right" width={30} allowDecimals={false} />
            <Tooltip {...tooltipProps} cursor={{ fill: "rgba(245,184,61,0.08)" }} formatter={value(1)} />
            <Legend {...legendProps} />
            <Bar yAxisId="m" dataKey="queueLength" name="Kuyruk uzunluğu (m)" fill={COLORS.queue} radius={[3, 3, 0, 0]} isAnimationActive={false} />
            <Bar yAxisId="n" dataKey="queueVehicles" name="Kuyruktaki araç" fill={COLORS.neutral} radius={[3, 3, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </ChartFrame>
      </Card>

      <Card title="Ambulans öncelik durumu" subtitle="Ağdaki ambulans sayısı ve öncelik talebinin aktif olduğu anlar" className="chart-wide">
        <ChartFrame height={170}>
          <AreaChart data={series} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid {...gridProps} />
            <XAxis {...timeAxis} />
            <YAxis {...axisProps} width={40} allowDecimals={false} />
            <Tooltip {...tooltipProps} labelFormatter={labelTime}
              formatter={(v: unknown, name: unknown) => (name === "Öncelik aktif" ? (v ? "evet" : "hayır") : String(v))} />
            <Legend {...legendProps} />
            <Area type="stepAfter" dataKey="priorityActive" name="Öncelik aktif" stroke={COLORS.person} fill={COLORS.person} fillOpacity={0.25} isAnimationActive={false} />
            <Area type="stepAfter" dataKey="ambulances" name="Ağdaki ambulans" stroke={COLORS.ambulance} fill="none" strokeWidth={2} isAnimationActive={false} />
          </AreaChart>
        </ChartFrame>
      </Card>
      <p className="muted small chart-note">
        Bellek sınırı: her seri en fazla {MAX_SERIES_POINTS} nokta tutar; dolduğunda eski yarı seyreltilir, koşunun tamamı daha kaba çözünürlükte görünür kalır.
      </p>
    </div>
  );
});
