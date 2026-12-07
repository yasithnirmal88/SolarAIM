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

const numberTickFormat = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 })

function formatMinuteTick(minute: number): string {
  return `${String(Math.floor(minute / 60)).padStart(2, '0')}:00`
}

function formatAxisNumber(value: number): string {
  return numberTickFormat.format(value)
}

export function SparklineChart({ data }: { readonly data: readonly { value: number }[] }) {
  const palette = useChartPalette()
  return (
    <LineChart width={56} height={20} data={[...data]} margin={{ top: 2, right: 1, bottom: 2, left: 1 }}>
      <Line type="linear" dataKey="value" stroke={palette.line} strokeWidth={1.75} dot={false} isAnimationActive={false} />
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
      <BarChart data={[...bars]} margin={{ top: 10, right: 12, bottom: 2, left: 0 }}>
        <CartesianGrid stroke={palette.grid} strokeDasharray="3 3" vertical={false} />
        <XAxis
          dataKey="label"
          tick={{ fontSize: 12, fill: palette.axis }}
          stroke={palette.grid}
          tickLine={false}
          tickMargin={6}
          interval={axisInterval}
        />
        <YAxis
          tick={{ fontSize: 12, fill: palette.axis }}
          tickFormatter={formatAxisNumber}
          stroke={palette.grid}
          axisLine={false}
          tickLine={false}
          width={58}
        />
        <Tooltip
          cursor={{ fill: palette.grid, opacity: 0.45 }}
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
        <Bar
          dataKey="yield_kwh"
          fill={yieldBarFill}
          radius={[4, 4, 0, 0]}
          maxBarSize={36}
          isAnimationActive={false}
          name="Yield"
        />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function PowerAreaChart({ points }: { readonly points: readonly PowerPoint[] }) {
  const palette = useChartPalette()
  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={[...points]} margin={{ top: 10, right: 12, bottom: 2, left: 0 }}>
        <defs>
          <linearGradient id="aim-power-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={palette.areaTop} />
            <stop offset="100%" stopColor={palette.areaBottom} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={palette.grid} strokeDasharray="3 3" vertical={false} />
        <XAxis
          dataKey="minute"
          type="number"
          domain={[0, DAY_MINUTES]}
          ticks={DAY_TICKS}
          tickFormatter={formatMinuteTick}
          tick={{ fontSize: 12, fill: palette.axis }}
          stroke={palette.grid}
          tickLine={false}
          tickMargin={6}
        />
        <YAxis
          tick={{ fontSize: 12, fill: palette.axis }}
          tickFormatter={formatAxisNumber}
          stroke={palette.grid}
          axisLine={false}
          tickLine={false}
          width={52}
        />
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
          strokeWidth={2}
          activeDot={{ r: 4, stroke: palette.tooltipBg, strokeWidth: 2, fill: palette.line }}
          isAnimationActive={false}
          name="Active power"
        />
      </AreaChart>
    </ResponsiveContainer>
  )
}
