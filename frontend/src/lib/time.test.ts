import { describe, expect, it } from 'vitest'
import { dateTimeLocalInZone, formatClockInTimeZone, formatInTimeZone, plantLocalToOffsetIso } from './time.ts'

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
})
