import { Table, Text } from '@mantine/core'
import { useChartPalette } from '../../app/chartPalette.ts'
import { type ReactElement } from 'react'
import {
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ChartTooltipCard } from '../../components/ChartTooltip.tsx'
import { sentence } from '../../components/StatusMark.tsx'
import { firstPayload } from '../../lib/chartPayload.ts'
import { formatIrradiance } from '../../lib/format.ts'
import {
  baselineFrom,
  buildChartPoints,
  outcomeFill,
  seriesAttribute,
  type ChartEnvironment,
  type ChartEvaluation,
  type ChartPoint,
  type ChartReading,
} from './chartData.ts'

interface StringChartProps {
  readonly readings: readonly ChartReading[]
  readonly environment: readonly ChartEnvironment[]
  readonly evaluations: readonly ChartEvaluation[]
  readonly timeZone: string
}

interface DotProps {
  cx?: number
  cy?: number
  payload?: ChartPoint
}

function pointStatus(point: ChartPoint): { label: string; tone: 'normal' | 'abnormal' | 'muted' } {
  if (point.currentA === null) {
    return { label: 'Missing', tone: 'muted' }
  }
  if (point.expectedA === null) {
    return { label: 'No baseline', tone: 'muted' }
  }
  if (point.outcome === 'abnormal') {
    return { label: 'Abnormal', tone: 'abnormal' }
  }
  if (point.outcome === 'normal') {
    return { label: 'Normal', tone: 'normal' }
  }
  if (point.outcome !== null) {
    return { label: sentence(point.outcome), tone: 'muted' }
  }
  return { label: 'In range', tone: 'normal' }
}

export function StringChart({ readings, environment, evaluations, timeZone }: StringChartProps) {
  const palette = useChartPalette()
  const currentStroke = palette.line
  const expectedStroke = palette.expected
  const irradianceStroke = palette.secondary
  const points = buildChartPoints(readings, environment, evaluations)
  const baseline = baselineFrom(evaluations)
  const latest = points[points.length - 1]
  const markers = points.filter((point) => point.outcome !== null)
  const latestStatus = latest === undefined ? null : pointStatus(latest)

  return (
    <section
      className="aim-string-chart-wrap"
      aria-label="String chart"
      data-testid="string-chart"
      data-current-series={seriesAttribute(points.map((point) => point.currentA))}
      data-expected-series={seriesAttribute(points.map((point) => point.expectedA))}
      data-irradiance-series={seriesAttribute(points.map((point) => point.irradiance))}
    >
      {latest !== undefined && latestStatus !== null ? (
        <section className="aim-latest-point" aria-label="Latest point">
          <div className="aim-string-kpis">
            <div className="aim-string-stat">
              <span className="aim-string-stat-label">Current</span>{' '}
              <strong className="aim-string-stat-value">{formatUnit(latest.currentA, 'A')}</strong>
            </div>
            <div className="aim-string-stat">
              <span className="aim-string-stat-label">Expected</span>{' '}
              <strong className="aim-string-stat-value">{formatUnit(latest.expectedA, 'A')}</strong>
            </div>
            <div className="aim-string-stat">
              <span className="aim-string-stat-label">Ratio</span>{' '}
              <strong className="aim-string-stat-value">
                {latest.ratio === null ? '—' : latest.ratio.toFixed(2)}
              </strong>
            </div>
            <div className="aim-string-stat">
              <span className="aim-string-stat-label">Voltage</span>{' '}
              <strong className="aim-string-stat-value">{formatUnit(latest.voltageV, 'V')}</strong>
            </div>
            <div className="aim-string-stat">
              <span className="aim-string-stat-label">Irradiance</span>{' '}
              <strong className="aim-string-stat-value">
                {latest.irradiance === null ? '—' : formatIrradiance(latest.irradiance)}
              </strong>
            </div>
            <div className="aim-string-stat">
              <span className="aim-string-stat-label">Outcome</span>{' '}
              <strong className="aim-string-stat-value">
                <span className="aim-outcome-badge" data-outcome-tone={latestStatus.tone}>
                  {latest.outcome ?? '—'}
                </span>
              </strong>
            </div>
          </div>
          <div className="aim-baseline-strip">
            <span>
              Baseline level: <strong>{baseline.level ?? 'none'}</strong>
            </span>
            <span>
              Baseline confidence: <strong>{baseline.confidence ?? 'none'}</strong>
            </span>
            <span className="aim-baseline-note">
              {latest.expectedA === null
                ? 'No expected baseline current is stored for this cycle.'
                : latest.outcome === 'abnormal'
                  ? 'Measured current fell outside the expected baseline band on an eligible daylight cycle.'
                  : latest.outcome === 'ineligible'
                    ? 'Cycle was ineligible for evaluation (e.g. low irradiance, stale data, or insufficient baseline).'
                    : 'Expected current comes from the baseline model at the observed irradiance.'}
            </span>
          </div>
        </section>
      ) : null}
      <ul hidden>
        {markers.map((point) => (
          <li key={`${point.time}-${point.outcome}`} data-marker={point.outcome} data-outcome={point.outcome} />
        ))}
      </ul>
      {points.length === 0 ? (
        <div className="aim-empty-state">
          <Text>No readings in this range</Text>
        </div>
      ) : (
        <div className="aim-string-chart-box">
          <ResponsiveContainer width="100%" height={320} initialDimension={{ width: 640, height: 320 }}>
            <ComposedChart data={points} margin={{ top: 10, right: 12, left: 0, bottom: 2 }}>
              <CartesianGrid stroke={palette.grid} strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="time"
                tickFormatter={(value: string) => shortTime(value, timeZone)}
                tick={{ fontSize: 12, fill: palette.axis }}
                stroke={palette.grid}
                tickLine={false}
                tickMargin={6}
                minTickGap={28}
              />
              <YAxis
                yAxisId="current"
                width={52}
                tick={{ fontSize: 12, fill: palette.axis }}
                stroke={palette.grid}
                axisLine={false}
                tickLine={false}
                label={{ value: 'A', angle: -90, position: 'insideLeft', fill: palette.axis, fontSize: 12 }}
              />
              <YAxis
                yAxisId="irradiance"
                orientation="right"
                width={60}
                tick={{ fontSize: 12, fill: palette.axis }}
                stroke={palette.grid}
                axisLine={false}
                tickLine={false}
                label={{ value: 'W/m²', angle: 90, position: 'insideRight', fill: palette.axis, fontSize: 12 }}
              />
              <Tooltip
                cursor={{ stroke: palette.cursor, strokeWidth: 1, strokeDasharray: '3 3' }}
                isAnimationActive={false}
                content={({ active, payload }) => {
                  const point = active ? firstPayload<ChartPoint>(payload) : null
                  if (point === null) {
                    return null
                  }
                  const rows = [
                    { name: 'Current', value: formatUnit(point.currentA, 'A'), colour: currentStroke },
                    { name: 'Expected', value: formatUnit(point.expectedA, 'A'), colour: expectedStroke, dashed: true },
                    {
                      name: 'Irradiance',
                      value: point.irradiance === null ? '—' : formatIrradiance(point.irradiance),
                      colour: irradianceStroke,
                    },
                  ]
                  if (point.outcome !== null) {
                    rows.push({ name: 'Evaluation', value: point.outcome, colour: outcomeFill(point.outcome) })
                  }
                  return <ChartTooltipCard title={shortTime(point.time, timeZone)} rows={rows} />
                }}
              />
              <Legend wrapperStyle={{ fontSize: 12, color: palette.axis, paddingTop: 6 }} />
              <Line
                yAxisId="current"
                type="monotone"
                dataKey="currentA"
                name="Current (A)"
                stroke={currentStroke}
                strokeWidth={2}
                dot={false}
                connectNulls={false}
                isAnimationActive={false}
              />
              <Line
                yAxisId="current"
                type="monotone"
                dataKey="expectedA"
                name="Expected (A)"
                stroke={expectedStroke}
                strokeWidth={2}
                strokeDasharray="6 4"
                dot={false}
                connectNulls={false}
                isAnimationActive={false}
              />
              <Line
                yAxisId="irradiance"
                type="monotone"
                dataKey="irradiance"
                name="Irradiance (W/m²)"
                stroke={irradianceStroke}
                strokeWidth={1.75}
                dot={false}
                connectNulls={false}
                isAnimationActive={false}
              />
              <Scatter
                yAxisId="current"
                dataKey="markerA"
                name="Evaluation"
                legendType="none"
                shape={EvaluationDot}
                isAnimationActive={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
      <div className="aim-eval-legend">
        <span className="aim-eval-dots" aria-hidden="true">
          <span className="aim-eval-dot" style={{ background: outcomeFill('normal') }} />
          <span className="aim-eval-dot" style={{ background: outcomeFill('abnormal') }} />
          <span className="aim-eval-dot" style={{ background: outcomeFill('ineligible') }} />
        </span>
        <Text size="sm" c="dimmed">
          Dots mark evaluations. Green is normal, red is abnormal, and grey is ineligible.
        </Text>
      </div>
      {points.length > 0 ? <ReadingsTable points={points} timeZone={timeZone} /> : null}
    </section>
  )
}

function ReadingsTable({
  points,
  timeZone,
}: {
  readonly points: readonly ChartPoint[]
  readonly timeZone: string
}) {
  return (
    <div className="aim-table-wrap aim-readings-table-wrap">
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Time</Table.Th>
            <Table.Th className="aim-num">Current</Table.Th>
            <Table.Th className="aim-num">Expected</Table.Th>
            <Table.Th className="aim-num">Ratio</Table.Th>
            <Table.Th className="aim-num">Voltage</Table.Th>
            <Table.Th className="aim-num">Irradiance</Table.Th>
            <Table.Th>Outcome</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {points.map((point) => {
            const tone =
              point.outcome === 'abnormal'
                ? 'abnormal'
                : point.outcome === 'normal'
                  ? 'normal'
                  : 'muted'
            return (
              <Table.Tr key={point.time}>
                <Table.Td className="aim-time">{shortTime(point.time, timeZone)}</Table.Td>
                <Table.Td className="aim-num">{formatUnit(point.currentA, 'A')}</Table.Td>
                <Table.Td className="aim-num">{formatUnit(point.expectedA, 'A')}</Table.Td>
                <Table.Td className="aim-num">{point.ratio === null ? '—' : point.ratio.toFixed(2)}</Table.Td>
                <Table.Td className="aim-num">{formatUnit(point.voltageV, 'V')}</Table.Td>
                <Table.Td className="aim-num">
                  {point.irradiance === null ? '—' : formatIrradiance(point.irradiance)}
                </Table.Td>
                <Table.Td>
                  {point.outcome === null ? (
                    '—'
                  ) : (
                    <span className="aim-outcome-badge" data-outcome-tone={tone}>
                      {point.outcome}
                    </span>
                  )}
                </Table.Td>
              </Table.Tr>
            )
          })}
        </Table.Tbody>
      </Table>
    </div>
  )
}

function formatUnit(value: number | null, unit: string): string {
  if (value === null) {
    return '—'
  }
  return `${new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 }).format(value)} ${unit}`
}

function EvaluationDot({ cx, cy, payload }: DotProps): ReactElement {
  const outcome = payload?.outcome
  const x = Number(cx)
  const y = Number(cy)
  if (outcome === null || outcome === undefined || !Number.isFinite(x) || !Number.isFinite(y)) {
    return <g />
  }
  return (
    <circle
      cx={x}
      cy={y}
      r={5}
      fill={outcomeFill(outcome)}
      stroke="var(--aim-surface)"
      strokeWidth={1}
      data-outcome={outcome}
      data-marker={outcome}
    />
  )
}

function shortTime(iso: string, timeZone: string): string {
  const instant = new Date(iso)
  if (Number.isNaN(instant.getTime())) {
    return iso
  }
  try {
    return new Intl.DateTimeFormat('en-GB', {
      timeZone,
      month: 'short',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
    }).format(instant)
  } catch {
    return instant.toISOString()
  }
}
