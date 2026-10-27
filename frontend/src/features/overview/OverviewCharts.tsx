/**
 * The recharts-based Overview charts. OverviewPage loads this module lazily so
 * recharts stays out of the main bundle.
 */
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useChartPalette } from '../../app/chartPalette.ts'
import { ChartTooltipCard } from '../../components/ChartTooltip.tsx'
import { firstPayload } from '../../lib/chartPayload.ts'
import { formatEnergyKwh, formatPowerKw } from '../../lib/format.ts'
import type { PeriodYieldBar, powerTrendPoints } from './yieldToday.ts'

type PowerPoint = ReturnType<typeof powerTrendPoints>[number]

const DAY_MINUTES = 24 * 60
const DAY_TICKS = [0, 180, 360, 540, 720, 900, 1080, 1260, 1440]

function formatMinuteTick(minute: number): string {
  return `${String(Math.floor(minute / 60)).padStart(2, '0')}:00`
}

export function SparklineChart({ data }: { readonly data: readonly { value: number }[] }) {
  const palette = useChartPalette()
  return (
    <LineChart width={48} height={18} data={[...data]} margin={{ top: 2, right: 0, bottom: 2, left: 0 }}>
      <Line type="linear" dataKey="value" stroke={palette.line} strokeWidth={1} dot={false} isAnimationActive={false} />
    </LineChart>
  )
}

export function YieldBarChart({
  bars,
  axisInterval,
}: {
  readonly bars: readonly PeriodYieldBar[]
  readonly axisInterval: number | 'preserveStartEnd'
}) {
  const palette = useChartPalette()
  const yieldBarFill = palette.bar
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={[...bars]} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke={palette.grid} vertical={false} />
        <XAxis dataKey="label" tick={{ fontSize: 11, fill: palette.axis }} stroke={palette.grid} tickLine={false} interval={axisInterval} />
        <YAxis tick={{ fontSize: 11, fill: palette.axis }} stroke={palette.grid} tickLine={false} width={56} />
        <Tooltip
          cursor={{ fill: palette.grid }}
          isAnimationActive={false}
          content={({ active, payload }) => {
            const bar = active ? firstPayload<PeriodYieldBar>(payload) : null
            return bar === null ? null : (
              <ChartTooltipCard
                title={bar.label}
                rows={[{ name: 'Yield', value: formatEnergyKwh(bar.yield_kwh), colour: yieldBarFill }]}
              />
            )
          }}
        />
        <Bar dataKey="yield_kwh" fill={yieldBarFill} radius={[2, 2, 0, 0]} isAnimationActive={false} name="Yield" />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function PowerAreaChart({ points }: { readonly points: readonly PowerPoint[] }) {
  const palette = useChartPalette()
  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={[...points]} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <defs>
          <linearGradient id="aim-power-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={palette.areaTop} />
            <stop offset="100%" stopColor={palette.areaBottom} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={palette.grid} vertical={false} />
        <XAxis
          dataKey="minute"
          type="number"
          domain={[0, DAY_MINUTES]}
          ticks={DAY_TICKS}
          tickFormatter={formatMinuteTick}
          tick={{ fontSize: 11, fill: palette.axis }} stroke={palette.grid} tickLine={false}
        />
        <YAxis tick={{ fontSize: 11, fill: palette.axis }} stroke={palette.grid} tickLine={false} width={48} />
        <Tooltip
          cursor={{ stroke: palette.cursor, strokeWidth: 1, strokeDasharray: '3 3' }}
          isAnimationActive={false}
          content={({ active, payload }) => {
            const point = active ? firstPayload<PowerPoint>(payload) : null
            return point === null ? null : (
              <ChartTooltipCard
                title={point.label}
                rows={[{ name: 'Active power', value: formatPowerKw(point.power_kw), colour: palette.line }]}
              />
            )
          }}
        />
        <Area
          type="monotone"
          dataKey="power_kw"
          stroke={palette.line}
          fill="url(#aim-power-fill)"
          strokeWidth={1.5}
          activeDot={{ r: 3.5, stroke: palette.tooltipBg, strokeWidth: 1.5, fill: palette.line }}
          isAnimationActive={false}
          name="Active power"
        />
      </AreaChart>
    </ResponsiveContainer>
  )
}
