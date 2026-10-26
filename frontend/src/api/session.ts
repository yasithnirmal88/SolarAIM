import { clearLastFetch } from '../lib/connectivity.ts'
import { runQueryClientCleaner } from '../lib/queryClientCleaner.ts'
import {
  enqueueCacheTask,
  pauseQueryPersist,
  resetRecentViews,
  resumeQueryPersist,
  scheduleForgetAll,
  scheduleForgetSubject,
} from '../lib/queryPersistence.ts'
import { tokenSubject } from '../lib/tokenSubject.ts'

const ACCESS_TOKEN_KEY = 'solaraim.access_token'
const EXPIRES_AT_KEY = 'solaraim.expires_at'

let accessToken: string | null = null
let expiresAt: string | null = null

const sessionListeners = new Set<() => void>()

export function subscribeSession(listener: () => void): () => void {
  sessionListeners.add(listener)
  return () => {
    sessionListeners.delete(listener)
  }
}

function emitSession(): void {
  for (const listener of sessionListeners) {
    listener()
  }
}

export function loadSession(): void {
  accessToken = sessionStorage.getItem(ACCESS_TOKEN_KEY)
  expiresAt = sessionStorage.getItem(EXPIRES_AT_KEY)
}

loadSession()

export function getAccessToken(): string | null {
  return accessToken
}

export function getExpiresAt(): string | null {
  return expiresAt
}

export function setSession(token: string, expiresAtValue: string): void {
  const previous = tokenSubject(accessToken)
  const next = tokenSubject(token)
  if (previous !== null && previous !== next) {
    pauseQueryPersist()
    runQueryClientCleaner()
    resetRecentViews()
    scheduleForgetSubject(previous)
    enqueueCacheTask(async () => {
      resumeQueryPersist()
    })
  } else {
    resumeQueryPersist()
  }
  accessToken = token
  expiresAt = expiresAtValue
  sessionStorage.setItem(ACCESS_TOKEN_KEY, token)
  sessionStorage.setItem(EXPIRES_AT_KEY, expiresAtValue)
  emitSession()
}

export function clearSession(): void {
  const previous = tokenSubject(accessToken)
  pauseQueryPersist()
  runQueryClientCleaner()
  accessToken = null
  expiresAt = null
  sessionStorage.removeItem(ACCESS_TOKEN_KEY)
  sessionStorage.removeItem(EXPIRES_AT_KEY)
  clearLastFetch()
  resetRecentViews()
  if (previous !== null) {
    scheduleForgetAll()
  }
  emitSession()
}
