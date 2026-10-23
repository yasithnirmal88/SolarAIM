import type { QueryClient, QueryKey } from '@tanstack/react-query'
import type { components } from '../../api/schema.d.ts'

export type AlertItem = components['schemas']['AlertResponse']

export interface AlertCacheSnapshot {
  readonly entries: ReadonlyArray<readonly [QueryKey, unknown]>
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isAlertRecord(value: unknown): value is AlertItem & Record<string, unknown> {
  return (
    isRecord(value) &&
    typeof value.id === 'string' &&
    typeof value.string_id === 'string' &&
    typeof value.status === 'string'
  )
}

function isAlertQuery(queryKey: readonly unknown[], alertId: string, plantId: string | null): boolean {
  if (queryKey[0] === 'alerts' && queryKey[1] === alertId) {
    return true
  }
  return plantId !== null && queryKey[0] === 'plants' && queryKey[1] === plantId && queryKey[2] === 'alerts'
}

function mapAlertList(
  items: readonly unknown[],
  alertId: string,
  patch: Partial<AlertItem>,
): readonly unknown[] {
  let changed = false
  const next = items.map((item) => {
    if (!isAlertRecord(item) || item.id !== alertId) {
      return item
    }
    changed = true
    return { ...item, ...patch }
  })
  return changed ? next : items
}

/** Merge `patch` into every cached copy of this alert. Extra fields, including `timeline`, stay. */
export function mapAlertData(data: unknown, alertId: string, patch: Partial<AlertItem>): unknown {
  if (Array.isArray(data)) {
    return mapAlertList(data, alertId, patch)
  }
  if (!isRecord(data)) {
    return data
  }
  if (isAlertRecord(data)) {
    if (data.id !== alertId) {
      return data
    }
    return { ...data, ...patch }
  }
  if (Array.isArray(data.items)) {
    const items = mapAlertList(data.items, alertId, patch)
    return items === data.items ? data : { ...data, items }
  }
  if (Array.isArray(data.alerts)) {
    const alerts = mapAlertList(data.alerts, alertId, patch)
    return alerts === data.alerts ? data : { ...data, alerts }
  }
  return data
}

function cacheFilter(alertId: string, plantId: string | null) {
  return {
    predicate: (query: { queryKey: readonly unknown[] }) => isAlertQuery(query.queryKey, alertId, plantId),
  }
}

export async function beginAlertUpdate(
  queryClient: QueryClient,
  alertId: string,
  plantId: string | null,
  patch: Partial<AlertItem>,
): Promise<AlertCacheSnapshot> {
  const filter = cacheFilter(alertId, plantId)
  await queryClient.cancelQueries(filter)
  const entries = queryClient.getQueriesData(filter)
  for (const [key, data] of entries) {
    const next = mapAlertData(data, alertId, patch)
    if (next !== data) {
      queryClient.setQueryData(key, next)
    }
  }
  return { entries }
}

export function restoreAlertCache(queryClient: QueryClient, snapshot: AlertCacheSnapshot | undefined): void {
  if (snapshot === undefined) {
    return
  }
  for (const [key, data] of snapshot.entries) {
    queryClient.setQueryData(key, data)
  }
}

export function writeAlertResult(
  queryClient: QueryClient,
  alertId: string,
  plantId: string | null,
  alert: AlertItem,
): void {
  const entries = queryClient.getQueriesData(cacheFilter(alertId, plantId))
  for (const [key, data] of entries) {
    const next = mapAlertData(data, alertId, alert)
    if (next !== data) {
      queryClient.setQueryData(key, next)
    }
  }
}
