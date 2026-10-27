import { Group, Table, Text } from '@mantine/core'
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


export function StringChart({ readings, environment, evaluations, timeZone }: StringChartProps) {
  const palette = useChartPalette()
  const currentStroke = palette.line
  const irradianceStroke = palette.secondary
  const points = buildChartPoints(readings, environment, evaluations)
  const baseline = baselineFrom(evaluations)
  const latest = points[points.length - 1]
  const markers = points.filter((point) => point.outcome !== null)

  return (
    <section
      aria-label="String chart"
      data-testid="string-chart"
      data-current-series={seriesAttribute(points.map((point) => point.currentA))}
      data-expected-series={seriesAttribute(points.map((point) => point.expectedA))}
      data-irradiance-series={seriesAttribute(points.map((point) => point.irradiance))}
    >
      {latest !== undefined ? (
        <Group component="section" aria-label="Latest point" gap="md" wrap="wrap">
          <Text>Current {formatUnit(latest.currentA, 'A')}</Text>
          <Text>Expected {formatUnit(latest.expectedA, 'A')}</Text>
          <Text>Ratio {latest.ratio === null ? '—' : latest.ratio.toFixed(2)}</Text>
          <Text>Voltage {formatUnit(latest.voltageV, 'V')}</Text>
          <Text>Irradiance {latest.irradiance === null ? '—' : formatIrradiance(latest.irradiance)}</Text>
          <Text>Outcome {latest.outcome ?? '—'}</Text>
          <Text>Baseline level: {baseline.level ?? 'none'}</Text>
          <Text>Baseline confidence: {baseline.confidence ?? 'none'}</Text>
        </Group>
      ) : null}
      <ul hidden>
        {markers.map((point) => (
          <li key={`${point.time}-${point.outcome}`} data-marker={point.outcome} data-outcome={point.outcome} />
        ))}
      </ul>
      {points.length === 0 ? (
        <Text>No readings in this range</Text>
      ) : (
        <div style={{ width: '100%', height: 320 }}>
          <ResponsiveContainer width="100%" height={320} initialDimension={{ width: 640, height: 320 }}>
            <ComposedChart data={points} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid stroke={palette.grid} />
              <XAxis
                dataKey="time"
                tickFormatter={(value: string) => shortTime(value, timeZone)}
                minTickGap={28}
              />
              <YAxis
                yAxisId="current"
                width={48}
                label={{ value: 'A', angle: -90, position: 'insideLeft' }}
              />
              <YAxis
                yAxisId="irradiance"
                orientation="right"
                width={56}
                label={{ value: 'W/m²', angle: 90, position: 'insideRight' }}
              />
              <Tooltip labelFormatter={(value) => shortTime(String(value), timeZone)} />
              <Legend />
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
                stroke={currentStroke}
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
                strokeWidth={2}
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
      <Text size="sm">Dots mark evaluations. Green is normal, red is abnormal, and grey is ineligible.</Text>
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
    <Table>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>Time</Table.Th>
          <Table.Th>Current</Table.Th>
          <Table.Th>Expected</Table.Th>
          <Table.Th>Irradiance</Table.Th>
          <Table.Th>Outcome</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {points.map((point) => (
          <Table.Tr key={point.time}>
            <Table.Td>{shortTime(point.time, timeZone)}</Table.Td>
            <Table.Td>{formatUnit(point.currentA, 'A')}</Table.Td>
            <Table.Td>{formatUnit(point.expectedA, 'A')}</Table.Td>
            <Table.Td>{point.irradiance === null ? '—' : formatIrradiance(point.irradiance)}</Table.Td>
            <Table.Td>{point.outcome ?? '—'}</Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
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
