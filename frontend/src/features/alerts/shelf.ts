import { formatShortInTimeZone } from '../../lib/time.ts'

export const SHELVE_HOURS = 2

interface Shelvable {
  readonly shelved?: boolean
  readonly shelved_until?: string | null
}

/** Shelved only while `shelved_until` is in the future, so a shelf runs out on time. */
export function isShelved(alert: Shelvable, now: Date = new Date()): boolean {
  if (alert.shelved_until === undefined || alert.shelved_until === null) {
    return false
  }
  const until = Date.parse(alert.shelved_until)
  return Number.isFinite(until) && until > now.getTime()
}

export function shelvedText(alert: Shelvable, timeZone: string, now: Date = new Date()): string | null {
  if (!isShelved(alert, now) || alert.shelved_until === undefined || alert.shelved_until === null) {
    return null
  }
  return `Shelved until ${formatShortInTimeZone(alert.shelved_until, timeZone)}`
}
