import { createAsyncStoragePersister } from '@tanstack/query-async-storage-persister'
import type { Persister } from '@tanstack/react-query-persist-client'
import { clear, del, get, set } from 'idb-keyval'
import { API_RUNTIME_CACHE } from './apiCache.ts'
import { rememberStringId, STRING_DETAIL_BUDGET } from './persistenceBudget.ts'

export const QUERY_MAX_AGE_MS = 24 * 60 * 60 * 1000

let persistWrites = true
let cacheQueue: Promise<void> = Promise.resolve()

const stringsBySubject = new Map<string, readonly string[]>()
const invertersBySubject = new Map<string, readonly string[]>()

export function queryStorageKey(subject: string): string {
  return `solaraim.query.${subject}`
}

function stringsKey(subject: string): string {
  return `solaraim.recent-strings.${subject}`
}

function invertersKey(subject: string): string {
  return `solaraim.recent-inverters.${subject}`
}

export function pauseQueryPersist(): void {
  persistWrites = false
}

export function resumeQueryPersist(): void {
  persistWrites = true
}

function enqueue<T>(task: () => Promise<T>): Promise<T> {
  const run = cacheQueue.then(task, task)
  cacheQueue = run.then(
    () => undefined,
    () => undefined,
  )
  return run
}

export function enqueueCacheTask(task: () => Promise<void>): void {
  void enqueue(task)
}

export function recentStringIds(subject: string): readonly string[] {
  return stringsBySubject.get(subject) ?? []
}

export function recentInverterIds(subject: string): readonly string[] {
  return invertersBySubject.get(subject) ?? []
}

export function resetRecentViews(): void {
  stringsBySubject.clear()
  invertersBySubject.clear()
}

function idList(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return []
  }
  return value.filter((item): item is string => typeof item === 'string' && item !== '').slice(0, STRING_DETAIL_BUDGET)
}

export function rememberStringView(subject: string, stringId: string): void {
  const next = rememberStringId(recentStringIds(subject), stringId)
  stringsBySubject.set(subject, next)
  enqueueCacheTask(async () => {
    try {
      await set(stringsKey(subject), next)
    } catch {
      // IndexedDB can be missing in tests.
    }
  })
}

export function rememberInverterView(subject: string, inverterId: string): void {
  const next = rememberStringId(recentInverterIds(subject), inverterId)
  invertersBySubject.set(subject, next)
  enqueueCacheTask(async () => {
    try {
      await set(invertersKey(subject), next)
    } catch {
      // IndexedDB can be missing in tests.
    }
  })
}

export async function loadRecentViews(subject: string): Promise<void> {
  await enqueue(async () => {
    try {
      const [strings, inverters] = await Promise.all([get(stringsKey(subject)), get(invertersKey(subject))])
      stringsBySubject.set(subject, idList(strings))
      invertersBySubject.set(subject, idList(inverters))
    } catch {
      if (!stringsBySubject.has(subject)) {
        stringsBySubject.set(subject, [])
      }
      if (!invertersBySubject.has(subject)) {
        invertersBySubject.set(subject, [])
      }
    }
  })
}

async function deleteApiCache(): Promise<void> {
  if (typeof caches === 'undefined') {
    return
  }
  try {
    await caches.delete(API_RUNTIME_CACHE)
  } catch {
    // Cache Storage is unavailable.
  }
}

async function forgetSubjectStores(subject: string): Promise<void> {
  stringsBySubject.delete(subject)
  invertersBySubject.delete(subject)
  try {
    await del(queryStorageKey(subject))
    await del(stringsKey(subject))
    await del(invertersKey(subject))
  } catch {
    // IndexedDB is unavailable.
  }
  await deleteApiCache()
}

async function forgetAllStores(): Promise<void> {
  resetRecentViews()
  try {
    await clear()
  } catch {
    // IndexedDB is unavailable.
  }
  await deleteApiCache()
}

export function scheduleForgetSubject(subject: string): void {
  enqueueCacheTask(() => forgetSubjectStores(subject))
}

export function scheduleForgetAll(): void {
  enqueueCacheTask(() => forgetAllStores())
}

export async function flushCacheQueue(): Promise<void> {
  let pending = cacheQueue
  for (;;) {
    await pending
    if (pending === cacheQueue) {
      return
    }
    pending = cacheQueue
  }
}

const storage = {
  async getItem(key: string): Promise<string | null> {
    return enqueue(async () => {
      try {
        const value = await get(key)
        return typeof value === 'string' ? value : null
      } catch {
        return null
      }
    })
  },
  async setItem(key: string, value: string): Promise<void> {
    await enqueue(async () => {
      if (!persistWrites) {
        return
      }
      try {
        await set(key, value)
      } catch {
        // IndexedDB is unavailable.
      }
    })
  },
  async removeItem(key: string): Promise<void> {
    await enqueue(async () => {
      try {
        await del(key)
      } catch {
        // IndexedDB is unavailable.
      }
    })
  },
}

export function createUserPersister(subject: string): Persister {
  return createAsyncStoragePersister({
    key: queryStorageKey(subject),
    storage,
    throttleTime: 1000,
  })
}
