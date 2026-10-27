import { describe, expect, it } from 'vitest'
import {
  dateTimeLocalInZone,
  formatClockInTimeZone,
  formatInTimeZone,
  lastHourRange,
  plantLocalToOffsetIso,
  plantReadingsDayAnchor,
  windowEndsAtNow,
} from './time.ts'

describe('plant time', () => {
  it('formats a UTC instant in Asia/Colombo', () => {
    expect(formatInTimeZone('2026-10-22T18:43:00Z', 'Asia/Colombo')).toContain('00:13')
  })

  it('sends a Colombo wall time with a +05:30 offset', () => {
    expect(plantLocalToOffsetIso('2026-10-23T00:30', 'Asia/Colombo')).toBe('2026-10-23T00:30:00+05:30')
  })

  it('sends a New York summer wall time with a -04:00 offset', () => {
    expect(plantLocalToOffsetIso('2026-07-01T12:00', 'America/New_York')).toBe('2026-07-01T12:00:00-04:00')
  })

  it('formats a clock as HH:MM in the plant timezone', () => {
    expect(formatClockInTimeZone(new Date('2026-10-22T18:43:00Z'), 'Asia/Colombo')).toBe('00:13')
  })

  it('builds a datetime-local value in the plant timezone', () => {
    expect(dateTimeLocalInZone(new Date('2026-10-22T18:43:00Z'), 'Asia/Colombo')).toBe('2026-10-23T00:13')
  })

  it('ends the last hour on a stale reading and keeps now when the reading is inside the hour', () => {
    const now = new Date('2026-10-27T08:00:00.000Z')
    const stale = new Date('2026-09-29T05:35:00.000Z')
    const staleRange = lastHourRange(now, stale)
    expect(staleRange.to).toBe('2026-09-29T05:35:00.000Z')
    expect(Date.parse(staleRange.to) - Date.parse(staleRange.from)).toBe(60 * 60 * 1000)
    expect(windowEndsAtNow(now, stale, 60 * 60 * 1000)).toBe(false)

    const recent = new Date('2026-10-27T07:40:00.000Z')
    const liveRange = lastHourRange(now, recent)
    expect(liveRange.to).toBe('2026-10-27T08:00:00.000Z')
    expect(Date.parse(liveRange.to) - Date.parse(liveRange.from)).toBe(60 * 60 * 1000)
    expect(windowEndsAtNow(now, recent, 60 * 60 * 1000)).toBe(true)
  })

  it('anchors plant yield day on now while the latest reading is inside the live day window', () => {
    const now = new Date('2026-10-28T02:00:00.000Z')
    const recentReading = '2026-10-27T20:00:00.000Z'
    expect(plantReadingsDayAnchor(now, recentReading).toISOString()).toBe(now.toISOString())
  })

  it('anchors plant yield day on the reading when replay mode is active', () => {
    const now = new Date('2026-10-28T02:00:00.000Z')
    const staleReading = '2026-09-29T05:35:00.000Z'
    expect(plantReadingsDayAnchor(now, staleReading).toISOString()).toBe(
      new Date(staleReading).toISOString(),
    )
  })
})
