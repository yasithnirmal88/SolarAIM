interface TooltipEntry {
  readonly payload?: unknown
}

/** First payload row of a Recharts tooltip, typed by the caller. */
export function firstPayload<T>(payload: readonly TooltipEntry[] | undefined): T | null {
  const first = payload?.[0]?.payload
  return first === undefined || first === null ? null : (first as T)
}
