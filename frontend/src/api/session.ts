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

function postToServiceWorker(message: 'pause-api-cache' | 'resume-api-cache'): void {
  if (typeof navigator === 'undefined') {
    return
  }
  navigator.serviceWorker?.controller?.postMessage(message)
}

const ACCESS_TOKEN_KEY = 'solaraim.access_token'
const EXPIRES_AT_KEY = 'solaraim.expires_at'
const CURRENT_USER_KEY = 'solaraim.current_user'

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

/**
 * Last `/auth/me` body for this tab's session, so permission checks still work
 * offline. It lives in sessionStorage next to the token and is only returned
 * while the token subject matches the user it was stored for.
 */
export function getCachedCurrentUser<T extends { id: string }>(): T | undefined {
  const subject = tokenSubject(accessToken)
  if (subject === null) {
    return undefined
  }
  const raw = sessionStorage.getItem(CURRENT_USER_KEY)
  if (raw === null) {
    return undefined
  }
  try {
    const parsed: unknown = JSON.parse(raw)
    if (typeof parsed !== 'object' || parsed === null || !('id' in parsed) || parsed.id !== subject) {
      return undefined
    }
    return parsed as T
  } catch {
    return undefined
  }
}

export function setCachedCurrentUser(user: { id: string }): void {
  if (tokenSubject(accessToken) !== user.id) {
    return
  }
  sessionStorage.setItem(CURRENT_USER_KEY, JSON.stringify(user))
}

export function setSession(token: string, expiresAtValue: string): void {
  const previous = tokenSubject(accessToken)
  const next = tokenSubject(token)
  if (previous !== next) {
    sessionStorage.removeItem(CURRENT_USER_KEY)
  }
  if (previous !== null && previous !== next) {
    postToServiceWorker('pause-api-cache')
    pauseQueryPersist()
    runQueryClientCleaner()
    resetRecentViews()
    scheduleForgetSubject(previous)
    enqueueCacheTask(async () => {
      resumeQueryPersist()
      postToServiceWorker('resume-api-cache')
    })
  } else {
    resumeQueryPersist()
    postToServiceWorker('resume-api-cache')
  }
  accessToken = token
  expiresAt = expiresAtValue
  sessionStorage.setItem(ACCESS_TOKEN_KEY, token)
  sessionStorage.setItem(EXPIRES_AT_KEY, expiresAtValue)
  emitSession()
}

export function clearSession(): void {
  const previous = tokenSubject(accessToken)
  postToServiceWorker('pause-api-cache')
  pauseQueryPersist()
  runQueryClientCleaner()
  accessToken = null
  expiresAt = null
  sessionStorage.removeItem(ACCESS_TOKEN_KEY)
  sessionStorage.removeItem(EXPIRES_AT_KEY)
  sessionStorage.removeItem(CURRENT_USER_KEY)
  clearLastFetch()
  resetRecentViews()
  if (previous !== null) {
    scheduleForgetAll()
  }
  emitSession()
}
