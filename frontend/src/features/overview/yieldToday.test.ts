import { describe, expect, it } from 'vitest'
import { ApiError } from '../../api/client.ts'
import {
  PLANT_READINGS_ROUTE_MISSING,
  hasYieldChartData,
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

    expect(bars[8]?.yield_kwh).toBe(1.2)
    expect(bars[9]?.yield_kwh).toBe(1.8)
    expect(bars[10]?.yield_kwh).toBe(0)
    expect(hasYieldChartData(bars)).toBe(true)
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
