import { ApiError } from '../../api/client.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'
import {
  formatClockInTimeZone,
  isSamePlantLocalDay,
  localHourInZone,
  localMinuteOfDay,
} from '../../lib/time.ts'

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

function sameDayYieldReadings(
  items: readonly PlantYieldReading[],
  dayAnchor: Date,
  timeZone: string,
): { instant: Date; yield_kwh: number }[] {
  const rows: { instant: Date; yield_kwh: number }[] = []
  for (const item of items) {
    if (item.daily_yield_kwh === null) {
      continue
    }
    const instant = new Date(item.observed_at)
    if (Number.isNaN(instant.getTime()) || !isSamePlantLocalDay(instant, dayAnchor, timeZone)) {
      continue
    }
    rows.push({ instant, yield_kwh: item.daily_yield_kwh })
  }
  return rows.sort((left, right) => left.instant.getTime() - right.instant.getTime())
}

/**
 * Energy per plant-local hour from the cumulative daily yield.
 *
 * The first stored reading of the day is the baseline. Yield accumulated before it has no
 * known hour, so it is not added to that reading's bar (see `yieldBeforeFirstReading`).
 * Readings from another local day are ignored, because daily yield resets at midnight.
 */
export function hourlyYieldBars(
  items: readonly PlantYieldReading[],
  dayAnchor: Date,
  timeZone: string,
): HourlyYieldBar[] {
  const rows = sameDayYieldReadings(items, dayAnchor, timeZone)
  const endByHour = new Map<number, number>()
  for (const row of rows) {
    endByHour.set(localHourInZone(row.instant, timeZone), row.yield_kwh)
  }

  let prior = rows[0]?.yield_kwh ?? 0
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

/** Yield already counted at the first stored reading of the day, which no hourly bar shows. */
export function yieldBeforeFirstReading(
  items: readonly PlantYieldReading[],
  dayAnchor: Date,
  timeZone: string,
): { readonly kwh: number; readonly at: string } | null {
  const first = sameDayYieldReadings(items, dayAnchor, timeZone)[0]
  if (first === undefined || first.yield_kwh <= 0) {
    return null
  }
  return { kwh: first.yield_kwh, at: formatClockInTimeZone(first.instant, timeZone) }
}

export interface DailyYieldPoint {
  readonly date: string
  readonly yield_kwh: number
}

export interface PeriodYieldBar {
  readonly label: string
  readonly yield_kwh: number
}

const MONTH_LABELS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'] as const

function pad2(value: number): string {
  return String(value).padStart(2, '0')
}

function daysInMonth(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate()
}

/** Half-open plant-local date range for the month (1-12) or year that contains the anchor date. */
export function yieldPeriodRange(
  period: 'month' | 'year',
  year: number,
  month: number,
): { from: string; to: string } {
  if (period === 'year') {
    return { from: `${String(year)}-01-01`, to: `${String(year + 1)}-01-01` }
  }
  const nextYear = month === 12 ? year + 1 : year
  const nextMonth = month === 12 ? 1 : month + 1
  return {
    from: `${String(year)}-${pad2(month)}-01`,
    to: `${String(nextYear)}-${pad2(nextMonth)}-01`,
  }
}

/** One bar per day of the month (1-12). A day without a stored reading is 0. */
export function dailyYieldBars(
  points: readonly DailyYieldPoint[],
  year: number,
  month: number,
): PeriodYieldBar[] {
  const prefix = `${String(year)}-${pad2(month)}-`
  const byDay = new Map<number, number>()
  for (const point of points) {
    if (point.date.startsWith(prefix)) {
      byDay.set(Number(point.date.slice(prefix.length)), point.yield_kwh)
    }
  }
  const bars: PeriodYieldBar[] = []
  for (let day = 1; day <= daysInMonth(year, month); day += 1) {
    bars.push({ label: String(day), yield_kwh: byDay.get(day) ?? 0 })
  }
  return bars
}

/** One bar per month: the sum of that month's daily yields. */
export function monthlyYieldBars(points: readonly DailyYieldPoint[], year: number): PeriodYieldBar[] {
  const totals = MONTH_LABELS.map(() => 0)
  const prefix = `${String(year)}-`
  for (const point of points) {
    if (!point.date.startsWith(prefix)) {
      continue
    }
    const month = Number(point.date.slice(5, 7))
    if (month >= 1 && month <= 12) {
      totals[month - 1] = (totals[month - 1] ?? 0) + point.yield_kwh
    }
  }
  return MONTH_LABELS.map((label, index) => ({ label, yield_kwh: totals[index] ?? 0 }))
}

export function monthLabel(year: number, month: number): string {
  return `${MONTH_LABELS[month - 1] ?? ''} ${String(year)}`
}

export function hasYieldChartData(bars: readonly { readonly yield_kwh: number }[]): boolean {
  return bars.some((bar) => bar.yield_kwh > 0)
}

export interface PowerTrendPoint {
  readonly label: string
  /** Plant-local minutes since midnight, for a 00:00-24:00 axis. */
  readonly minute: number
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
    minute: localMinuteOfDay(point.instant, timeZone),
    power_kw: point.power,
  }))
}

/** The route is absent (framework 404, not a domain "plant does not exist"). */
export function isMissingRoute(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404 && error.message === 'Not Found'
}

export const PLANT_READINGS_ROUTE_MISSING =
  'Yield history is not served by this API. Restart the backend from the current code (it needs GET /api/v1/plants/{plant_id}/plant-readings).'

export const DAILY_YIELD_ROUTE_MISSING =
  'Month and year yield are not served by this API. Restart the backend from the current code (it needs GET /api/v1/plants/{plant_id}/daily-yield).'

/** Message for the month and year yield views when daily-yield fails. */
export function dailyYieldErrorMessage(error: unknown): string {
  if (isMissingRoute(error)) {
    return DAILY_YIELD_ROUTE_MISSING
  }
  return apiErrorMessage(error, 'Could not load daily yield')
}

/** Message for the yield and energy charts when plant-readings fails. */
export function plantHistoryErrorMessage(error: unknown, fallback: string): string {
  if (isMissingRoute(error)) {
    return PLANT_READINGS_ROUTE_MISSING
  }
  return apiErrorMessage(error, fallback)
}
