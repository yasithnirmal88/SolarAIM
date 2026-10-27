import { useIngestionIntervalMinutes, useSucceededCycles } from '../features/overview/queries.ts'
import { lastSuccessfulFinish, liveness, livenessLabel, staleAfterMs, formatAge } from '../lib/liveness.ts'
import { formatInTimeZone } from '../lib/time.ts'
import { useNow } from '../lib/useNow.ts'

/**
 * "Live · updated 12 s ago": counts up every second from the finish time of
 * the last successful ingestion cycle (GET /plants/{id}/cycles?status=succeeded).
 * Turns amber and stops pulsing once no cycle arrived within 2× the configured
 * ingestion interval. When the browser is offline the existing offline state shows.
 */
export function LiveIndicator({
  plantId,
  offline,
  timeZone,
}: {
  readonly plantId: string | null
  readonly offline: boolean
  readonly timeZone: string
}) {
  const cycles = useSucceededCycles(plantId)
  const intervalMinutes = useIngestionIntervalMinutes()
  const nowMs = useNow(1000)
  const lastSuccessAt = lastSuccessfulFinish(cycles.data?.items)
  const state = liveness({ offline, lastSuccessAt, nowMs, intervalMinutes })
  if (!offline && cycles.data === undefined) {
    return null
  }
  const title =
    lastSuccessAt === null
      ? 'No ingestion cycle has succeeded for this plant yet'
      : `Last successful ingestion cycle finished ${formatInTimeZone(lastSuccessAt, timeZone)}. ` +
        `Stale after ${formatAge(staleAfterMs(intervalMinutes))} without a new cycle.`
  return (
    <span className="aim-live" data-state={state.kind} title={offline ? undefined : title} aria-label={`Data freshness: ${livenessLabel(state)}`}>
      <span className="aim-live-dot" aria-hidden="true" />
      {livenessLabel(state)}
    </span>
  )
}
