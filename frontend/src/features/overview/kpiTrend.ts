/**
 * KPI trend helpers: the same figure at the same time yesterday, and today's series for a sparkline.
 * Everything here comes from stored readings; nothing is estimated.
 */
import { DAY_MS, isSamePlantLocalDay } from '../../lib/time.ts'

/** Accept a stored point this far from the target instant (two default ingestion cycles). */
export const YESTERDAY_TOLERANCE_MS = 20 * 60_000

interface Observed {
  readonly observed_at: string
}

/** Value of the stored point nearest to `targetMs`, within `toleranceMs`, skipping nulls. */
export function valueNear<T extends Observed>(
  items: readonly T[] | undefined,
  pick: (item: T) => number | null,
  targetMs: number,
  toleranceMs: number = YESTERDAY_TOLERANCE_MS,
): number | null {
  let best: { distance: number; value: number } | null = null
  for (const item of items ?? []) {
    const value = pick(item)
    const at = Date.parse(item.observed_at)
    if (value === null || Number.isNaN(at)) {
      continue
    }
    const distance = Math.abs(at - targetMs)
    if (distance <= toleranceMs && (best === null || distance < best.distance)) {
      best = { distance, value }
    }
  }
  return best?.value ?? null
}

/** Instant 24 hours before a stored observation, or null when there is no observation. */
export function sameTimeYesterday(observedAtIso: string | null | undefined): number | null {
  if (observedAtIso == null) {
    return null
  }
  const at = Date.parse(observedAtIso)
  return Number.isNaN(at) ? null : at - DAY_MS
}

export type KpiDelta = { readonly kind: 'none' } | { readonly kind: 'value'; readonly diff: number }

export function kpiDelta(current: number | null | undefined, yesterday: number | null | undefined): KpiDelta {
  if (current == null || yesterday == null || !Number.isFinite(current) || !Number.isFinite(yesterday)) {
    return { kind: 'none' }
  }
  return { kind: 'value', diff: current - yesterday }
}

/** "▲ 12.3 kW", "▼ 0.4 °C", "= 0 kW"; "—" when yesterday is unavailable. */
export function formatDelta(delta: KpiDelta, format: (value: number) => string): string {
  if (delta.kind === 'none') {
    return '—'
  }
  const magnitude = format(Math.abs(delta.diff))
  if (delta.diff > 0) {
    return `▲ ${magnitude}`
  }
  if (delta.diff < 0) {
    return `▼ ${magnitude}`
  }
  return `= ${magnitude}`
}

/** Chronological non-null values on the plant-local day of `dayAnchor`, for a sparkline. */
export function daySeries<T extends Observed>(
  items: readonly T[] | undefined,
  pick: (item: T) => number | null,
  dayAnchor: Date,
  timeZone: string,
): number[] {
  return [...(items ?? [])]
    .map((item) => ({ at: Date.parse(item.observed_at), value: pick(item) }))
    .filter(
      (point): point is { at: number; value: number } =>
        point.value !== null && !Number.isNaN(point.at) && isSamePlantLocalDay(new Date(point.at), dayAnchor, timeZone),
    )
    .sort((left, right) => left.at - right.at)
    .map((point) => point.value)
}
