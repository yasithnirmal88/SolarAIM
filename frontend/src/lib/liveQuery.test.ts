import { describe, expect, it } from 'vitest'
import { ApiError } from '../api/client.ts'
import {
  LIVE_REFETCH_INTERVAL_MS,
  isClientError,
  liveRefetchInterval,
  liveWindowRefetchInterval,
  shouldRetryQuery,
} from './liveQuery.ts'

const forbidden = new ApiError(403, 'forbidden', 'forbidden')
const missing = new ApiError(404, 'not_found', 'Not Found')
const serverError = new ApiError(500, 'internal_error', 'boom')

describe('query retry and polling on API errors', () => {
  it('treats 4xx as final except 408 and 429', () => {
    expect(isClientError(forbidden)).toBe(true)
    expect(isClientError(missing)).toBe(true)
    expect(isClientError(new ApiError(429, 'rate', 'slow down'))).toBe(false)
    expect(isClientError(new ApiError(408, 'timeout', 'timeout'))).toBe(false)
    expect(isClientError(serverError)).toBe(false)
    expect(isClientError(new TypeError('Failed to fetch'))).toBe(false)
  })

  it('never retries a 403', () => {
    // Regression: each 403 was retried three times, and each try toasted.
    expect(shouldRetryQuery(0, forbidden, false)).toBe(false)
    expect(shouldRetryQuery(0, missing, false)).toBe(false)
  })

  it('retries network and server failures up to three times while online', () => {
    expect(shouldRetryQuery(0, serverError, false)).toBe(true)
    expect(shouldRetryQuery(2, new TypeError('Failed to fetch'), false)).toBe(true)
    expect(shouldRetryQuery(3, serverError, false)).toBe(false)
    expect(shouldRetryQuery(0, serverError, true)).toBe(false)
  })

  it('stops live polling after a client error', () => {
    expect(liveRefetchInterval({ state: { error: null } })).toBe(LIVE_REFETCH_INTERVAL_MS)
    expect(liveRefetchInterval({ state: { error: forbidden } })).toBe(false)
    expect(liveRefetchInterval({ state: { error: serverError } })).toBe(LIVE_REFETCH_INTERVAL_MS)
    expect(liveWindowRefetchInterval(true)({ state: { error: forbidden } })).toBe(false)
    expect(liveWindowRefetchInterval(true)({ state: { error: null } })).toBe(LIVE_REFETCH_INTERVAL_MS)
    expect(liveWindowRefetchInterval(false)({ state: { error: null } })).toBe(false)
  })
})
