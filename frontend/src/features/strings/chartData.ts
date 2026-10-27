import { windowEnd, windowEndsAtNow } from '../../lib/time.ts'

const HOUR_MS = 60 * 60 * 1000

export const chartPresets = ['6h', '24h', '3d', '7d'] as const

export type ChartPreset = (typeof chartPresets)[number]

const presetMs: Record<ChartPreset, number> = {
  '6h': 6 * HOUR_MS,
  '24h': 24 * HOUR_MS,
  '3d': 3 * 24 * HOUR_MS,
  '7d': 7 * 24 * HOUR_MS,
}

/** Preset buttons end at the current time. A fixed past range must be false and must not poll. */
const presetEndsAtNow: Record<ChartPreset, boolean> = {
  '6h': true,
  '24h': true,
  '3d': true,
  '7d': true,
}

export interface ChartReading {
  observed_at: string
  current_a: number
  expected_current_a?: number | null
  voltage_v?: number | null
  deviation_ratio?: number | null
}

export interface ChartEnvironment {
  observed_at: string
  irradiance_w_m2: number | null
}

export interface ChartEvaluation {
  observed_at: string | null
  evaluated_at: string
  actual_current_a: number | null
  baseline_level: string | null
  baseline_confidence: string | null
  outcome: string
}

export interface ChartPoint {
  time: string
  currentA: number | null
  expectedA: number | null
  voltageV: number | null
  ratio: number | null
  irradiance: number | null
  outcome: string | null
  markerA: number | null
}

export interface BaselineSummary {
  level: string | null
  confidence: string | null
}

export function isChartPreset(value: string): value is ChartPreset {
  return (chartPresets as readonly string[]).includes(value)
}

export function chartRange(preset: ChartPreset, now: Date, anchor: Date | null = null): { from: string; to: string } {
  const span = presetMs[preset]
  const end = windowEnd(now, anchor, span)
  return {
    from: new Date(end.getTime() - span).toISOString(),
    to: end.toISOString(),
  }
}

export function chartRangeEndsAtNow(
  preset: ChartPreset,
  now: Date = new Date(),
  anchor: Date | null = null,
): boolean {
  if (!presetEndsAtNow[preset]) {
    return false
  }
  return windowEndsAtNow(now, anchor, presetMs[preset])
}

export function seriesAttribute(values: readonly (number | null)[]): string {
  return values.map((value) => (value === null ? '' : String(value))).join('|')
}

export function buildChartPoints(
  readings: readonly ChartReading[],
  environment: readonly ChartEnvironment[],
  evaluations: readonly ChartEvaluation[],
): ChartPoint[] {
  const byTime = new Map<string, ChartPoint>()

  const ensure = (iso: string): ChartPoint => {
    const time = timeKey(iso)
    const existing = byTime.get(time)
    if (existing !== undefined) {
      return existing
    }
    const created: ChartPoint = {
      time,
      currentA: null,
      expectedA: null,
      voltageV: null,
      ratio: null,
      irradiance: null,
      outcome: null,
      markerA: null,
    }
    byTime.set(time, created)
    return created
  }

  for (const reading of readings) {
    const point = ensure(reading.observed_at)
    point.currentA = reading.current_a
    point.expectedA = reading.expected_current_a ?? null
    point.voltageV = reading.voltage_v ?? null
    point.ratio = reading.deviation_ratio ?? null
  }
  for (const sample of environment) {
    const point = ensure(sample.observed_at)
    point.irradiance = sample.irradiance_w_m2
  }
  for (const evaluation of evaluations) {
    if (evaluation.observed_at === null) {
      continue
    }
    const point = ensure(evaluation.observed_at)
    point.outcome = evaluation.outcome
    point.markerA = evaluation.actual_current_a ?? point.currentA
  }

  return [...byTime.values()].sort((left, right) => left.time.localeCompare(right.time))
}

export function baselineFrom(evaluations: readonly ChartEvaluation[]): BaselineSummary {
  const newest = evaluations
    .filter((item) => item.baseline_level !== null || item.baseline_confidence !== null)
    .sort((left, right) => stamp(right) - stamp(left))[0]
  if (newest === undefined) {
    return { level: null, confidence: null }
  }
  return {
    level: newest.baseline_level,
    confidence: newest.baseline_confidence,
  }
}

export function outcomeFill(outcome: string): string {
  if (outcome === 'normal') {
    return '#2b8a3e'
  }
  if (outcome === 'abnormal') {
    return '#e03131'
  }
  return '#868e96'
}

function timeKey(iso: string): string {
  const instant = new Date(iso)
  if (Number.isNaN(instant.getTime())) {
    return iso
  }
  return instant.toISOString()
}

function stamp(evaluation: ChartEvaluation): number {
  const iso = evaluation.observed_at ?? evaluation.evaluated_at
  const value = new Date(iso).getTime()
  return Number.isNaN(value) ? 0 : value
}
