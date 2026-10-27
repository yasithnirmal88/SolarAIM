import { describe, expect, it } from 'vitest'
import { ApiError } from '../../api/client.ts'
import {
  DAILY_YIELD_ROUTE_MISSING,
  PLANT_READINGS_ROUTE_MISSING,
  dailyYieldBars,
  dailyYieldErrorMessage,
  hasYieldChartData,
  monthlyYieldBars,
  yieldBeforeFirstReading,
  yieldPeriodRange,
  hourlyYieldBars,
  isMissingRoute,
  plantHistoryErrorMessage,
  powerTrendPoints,
} from './yieldToday.ts'

const TZ = 'Asia/Colombo'

describe('hourlyYieldBars', () => {
  it('uses deltas of cumulative daily yield per local hour', () => {
    const dayAnchor = new Date('2026-10-22T12:05:00.000Z')
    const bars = hourlyYieldBars(
      [
        { observed_at: '2026-10-22T02:30:00.000Z', daily_yield_kwh: 1.2 },
        { observed_at: '2026-10-22T03:30:00.000Z', daily_yield_kwh: 3.0 },
        { observed_at: '2026-10-22T04:30:00.000Z', daily_yield_kwh: 3.0 },
      ],
      dayAnchor,
      TZ,
    )

    expect(bars[8]?.yield_kwh).toBe(0)
    expect(bars[9]?.yield_kwh).toBeCloseTo(1.8)
    expect(bars[10]?.yield_kwh).toBe(0)
    expect(hasYieldChartData(bars)).toBe(true)
  })

  it('does not put the yield produced before the first stored reading into its hour', () => {
    // Regression: a day whose stored readings start at 10:00 showed every kWh since midnight
    // (2,553.7 kWh) in the 10:00 bar, so 10:00 looked about four times larger than 11:00.
    const items = [
      { observed_at: '2026-09-28T18:00:00.000Z', daily_yield_kwh: 11862.8 },
      { observed_at: '2026-09-29T04:30:00.000Z', daily_yield_kwh: 2553.7 },
      { observed_at: '2026-09-29T05:25:00.000Z', daily_yield_kwh: 3475.0 },
      { observed_at: '2026-09-29T05:35:00.000Z', daily_yield_kwh: 3921.0 },
    ]
    const dayAnchor = new Date('2026-09-29T05:35:00.000Z')

    const bars = hourlyYieldBars(items, dayAnchor, TZ)

    expect(bars[10]?.yield_kwh).toBeCloseTo(921.3)
    expect(bars[11]?.yield_kwh).toBeCloseTo(446)
    expect(bars.reduce((sum, bar) => sum + bar.yield_kwh, 0)).toBeCloseTo(3921.0 - 2553.7)
    expect(yieldBeforeFirstReading(items, dayAnchor, TZ)).toEqual({ kwh: 2553.7, at: '10:00' })
  })

  it('has nothing before the first reading when the day starts at zero', () => {
    const items = [
      { observed_at: '2026-09-29T00:30:00.000Z', daily_yield_kwh: 0 },
      { observed_at: '2026-09-29T01:30:00.000Z', daily_yield_kwh: 4 },
    ]
    const dayAnchor = new Date('2026-09-29T05:35:00.000Z')
    expect(yieldBeforeFirstReading(items, dayAnchor, TZ)).toBeNull()
    expect(hourlyYieldBars(items, dayAnchor, TZ)[7]?.yield_kwh).toBe(4)
  })

  it('returns zero bars when there are no readings on that day', () => {
    const bars = hourlyYieldBars([], new Date('2026-10-22T12:05:00.000Z'), TZ)
    expect(bars).toHaveLength(24)
    expect(hasYieldChartData(bars)).toBe(false)
  })

  it('plots active power for the same local day', () => {
    const points = powerTrendPoints(
      [
        { observed_at: '2026-10-21T12:00:00.000Z', active_power_kw: 9 },
        { observed_at: '2026-10-22T02:30:00.000Z', active_power_kw: 8 },
        { observed_at: '2026-10-22T03:30:00.000Z', active_power_kw: null },
        { observed_at: '2026-10-22T12:05:00.000Z', active_power_kw: 12.5 },
      ],
      new Date('2026-10-22T12:05:00.000Z'),
      TZ,
    )
    expect(points.map((point) => point.power_kw)).toEqual([8, 12.5])
    expect(points[0]?.label).toBe('08:00')
    expect(points[1]?.label).toBe('17:35')
    expect(points.map((point) => point.minute)).toEqual([480, 1055])
  })
})

describe('month and year yield', () => {
  it('builds the half-open date range of the month or year', () => {
    expect(yieldPeriodRange('month', 2026, 9)).toEqual({ from: '2026-09-01', to: '2026-10-01' })
    expect(yieldPeriodRange('month', 2026, 12)).toEqual({ from: '2026-12-01', to: '2027-01-01' })
    expect(yieldPeriodRange('year', 2026, 9)).toEqual({ from: '2026-01-01', to: '2027-01-01' })
  })

  it('draws one bar per day of the month and zero for a day without readings', () => {
    const bars = dailyYieldBars(
      [
        { date: '2026-09-28', yield_kwh: 11862.8 },
        { date: '2026-09-29', yield_kwh: 3921 },
        { date: '2026-10-01', yield_kwh: 50 },
      ],
      2026,
      9,
    )
    expect(bars).toHaveLength(30)
    expect(bars[0]).toEqual({ label: '1', yield_kwh: 0 })
    expect(bars[27]).toEqual({ label: '28', yield_kwh: 11862.8 })
    expect(bars[28]).toEqual({ label: '29', yield_kwh: 3921 })
    expect(dailyYieldBars([], 2028, 2)).toHaveLength(29)
  })

  it('sums the daily yields of each month for the year view', () => {
    const bars = monthlyYieldBars(
      [
        { date: '2026-09-28', yield_kwh: 100 },
        { date: '2026-09-29', yield_kwh: 50.5 },
        { date: '2026-10-06', yield_kwh: 20 },
        { date: '2025-09-01', yield_kwh: 999 },
      ],
      2026,
    )
    expect(bars.map((bar) => bar.label)).toEqual([
      'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
    ])
    expect(bars[8]?.yield_kwh).toBeCloseTo(150.5)
    expect(bars[9]?.yield_kwh).toBe(20)
    expect(bars[0]?.yield_kwh).toBe(0)
  })

  it('names the missing daily-yield route for a stale backend', () => {
    expect(dailyYieldErrorMessage(new ApiError(404, 'not_found', 'Not Found'))).toBe(DAILY_YIELD_ROUTE_MISSING)
    expect(dailyYieldErrorMessage(new ApiError(404, 'not_found', 'plant not found'))).toBe('plant not found')
  })
})

describe('plantHistoryErrorMessage', () => {
  it('names the missing route for a framework 404', () => {
    const error = new ApiError(404, 'not_found', 'Not Found')
    expect(isMissingRoute(error)).toBe(true)
    expect(plantHistoryErrorMessage(error, 'Could not load yield history')).toBe(PLANT_READINGS_ROUTE_MISSING)
  })

  it('keeps a domain 404 and other errors as the API said them', () => {
    const missingPlant = new ApiError(404, 'not_found', 'plant not found')
    expect(isMissingRoute(missingPlant)).toBe(false)
    expect(plantHistoryErrorMessage(missingPlant, 'x')).toBe('plant not found')
    expect(plantHistoryErrorMessage(new ApiError(403, 'forbidden', 'forbidden'), 'x')).toBe('forbidden')
  })
})
