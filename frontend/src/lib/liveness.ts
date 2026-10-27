/**
 * Live / stale state of the plant data, from the finish time of the last
 * successful ingestion cycle. Nothing here is hardcoded: the age is
 * `now - lastSuccessAt`, recomputed every second by the caller.
 */
export const DEFAULT_CYCLE_INTERVAL_MINUTES = 10
/** Data is stale when no new cycle arrived within this many ingestion intervals. */
export const STALE_AFTER_INTERVALS = 2

export type Liveness =
  | { readonly kind: 'offline' }
  | { readonly kind: 'unknown' }
  | { readonly kind: 'live'; readonly ageMs: number; readonly staleAfterMs: number }
  | { readonly kind: 'stale'; readonly ageMs: number; readonly staleAfterMs: number }

export interface LivenessInput {
  readonly offline: boolean
  /** ISO time the last successful cycle finished, or null when none has. */
  readonly lastSuccessAt: string | null
  readonly nowMs: number
  /** Ingestion interval in minutes; null falls back to the default. */
  readonly intervalMinutes: number | null
}

export function staleAfterMs(intervalMinutes: number | null): number {
  const minutes =
    intervalMinutes !== null && Number.isFinite(intervalMinutes) && intervalMinutes > 0
      ? intervalMinutes
      : DEFAULT_CYCLE_INTERVAL_MINUTES
  return minutes * STALE_AFTER_INTERVALS * 60_000
}

export function liveness({ offline, lastSuccessAt, nowMs, intervalMinutes }: LivenessInput): Liveness {
  if (offline) {
    return { kind: 'offline' }
  }
  const at = lastSuccessAt === null ? Number.NaN : Date.parse(lastSuccessAt)
  if (Number.isNaN(at)) {
    return { kind: 'unknown' }
  }
  // A clock slightly behind the server must not show a negative age.
  const ageMs = Math.max(0, nowMs - at)
  const limit = staleAfterMs(intervalMinutes)
  return ageMs > limit ? { kind: 'stale', ageMs, staleAfterMs: limit } : { kind: 'live', ageMs, staleAfterMs: limit }
}

/** "8 s", "4 min", "2 h 5 min", "3 d 4 h". */
export function formatAge(ageMs: number): string {
  const seconds = Math.floor(Math.max(0, ageMs) / 1000)
  if (seconds < 60) {
    return `${String(seconds)} s`
  }
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) {
    return `${String(minutes)} min`
  }
  const hours = Math.floor(minutes / 60)
  if (hours < 24) {
    const rest = minutes % 60
    return rest === 0 ? `${String(hours)} h` : `${String(hours)} h ${String(rest)} min`
  }
  const days = Math.floor(hours / 24)
  const restHours = hours % 24
  return restHours === 0 ? `${String(days)} d` : `${String(days)} d ${String(restHours)} h`
}

export function livenessLabel(state: Liveness): string {
  if (state.kind === 'offline') {
    return 'Offline'
  }
  if (state.kind === 'unknown') {
    return 'No data yet'
  }
  if (state.kind === 'live') {
    return `Live · updated ${formatAge(state.ageMs)} ago`
  }
  return `Stale · last data ${formatAge(state.ageMs)} ago`
}

/** Newest finish time among cycles (the list is ordered by window, not by finish). */
export function lastSuccessfulFinish(
  cycles: readonly { status: string; finished_at: string | null }[] | undefined,
): string | null {
  let best: string | null = null
  let bestMs = Number.NEGATIVE_INFINITY
  for (const cycle of cycles ?? []) {
    if (cycle.status !== 'succeeded' || cycle.finished_at === null) {
      continue
    }
    const ms = Date.parse(cycle.finished_at)
    if (!Number.isNaN(ms) && ms > bestMs) {
      bestMs = ms
      best = cycle.finished_at
    }
  }
  return best
}
