const LAST_FETCH_KEY = 'solaraim.last_fetch_at'

type Listener = () => void

let offline = typeof navigator !== 'undefined' && navigator.onLine === false
let lastFetchAt: string | null = readStoredFetch()
const listeners = new Set<Listener>()

function readStoredFetch(): string | null {
  try {
    return sessionStorage.getItem(LAST_FETCH_KEY)
  } catch {
    return null
  }
}

function emit(): void {
  for (const listener of listeners) {
    listener()
  }
}

export function isOffline(): boolean {
  return offline
}

export function getLastFetchAt(): string | null {
  return lastFetchAt
}

export function subscribeConnectivity(listener: Listener): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

export function noteNetworkSuccess(at: Date = new Date()): void {
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    return
  }
  lastFetchAt = at.toISOString()
  try {
    sessionStorage.setItem(LAST_FETCH_KEY, lastFetchAt)
  } catch {
    // sessionStorage can be blocked. The banner still uses the memory value.
  }
  offline = false
  emit()
}

export function noteFetchFailure(): void {
  offline = true
  emit()
}

export function noteBrowserOffline(): void {
  offline = true
  emit()
}

export function noteBrowserOnline(): void {
  offline = false
  emit()
}

export function clearLastFetch(): void {
  lastFetchAt = null
  try {
    sessionStorage.removeItem(LAST_FETCH_KEY)
  } catch {
    // Ignore a blocked sessionStorage.
  }
  emit()
}

export function resetConnectivityState(): void {
  offline = typeof navigator !== 'undefined' && navigator.onLine === false
  lastFetchAt = null
  try {
    sessionStorage.removeItem(LAST_FETCH_KEY)
  } catch {
    // Ignore a blocked sessionStorage.
  }
  emit()
}
