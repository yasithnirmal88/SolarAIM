import { describe, expect, it } from 'vitest'
import { daySeries, formatDelta, kpiDelta, sameTimeYesterday, valueNear } from './kpiTrend.ts'

const rows = [
  { observed_at: '2026-10-26T10:00:00Z', v: 10 },
  { observed_at: '2026-10-26T10:10:00Z', v: null },
  { observed_at: '2026-10-26T10:20:00Z', v: 30 },
]

describe('kpiTrend', () => {
  it('picks the nearest non-null value within tolerance', () => {
    const target = Date.parse('2026-10-26T10:08:00Z')
    expect(valueNear(rows, (row) => row.v, target)).toBe(10)
    expect(valueNear(rows, (row) => row.v, Date.parse('2026-10-26T10:17:00Z'))).toBe(30)
  })

  it('returns null when nothing is close enough', () => {
    expect(valueNear(rows, (row) => row.v, Date.parse('2026-10-26T12:00:00Z'))).toBeNull()
    expect(valueNear(undefined, (_row: { observed_at: string }) => 1, 0)).toBeNull()
  })

  it('computes the instant 24 h before an observation', () => {
    expect(sameTimeYesterday('2026-10-27T10:00:00Z')).toBe(Date.parse('2026-10-26T10:00:00Z'))
    expect(sameTimeYesterday(null)).toBeNull()
    expect(sameTimeYesterday('nope')).toBeNull()
  })

  it('formats deltas with direction and a dash when yesterday is missing', () => {
    const format = (value: number) => `${value.toFixed(1)} kW`
    expect(formatDelta(kpiDelta(12, 10), format)).toBe('▲ 2.0 kW')
    expect(formatDelta(kpiDelta(8, 10), format)).toBe('▼ 2.0 kW')
    expect(formatDelta(kpiDelta(10, 10), format)).toBe('= 0.0 kW')
    expect(formatDelta(kpiDelta(10, null), format)).toBe('—')
    expect(formatDelta(kpiDelta(null, 10), format)).toBe('—')
  })

  it('builds a chronological same-day series', () => {
    const items = [
      { observed_at: '2026-10-27T08:00:00Z', v: 2 },
      { observed_at: '2026-10-27T06:00:00Z', v: 1 },
      { observed_at: '2026-10-26T08:00:00Z', v: 9 },
      { observed_at: '2026-10-27T07:00:00Z', v: null },
    ]
    expect(daySeries(items, (item) => item.v, new Date('2026-10-27T12:00:00Z'), 'UTC')).toEqual([1, 2])
  })
})
