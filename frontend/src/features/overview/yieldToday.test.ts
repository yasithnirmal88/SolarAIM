import { describe, expect, it } from 'vitest'
import { hourlyYieldBars, hasYieldChartData, powerTrendPoints } from './yieldToday.ts'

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
