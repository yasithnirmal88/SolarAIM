import type { components } from '../../api/schema.d.ts'

export type PerformanceReport = components['schemas']['PerformanceResponse']
export type DayPerformance = components['schemas']['DayPerformanceResponse']
export type StringLoss = components['schemas']['StringLossResponse']

const DAY_MS = 86_400_000

/** yyyy-mm-dd of the plant-local calendar day containing ``now``. */
export function plantTodayIso(now: Date, timeZone: string): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' }).format(now)
}

export function addDaysIso(day: string, days: number): string {
  const [year, month, date] = day.split('-').map(Number)
  const value = new Date(Date.UTC(year, month - 1, date) + days * DAY_MS)
  return value.toISOString().slice(0, 10)
}

/** Monday of the ISO week containing ``day``. */
export function weekStartIso(day: string): string {
  const [year, month, date] = day.split('-').map(Number)
  const weekday = new Date(Date.UTC(year, month - 1, date)).getUTCDay()
  return addDaysIso(day, -((weekday + 6) % 7))
}

export function isIsoDay(value: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(`${value}T00:00:00Z`))
}

export function formatNumber(value: number | null | undefined, digits: number): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return '—'
  }
  return value.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return '—'
  }
  return `${(value * 100).toFixed(1)} %`
}

export const prNoteText: Record<NonNullable<DayPerformance['pr_note']>, string> = {
  capacity_unset: 'Set DC capacity in Settings',
  no_yield: 'No yield reading',
  no_irradiance: 'No irradiance data',
}

export const lossNoteText: Record<NonNullable<DayPerformance['loss_note']>, string> = {
  no_string_readings: 'No string readings',
  no_irradiance: 'No irradiance above the evaluation minimum',
  no_baseline: 'Expected value cannot be computed (no baseline)',
}

export interface PeriodSummary {
  readonly yieldKwh: number | null
  readonly insolation: number | null
  /** Energy-weighted PR over days where it was computed. */
  readonly pr: number | null
  readonly lostKwh: number | null
  readonly lostLkr: number | null
  readonly daysWithLoss: number
}

export function summarise(report: PerformanceReport): PeriodSummary {
  let yieldKwh: number | null = null
  let insolation: number | null = null
  let prYield = 0
  let prReference = 0
  let lostKwh: number | null = null
  let lostLkr: number | null = null
  let daysWithLoss = 0
  for (const day of report.days) {
    if (day.yield_kwh !== null) {
      yieldKwh = (yieldKwh ?? 0) + day.yield_kwh
    }
    if (day.insolation_kwh_m2 !== null) {
      insolation = (insolation ?? 0) + day.insolation_kwh_m2
    }
    if (day.pr !== null && day.yield_kwh !== null && day.insolation_kwh_m2 !== null && report.dc_capacity_kwp !== null) {
      prYield += day.yield_kwh
      prReference += report.dc_capacity_kwp * day.insolation_kwh_m2
    }
    if (day.lost_kwh !== null) {
      lostKwh = (lostKwh ?? 0) + day.lost_kwh
      daysWithLoss += 1
    }
    if (day.lost_lkr !== null) {
      lostLkr = (lostLkr ?? 0) + day.lost_lkr
    }
  }
  return {
    yieldKwh,
    insolation,
    pr: prReference > 0 ? prYield / prReference : null,
    lostKwh,
    lostLkr,
    daysWithLoss,
  }
}

export interface StringTotal {
  readonly stringId: string
  readonly inverterCode: string
  readonly stringCode: string
  readonly lostKwh: number
  readonly lostLkr: number | null
  readonly lowMinutes: number
  readonly days: number
  readonly worstRatio: number | null
}

export function stringTotals(report: PerformanceReport): StringTotal[] {
  const totals = new Map<string, StringTotal>()
  for (const day of report.days) {
    for (const loss of day.strings) {
      const current = totals.get(loss.string_id)
      const worst =
        current?.worstRatio == null
          ? loss.worst_ratio
          : loss.worst_ratio === null
            ? current.worstRatio
            : Math.min(current.worstRatio, loss.worst_ratio)
      totals.set(loss.string_id, {
        stringId: loss.string_id,
        inverterCode: loss.inverter_code,
        stringCode: loss.string_code,
        lostKwh: (current?.lostKwh ?? 0) + loss.lost_kwh,
        lostLkr: loss.lost_lkr === null ? null : (current?.lostLkr ?? 0) + loss.lost_lkr,
        lowMinutes: (current?.lowMinutes ?? 0) + loss.low_minutes,
        days: (current?.days ?? 0) + 1,
        worstRatio: worst,
      })
    }
  }
  return [...totals.values()].sort(
    (left, right) =>
      right.lostKwh - left.lostKwh ||
      left.inverterCode.localeCompare(right.inverterCode) ||
      left.stringCode.localeCompare(right.stringCode),
  )
}
