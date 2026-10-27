import { describe, expect, it } from 'vitest'
import { formatAge, lastSuccessfulFinish, liveness, livenessLabel, staleAfterMs } from './liveness.ts'

const finished = '2026-10-27T14:00:00.000Z'
const at = Date.parse(finished)

describe('liveness', () => {
  it('counts up from the real finish time of the last successful cycle', () => {
    const state = liveness({ offline: false, lastSuccessAt: finished, nowMs: at + 12_000, intervalMinutes: 10 })
    expect(state).toEqual({ kind: 'live', ageMs: 12_000, staleAfterMs: 20 * 60_000 })
    expect(livenessLabel(state)).toBe('Live · updated 12 s ago')
    const later = liveness({ offline: false, lastSuccessAt: finished, nowMs: at + 13_000, intervalMinutes: 10 })
    expect(livenessLabel(later)).toBe('Live · updated 13 s ago')
  })

  it('resets when a newer cycle arrives', () => {
    const now = at + 9 * 60_000
    expect(livenessLabel(liveness({ offline: false, lastSuccessAt: finished, nowMs: now, intervalMinutes: 10 }))).toBe(
      'Live · updated 9 min ago',
    )
    const newer = new Date(now - 3_000).toISOString()
    expect(livenessLabel(liveness({ offline: false, lastSuccessAt: newer, nowMs: now, intervalMinutes: 10 }))).toBe(
      'Live · updated 3 s ago',
    )
  })

  it('turns stale after two ingestion intervals without a new cycle', () => {
    const edge = liveness({ offline: false, lastSuccessAt: finished, nowMs: at + 20 * 60_000, intervalMinutes: 10 })
    expect(edge.kind).toBe('live')
    const stale = liveness({ offline: false, lastSuccessAt: finished, nowMs: at + 20 * 60_000 + 1, intervalMinutes: 10 })
    expect(stale.kind).toBe('stale')
    expect(livenessLabel(liveness({ offline: false, lastSuccessAt: finished, nowMs: at + 4 * 3_600_000, intervalMinutes: 10 }))).toBe(
      'Stale · last data 4 h ago',
    )
  })

  it('follows the configured interval and falls back to 10 minutes', () => {
    expect(staleAfterMs(5)).toBe(10 * 60_000)
    expect(staleAfterMs(null)).toBe(20 * 60_000)
    expect(staleAfterMs(0)).toBe(20 * 60_000)
    const fiveMinute = liveness({ offline: false, lastSuccessAt: finished, nowMs: at + 11 * 60_000, intervalMinutes: 5 })
    expect(fiveMinute.kind).toBe('stale')
  })

  it('shows offline before anything else, and no data when no cycle succeeded', () => {
    expect(liveness({ offline: true, lastSuccessAt: finished, nowMs: at, intervalMinutes: 10 })).toEqual({ kind: 'offline' })
    expect(livenessLabel(liveness({ offline: false, lastSuccessAt: null, nowMs: at, intervalMinutes: 10 }))).toBe('No data yet')
    expect(liveness({ offline: false, lastSuccessAt: 'not a time', nowMs: at, intervalMinutes: 10 }).kind).toBe('unknown')
  })

  it('never shows a negative age when the browser clock is behind', () => {
    expect(livenessLabel(liveness({ offline: false, lastSuccessAt: finished, nowMs: at - 5_000, intervalMinutes: 10 }))).toBe(
      'Live · updated 0 s ago',
    )
  })
})

describe('formatAge', () => {
  it('formats seconds, minutes, hours and days', () => {
    expect(formatAge(59_999)).toBe('59 s')
    expect(formatAge(60_000)).toBe('1 min')
    expect(formatAge(3_600_000)).toBe('1 h')
    expect(formatAge(3_900_000)).toBe('1 h 5 min')
    expect(formatAge(26 * 3_600_000)).toBe('1 d 2 h')
  })
})

describe('lastSuccessfulFinish', () => {
  it('takes the newest finish of a succeeded cycle and ignores running, partial and failed ones', () => {
    expect(
      lastSuccessfulFinish([
        { status: 'succeeded', finished_at: '2026-10-27T13:50:00Z' },
        { status: 'failed', finished_at: '2026-10-27T14:10:00Z' },
        { status: 'running', finished_at: null },
        { status: 'succeeded', finished_at: '2026-10-27T14:00:00Z' },
      ]),
    ).toBe('2026-10-27T14:00:00Z')
    expect(lastSuccessfulFinish([])).toBeNull()
    expect(lastSuccessfulFinish(undefined)).toBeNull()
  })
})
