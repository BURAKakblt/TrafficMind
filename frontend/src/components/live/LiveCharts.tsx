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
import { ChartCard } from "../common/ChartCard";
import { COLORS, axisLabel, axisProps, gridProps, legendProps, tooltipProps } from "../common/chartTheme";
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

const MARGIN = { top: 8, right: 8, bottom: 0, left: 4 };
const labelTime = (v: unknown) => `Simülasyon saati ${fmtClock(Number(v))}`;
const num = (v: unknown, digits: number) => fmtNumber(typeof v === "number" ? v : null, digits);
const withUnit = (digits: number, unit: string) => (v: unknown) => `${num(v, digits)} ${unit}`;

/** Recharts re-renders are the expensive part: animations off, memoised by data identity. */
export const LiveCharts = memo(function LiveCharts({ series, means, frame }: Props) {
  if (series.length === 0) {
    return (
      <Card title="Canlı performans grafikleri">
        <EmptyState title="Henüz veri yok">
          Grafikler simülasyon başladığında canlı akıştan gelen gerçek verilerle dolar. Sıfırlama veya yeni başlatma önceki verileri temizler.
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
    <section className="chart-grid" aria-label="Canlı performans grafikleri">
      <ChartCard
        className="chart-span-3"
        title="Ortalama bekleme süresi"
        subtitle="Araç başına ve kişi başına birikimli ortalama (s) · 2 sn'de bir güncellenir"
        height={240}
        chart={() =>
          means.length === 0 ? (
            <LineChart data={[]} />
          ) : (
            <LineChart data={means} margin={MARGIN}>
              <CartesianGrid {...gridProps} />
              <XAxis {...timeAxis} />
              <YAxis {...axisProps} width={52} tickFormatter={(v) => num(v, 0)} label={axisLabel("saniye")} />
              <Tooltip {...tooltipProps} labelFormatter={labelTime} formatter={withUnit(2, "s")} />
              <Legend {...legendProps} />
              <Line type="monotone" dataKey="meanPersonWaiting" name="İnsan (s/kişi)" stroke={COLORS.person} dot={false} strokeWidth={2.5} isAnimationActive={false} connectNulls={false} />
              <Line type="monotone" dataKey="meanVehicleWaiting" name="Araç (s/araç)" stroke={COLORS.vehicle} dot={false} strokeWidth={2} isAnimationActive={false} connectNulls={false} />
            </LineChart>
          )
        }
      />

      <ChartCard
        className="chart-span-3"
        title="Kavşaktan geçişler"
        subtitle="Birikimli geçen araç (sol eksen) ve yolcu (sağ eksen)"
        height={240}
        chart={() => (
          <LineChart data={series} margin={MARGIN}>
            <CartesianGrid {...gridProps} />
            <XAxis {...timeAxis} />
            <YAxis {...axisProps} yAxisId="v" width={52} allowDecimals={false} label={axisLabel("araç")} />
            <YAxis {...axisProps} yAxisId="p" orientation="right" width={52} allowDecimals={false} label={axisLabel("kişi", "right")} />
            <Tooltip {...tooltipProps} labelFormatter={labelTime} formatter={(v: unknown) => num(v, 0)} />
            <Legend {...legendProps} />
            <Line yAxisId="v" type="monotone" dataKey="crossedVehicles" name="Geçen araç" stroke={COLORS.vehicle} dot={false} strokeWidth={2} isAnimationActive={false} />
            <Line yAxisId="p" type="monotone" dataKey="crossedPassengers" name="Geçen yolcu" stroke={COLORS.person} dot={false} strokeWidth={2.5} isAnimationActive={false} />
          </LineChart>
        )}
      />

      <ChartCard
        className="chart-span-2"
        title="Birikimli bekleme"
        subtitle="Toplam araç beklemesi (araç·s, sol) ve insan beklemesi (kişi·s, sağ)"
        chart={() => (
          <LineChart data={series} margin={MARGIN}>
            <CartesianGrid {...gridProps} />
            <XAxis {...timeAxis} />
            <YAxis {...axisProps} yAxisId="v" width={56} tickFormatter={(v) => num(v, 0)} label={axisLabel("araç·s")} />
            <YAxis {...axisProps} yAxisId="p" orientation="right" width={56} tickFormatter={(v) => num(v, 0)} label={axisLabel("kişi·s", "right")} />
            <Tooltip {...tooltipProps} labelFormatter={labelTime} formatter={(v: unknown) => num(v, 0)} />
            <Legend {...legendProps} />
            <Line yAxisId="v" type="monotone" dataKey="vehicleWaiting" name="Araç beklemesi (araç·s)" stroke={COLORS.vehicle} dot={false} strokeWidth={2} isAnimationActive={false} />
            <Line yAxisId="p" type="monotone" dataKey="personWaiting" name="İnsan beklemesi (kişi·s)" stroke={COLORS.person} dot={false} strokeWidth={2.5} isAnimationActive={false} />
          </LineChart>
        )}
      />

      <ChartCard
        className="chart-span-2"
        title="Anlık bekleyenler"
        subtitle="Duran araç ve içlerindeki insan sayısı"
        chart={() => (
          <AreaChart data={series} margin={MARGIN}>
            <CartesianGrid {...gridProps} />
            <XAxis {...timeAxis} />
            <YAxis {...axisProps} width={48} allowDecimals={false} label={axisLabel("adet")} />
            <Tooltip {...tooltipProps} labelFormatter={labelTime} formatter={(v: unknown) => num(v, 0)} />
            <Legend {...legendProps} />
            <Area type="stepAfter" dataKey="haltedPassengers" name="Bekleyen insan" stroke={COLORS.person} fill={COLORS.person} fillOpacity={0.15} isAnimationActive={false} />
            <Area type="stepAfter" dataKey="haltedVehicles" name="Duran araç" stroke={COLORS.vehicle} fill={COLORS.vehicle} fillOpacity={0.2} isAnimationActive={false} />
          </AreaChart>
        )}
      />

      <ChartCard
        className="chart-span-2"
        title="Yönlere göre araç ve yolcu"
        subtitle="Giriş yollarında şu an bulunan (sol: araç, sağ: kişi)"
        chart={() => (
          <BarChart data={approaches} margin={MARGIN}>
            <CartesianGrid {...gridProps} />
            <XAxis {...axisProps} dataKey="name" />
            <YAxis {...axisProps} yAxisId="v" width={44} allowDecimals={false} label={axisLabel("araç")} />
            <YAxis {...axisProps} yAxisId="p" orientation="right" width={44} allowDecimals={false} label={axisLabel("kişi", "right")} />
            <Tooltip {...tooltipProps} cursor={{ fill: "rgba(59,130,246,0.08)" }} />
            <Legend {...legendProps} />
            <Bar yAxisId="v" dataKey="vehicles" name="Araç" fill={COLORS.vehicle} radius={[3, 3, 0, 0]} isAnimationActive={false} />
            <Bar yAxisId="p" dataKey="passengers" name="Yolcu" fill={COLORS.person} radius={[3, 3, 0, 0]} isAnimationActive={false} />
          </BarChart>
        )}
      />

      <ChartCard
        className="chart-span-3"
        title="Yönlere göre kuyruk"
        subtitle="Kuyruk uzunluğu (m, sol) ve kuyruktaki araç (sağ)"
        chart={() => (
          <BarChart data={approaches} margin={MARGIN}>
            <CartesianGrid {...gridProps} />
            <XAxis {...axisProps} dataKey="name" />
            <YAxis {...axisProps} yAxisId="m" width={44} label={axisLabel("metre")} />
            <YAxis {...axisProps} yAxisId="n" orientation="right" width={44} allowDecimals={false} label={axisLabel("araç", "right")} />
            <Tooltip {...tooltipProps} cursor={{ fill: "rgba(251,191,36,0.08)" }} formatter={(v: unknown) => num(v, 1)} />
            <Legend {...legendProps} />
            <Bar yAxisId="m" dataKey="queueLength" name="Kuyruk uzunluğu (m)" fill={COLORS.queue} radius={[3, 3, 0, 0]} isAnimationActive={false} />
            <Bar yAxisId="n" dataKey="queueVehicles" name="Kuyruktaki araç" fill={COLORS.vehicle} radius={[3, 3, 0, 0]} isAnimationActive={false} />
          </BarChart>
        )}
      />

      <ChartCard
        className="chart-span-3"
        title="Ambulans öncelik durumu"
        subtitle="Ağdaki ambulans sayısı ve öncelik talebinin aktif olduğu anlar"
        chart={() => (
          <AreaChart data={series} margin={MARGIN}>
            <CartesianGrid {...gridProps} />
            <XAxis {...timeAxis} />
            <YAxis {...axisProps} width={44} allowDecimals={false} label={axisLabel("adet")} />
            <Tooltip {...tooltipProps} labelFormatter={labelTime}
              formatter={(v: unknown, name: unknown) => (name === "Öncelik aktif" ? (v ? "evet" : "hayır") : String(v))} />
            <Legend {...legendProps} />
            <Area type="stepAfter" dataKey="priorityActive" name="Öncelik aktif" stroke={COLORS.person} fill={COLORS.person} fillOpacity={0.25} isAnimationActive={false} />
            <Area type="stepAfter" dataKey="ambulances" name="Ağdaki ambulans" stroke={COLORS.ambulance} fill="none" strokeWidth={2} isAnimationActive={false} />
          </AreaChart>
        )}
      />
      <p className="muted small chart-note">
        Grafikler canlı akıştaki gerçek verilerden oluşur. Bellek sınırı: her seri en fazla {MAX_SERIES_POINTS} nokta tutar; dolduğunda eski kısım seyreltilir, koşunun tamamı daha kaba çözünürlükte görünür kalır.
      </p>
    </section>
  );
});
