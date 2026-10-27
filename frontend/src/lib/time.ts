const MINUTE_MS = 60_000
export const HOUR_MS = 60 * MINUTE_MS

interface ZonedParts {
  year: number
  month: number
  day: number
  hour: number
  minute: number
  second: number
}

function partValue(parts: readonly Intl.DateTimeFormatPart[], type: Intl.DateTimeFormatPartTypes): number {
  const part = parts.find((item) => item.type === type)
  return part === undefined ? 0 : Number(part.value)
}

function zonedParts(instant: Date, timeZone: string): ZonedParts {
  const formatter = new Intl.DateTimeFormat('en-US', {
    timeZone,
    hourCycle: 'h23',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
  const parts = formatter.formatToParts(instant)
  let year = partValue(parts, 'year')
  let month = partValue(parts, 'month')
  let day = partValue(parts, 'day')
  let hour = partValue(parts, 'hour')
  const minute = partValue(parts, 'minute')
  const second = partValue(parts, 'second')
  if (hour === 24) {
    hour = 0
    const next = new Date(Date.UTC(year, month - 1, day + 1))
    year = next.getUTCFullYear()
    month = next.getUTCMonth() + 1
    day = next.getUTCDate()
  }
  return { year, month, day, hour, minute, second }
}

function offsetMsAt(instant: Date, timeZone: string): number {
  const parts = zonedParts(instant, timeZone)
  const asUtc = Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute, parts.second)
  return asUtc - instant.getTime()
}

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

export function isSamePlantLocalDay(instant: Date, dayAnchor: Date, timeZone: string): boolean {
  const left = zonedParts(instant, timeZone)
  const right = zonedParts(dayAnchor, timeZone)
  return left.year === right.year && left.month === right.month && left.day === right.day
}

/** Plant-local calendar date (month is 1-12) that contains `instant`. */
export function plantLocalDate(instant: Date, timeZone: string): { year: number; month: number; day: number } {
  const parts = zonedParts(instant, timeZone)
  return { year: parts.year, month: parts.month, day: parts.day }
}

/** Plant-local minutes since midnight, 0-1439. */
export function localMinuteOfDay(instant: Date, timeZone: string): number {
  const parts = zonedParts(instant, timeZone)
  return parts.hour * 60 + parts.minute
}

export function localHourInZone(instant: Date, timeZone: string): number {
  return zonedParts(instant, timeZone).hour
}

/** Half-open range for the plant-local calendar day that contains `dayAnchor`. */
export function plantLocalCalendarDayRange(
  dayAnchor: Date,
  timeZone: string,
): { from: string; to: string } {
  const parts = zonedParts(dayAnchor, timeZone)
  const from = plantLocalToOffsetIso(
    `${parts.year}-${pad(parts.month)}-${pad(parts.day)}T00:00`,
    timeZone,
  )
  const nextUtc = Date.UTC(parts.year, parts.month - 1, parts.day + 1)
  const next = new Date(nextUtc)
  const to = plantLocalToOffsetIso(
    `${next.getUTCFullYear()}-${pad(next.getUTCMonth() + 1)}-${pad(next.getUTCDate())}T00:00`,
    timeZone,
  )
  return { from, to }
}

export function formatClockInTimeZone(instant: Date, timeZone: string): string {
  if (Number.isNaN(instant.getTime())) {
    return '--:--'
  }
  try {
    return new Intl.DateTimeFormat('en-GB', {
      timeZone,
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
    }).format(instant)
  } catch {
    return '--:--'
  }
}

export function formatInTimeZone(iso: string, timeZone: string): string {
  const instant = new Date(iso)
  if (Number.isNaN(instant.getTime())) {
    return iso
  }
  try {
    return new Intl.DateTimeFormat('en-GB', {
      timeZone,
      year: 'numeric',
      month: 'short',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
      timeZoneName: 'short',
    }).format(instant)
  } catch {
    return instant.toISOString()
  }
}

/** Compact "06 Oct, 11:25" in the plant zone, for dense tables; pair it with the full form in a title. */
export function formatShortInTimeZone(iso: string, timeZone: string): string {
  const instant = new Date(iso)
  if (Number.isNaN(instant.getTime())) {
    return iso
  }
  try {
    return new Intl.DateTimeFormat('en-GB', {
      timeZone,
      month: 'short',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
    }).format(instant)
  } catch {
    return instant.toISOString()
  }
}

export function dateTimeLocalInZone(instant: Date, timeZone: string): string {
  const parts = zonedParts(instant, timeZone)
  return `${String(parts.year)}-${pad(parts.month)}-${pad(parts.day)}T${pad(parts.hour)}:${pad(parts.minute)}`
}

/** Wall time from datetime-local, interpreted in the plant timezone, as an offset timestamp. */
export function plantLocalToOffsetIso(localValue: string, timeZone: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(localValue)
  if (match === null) {
    throw new Error('Enter a date and time')
  }
  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  const hour = Number(match[4])
  const minute = Number(match[5])
  const second = Number(match[6] ?? '0')
  const wallAsUtc = Date.UTC(year, month - 1, day, hour, minute, second)
  let utcMs = wallAsUtc - offsetMsAt(new Date(wallAsUtc), timeZone)
  utcMs = wallAsUtc - offsetMsAt(new Date(utcMs), timeZone)
  const offset = offsetMsAt(new Date(utcMs), timeZone)
  const sign = offset >= 0 ? '+' : '-'
  const absolute = Math.abs(offset)
  const offsetHours = Math.floor(absolute / HOUR_MS)
  const offsetMinutes = Math.floor((absolute % HOUR_MS) / MINUTE_MS)
  return `${match[1]}-${match[2]}-${match[3]}T${pad(hour)}:${pad(minute)}:${pad(second)}${sign}${pad(offsetHours)}:${pad(offsetMinutes)}`
}

export const DAY_MS = 24 * HOUR_MS

export function parseInstant(iso: string | null | undefined): Date | null {
  if (iso == null || iso === '') {
    return null
  }
  const instant = new Date(iso)
  return Number.isNaN(instant.getTime()) ? null : instant
}

/**
 * End a window at `now` when `anchor` is inside it.
 * An older stored instant ends the window on that instant so replay data stays visible.
 */
export function windowEnd(now: Date, anchor: Date | null, windowMs: number): Date {
  if (anchor === null) {
    return now
  }
  if (now.getTime() - anchor.getTime() > windowMs) {
    return anchor
  }
  return now
}

export function windowEndsAtNow(now: Date, anchor: Date | null, windowMs: number): boolean {
  return windowEnd(now, anchor, windowMs).getTime() === now.getTime()
}

/** Calendar-day anchor for plant yield history while the latest reading is inside the live day window. */
export function plantReadingsDayAnchor(
  now: Date,
  observedAtIso: string | null | undefined,
): Date {
  return windowEnd(now, parseInstant(observedAtIso), DAY_MS)
}

export function lastHourRange(now: Date, anchor: Date | null = null): { from: string; to: string } {
  const end = windowEnd(now, anchor, HOUR_MS)
  return {
    from: new Date(end.getTime() - HOUR_MS).toISOString(),
    to: end.toISOString(),
  }
}
