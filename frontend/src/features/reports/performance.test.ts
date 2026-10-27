import { describe, expect, it } from 'vitest'
import { performanceFixture } from './fixtures.ts'
import { addDaysIso, formatNumber, formatPercent, isIsoDay, plantTodayIso, stringTotals, summarise, weekStartIso } from './performance.ts'

describe('performance helpers', () => {
  it('finds the Monday of a week and steps days across months', () => {
    expect(weekStartIso('2026-10-28')).toBe('2026-10-26')
    expect(weekStartIso('2026-10-26')).toBe('2026-10-26')
    expect(weekStartIso('2026-11-01')).toBe('2026-10-26')
    expect(addDaysIso('2026-10-30', 3)).toBe('2026-11-02')
    expect(addDaysIso('2026-03-01', -1)).toBe('2026-02-28')
  })

  it('reads the plant-local day, not the browser day', () => {
    const lateUtc = new Date('2026-10-27T20:00:00Z')
    expect(plantTodayIso(lateUtc, 'Asia/Colombo')).toBe('2026-10-28')
    expect(plantTodayIso(lateUtc, 'UTC')).toBe('2026-10-27')
  })

  it('validates days and formats missing values as a dash', () => {
    expect(isIsoDay('2026-10-28')).toBe(true)
    expect(isIsoDay('28/10/2026')).toBe(false)
    expect(formatNumber(null, 1)).toBe('—')
    expect(formatNumber(1234.56, 1)).toBe('1,234.6')
    expect(formatPercent(undefined)).toBe('—')
    expect(formatPercent(0.812)).toBe('81.2 %')
  })

  it('sums the period and weights PR by energy only where it was computed', () => {
    const unset = summarise(performanceFixture())
    expect(unset.pr).toBeNull()
    expect(unset.lostKwh).toBe(12.5)
    expect(unset.lostLkr).toBeNull()
    expect(unset.yieldKwh).toBe(7500)
    const set = summarise(performanceFixture({ tariff_lkr_per_kwh: 40, dc_capacity_kwp: 1000 }))
    expect(set.pr).toBeCloseTo(7500 / (1000 * 9.5))
    expect(set.lostLkr).toBe(500)
  })

  it('totals lost energy per string across days', () => {
    const report = performanceFixture({ tariff_lkr_per_kwh: 40 })
    const [first] = report.days
    const doubled = { ...report, days: [first, { ...first, date: '2026-10-20' }] }
    expect(stringTotals(doubled)).toEqual([
      {
        stringId: 's-low',
        inverterCode: 'inv-01',
        stringCode: 'pv-07',
        lostKwh: 25,
        lostLkr: 1000,
        lowMinutes: 480,
        days: 2,
        worstRatio: 0.1,
      },
    ])
  })
})
