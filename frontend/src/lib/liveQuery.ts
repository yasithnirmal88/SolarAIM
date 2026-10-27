import { ApiError } from '../api/client.ts'

/** Live plant, reading, flag, alert, cycle, and source-health queries. */
export const LIVE_REFETCH_INTERVAL_MS = 30_000

const RETRYABLE_CLIENT_STATUSES = new Set([408, 429])
const MAX_QUERY_RETRIES = 3

/**
 * A 4xx answer will not change by asking again (forbidden, not found,
 * validation). 408 and 429 are the exceptions. Status 0 is the offline guard.
 */
export function isClientError(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    error.status >= 400 &&
    error.status < 500 &&
    !RETRYABLE_CLIENT_STATUSES.has(error.status)
  )
}

/** Default query retry: network and 5xx failures only, never offline. */
export function shouldRetryQuery(failureCount: number, error: unknown, offline: boolean): boolean {
  if (offline || isClientError(error)) {
    return false
  }
  return failureCount < MAX_QUERY_RETRIES
}

interface QueryWithError {
  readonly state: { readonly error: unknown }
}

/** Poll every 30 s until the API answers with a client error, then stop. */
export function liveRefetchInterval(query: QueryWithError): number | false {
  return isClientError(query.state.error) ? false : LIVE_REFETCH_INTERVAL_MS
}

/** Same as `liveRefetchInterval`, but only while the window still ends at now. */
export function liveWindowRefetchInterval(liveWindow: boolean) {
  return (query: QueryWithError): number | false => (liveWindow ? liveRefetchInterval(query) : false)
}

export const live = { refetchInterval: liveRefetchInterval } as const
