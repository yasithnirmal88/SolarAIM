import { formatClockInTimeZone, isSamePlantLocalDay, localHourInZone } from '../../lib/time.ts'

export interface PlantYieldReading {
  readonly observed_at: string
  readonly daily_yield_kwh: number | null
}

export interface HourlyYieldBar {
  readonly hour: number
  readonly label: string
  readonly yield_kwh: number
}

function padHour(hour: number): string {
  return String(hour).padStart(2, '0')
}

export function hourlyYieldBars(
  items: readonly PlantYieldReading[],
  dayAnchor: Date,
  timeZone: string,
): HourlyYieldBar[] {
  const sorted = items
    .filter((item) => item.daily_yield_kwh !== null)
    .slice()
    .sort((left, right) => left.observed_at.localeCompare(right.observed_at))

  let priorCumulative = 0
  for (const item of sorted) {
    const instant = new Date(item.observed_at)
    if (Number.isNaN(instant.getTime())) {
      continue
    }
    if (isSamePlantLocalDay(instant, dayAnchor, timeZone)) {
      break
    }
    priorCumulative = item.daily_yield_kwh ?? priorCumulative
  }

  const endByHour = new Map<number, number>()
  for (const item of sorted) {
    const instant = new Date(item.observed_at)
    if (Number.isNaN(instant.getTime()) || !isSamePlantLocalDay(instant, dayAnchor, timeZone)) {
      continue
    }
    const hour = localHourInZone(instant, timeZone)
    endByHour.set(hour, item.daily_yield_kwh as number)
  }

  let prior = priorCumulative
  const bars: HourlyYieldBar[] = []
  for (let hour = 0; hour < 24; hour += 1) {
    const end = endByHour.get(hour)
    if (end === undefined) {
      bars.push({ hour, label: padHour(hour), yield_kwh: 0 })
      continue
    }
    const delta = end - prior
    bars.push({
      hour,
      label: padHour(hour),
      yield_kwh: delta >= 0 ? delta : 0,
    })
    prior = end
  }
  return bars
}

export function hasYieldChartData(bars: readonly HourlyYieldBar[]): boolean {
  return bars.some((bar) => bar.yield_kwh > 0)
}

export interface PowerTrendPoint {
  readonly label: string
  readonly power_kw: number
}

export function powerTrendPoints(
  items: readonly { observed_at: string; active_power_kw: number | null }[],
  dayAnchor: Date,
  timeZone: string,
): PowerTrendPoint[] {
  const points: { instant: Date; power: number }[] = []
  for (const item of items) {
    if (item.active_power_kw === null) {
      continue
    }
    const instant = new Date(item.observed_at)
    if (Number.isNaN(instant.getTime()) || !isSamePlantLocalDay(instant, dayAnchor, timeZone)) {
      continue
    }
    points.push({ instant, power: item.active_power_kw })
  }
  points.sort((left, right) => left.instant.getTime() - right.instant.getTime())
  return points.map((point) => ({
    label: formatClockInTimeZone(point.instant, timeZone),
    power_kw: point.power,
  }))
}
