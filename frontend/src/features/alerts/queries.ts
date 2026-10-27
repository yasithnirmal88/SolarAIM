import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiPath, getJson, postJson } from '../../api/json.ts'
import type { components } from '../../api/schema.d.ts'
import { showApiError } from '../../lib/apiError.ts'
import { live } from '../../lib/liveQuery.ts'
import { beginAlertUpdate, restoreAlertCache, writeAlertResult, type AlertItem } from './alertCache.ts'

export type { AlertItem }
export type AlertDetail = components['schemas']['AlertDetailResponse']
export type NotificationHistory = components['schemas']['NotificationHistoryResponse']
export type FlagItem = components['schemas']['FlagResponse']
export type FlagPage = components['schemas']['Page_FlagResponse_']
export type AlertPage = components['schemas']['Page_AlertResponse_']
export type AlertGroup = components['schemas']['AlertGroupResponse']
export type AlertGroupPage = components['schemas']['Page_AlertGroupResponse_']
export type StringItem = components['schemas']['StringResponse']

export type AlertStatusFilter = 'all' | 'open' | 'acknowledged' | 'resolved'
export type AlertSeverityFilter = 'all' | 'high' | 'medium' | 'low'

const ALERT_LIST_LIMIT = 200

export function useFlagList(plantId: string | null) {
  return useQuery({
    queryKey: ['plants', plantId, 'flags', { limit: ALERT_LIST_LIMIT }],
    enabled: plantId !== null,
    ...live,
    queryFn: () =>
      getJson<FlagPage>(apiPath(`/api/v1/plants/${plantId}/flags`, { limit: ALERT_LIST_LIMIT })),
  })
}

/** `showShelved` false asks the API to hide shelved alerts. */
export function useAlertList(
  plantId: string | null,
  status: AlertStatusFilter,
  severity: AlertSeverityFilter,
  showShelved = true,
) {
  return useQuery({
    queryKey: ['plants', plantId, 'alerts', { status, severity, showShelved, limit: ALERT_LIST_LIMIT }],
    enabled: plantId !== null,
    ...live,
    queryFn: () =>
      getJson<AlertPage>(
        apiPath(`/api/v1/plants/${plantId}/alerts`, {
          limit: ALERT_LIST_LIMIT,
          status: status === 'all' ? undefined : status,
          severity: severity === 'all' ? undefined : severity,
          shelved: showShelved ? undefined : 'false',
        }),
      ),
  })
}

/** Alerts grouped by string and type. Filters apply before grouping. */
export function useAlertGroups(
  plantId: string | null,
  status: AlertStatusFilter,
  severity: AlertSeverityFilter,
  enabled = true,
) {
  return useQuery({
    queryKey: ['plants', plantId, 'alert-groups', { status, severity, limit: ALERT_LIST_LIMIT }],
    enabled: plantId !== null && enabled,
    ...live,
    queryFn: () =>
      getJson<AlertGroupPage>(
        apiPath(`/api/v1/plants/${plantId}/alert-groups`, {
          limit: ALERT_LIST_LIMIT,
          status: status === 'all' ? undefined : status,
          severity: severity === 'all' ? undefined : severity,
        }),
      ),
  })
}

/** Shelve for 2 h, or unshelve. Writes the result into every cached copy and refreshes lists. */
export function useShelveAlert(alertId: string | null, plantId: string | null) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (action: 'shelve' | 'unshelve') => {
      if (alertId === null) {
        throw new Error('Missing alert')
      }
      return postJson<AlertItem>(`/api/v1/alerts/${alertId}/${action}`)
    },
    onError: (error, action) => {
      notifyFailure(error, action === 'shelve' ? 'Could not shelve the alert' : 'Could not unshelve the alert')
    },
    onSuccess: async (updated) => {
      if (alertId === null) {
        return
      }
      writeAlertResult(queryClient, alertId, plantId, updated)
      if (plantId !== null) {
        await queryClient.invalidateQueries({ queryKey: ['plants', plantId, 'alerts'] })
        await queryClient.invalidateQueries({ queryKey: ['plants', plantId, 'alert-groups'] })
      }
    },
  })
}

export function useAlertDetail(alertId: string | null) {
  return useQuery({
    queryKey: ['alerts', alertId],
    enabled: alertId !== null,
    ...live,
    queryFn: () => getJson<AlertDetail>(`/api/v1/alerts/${alertId}`),
  })
}

export function useAlertNotifications(alertId: string | null, alertLoaded = true) {
  return useQuery({
    queryKey: ['alerts', alertId, 'notifications'],
    enabled: alertId !== null && alertLoaded,
    ...live,
    queryFn: () => getJson<NotificationHistory>(`/api/v1/alerts/${alertId}/notifications`),
  })
}

export function useStringCodes(stringIds: readonly string[]): ReadonlyMap<string, string> {
  const queries = useQueries({
    queries: stringIds.map((stringId) => ({
      queryKey: ['strings', stringId],
      queryFn: () => getJson<StringItem>(`/api/v1/strings/${stringId}`),
    })),
  })
  const codes = new Map<string, string>()
  stringIds.forEach((stringId, index) => {
    const code = queries[index]?.data?.code
    if (code !== undefined && code !== '') {
      codes.set(stringId, code)
    }
  })
  return codes
}

function notifyFailure(error: unknown, fallback: string): void {
  showApiError(error, fallback)
}

export function useAcknowledgeAlert(alertId: string | null, plantId: string | null) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => {
      if (alertId === null) {
        throw new Error('Missing alert')
      }
      return postJson<AlertItem>(`/api/v1/alerts/${alertId}/acknowledge`)
    },
    onMutate: () => {
      if (alertId === null) {
        return undefined
      }
      return beginAlertUpdate(queryClient, alertId, plantId, {
        status: 'acknowledged',
        acknowledged_at: new Date().toISOString(),
      })
    },
    onError: (error, _variables, context) => {
      restoreAlertCache(queryClient, context)
      notifyFailure(error, 'Could not acknowledge the alert')
    },
    onSuccess: (updated) => {
      if (alertId === null) {
        return
      }
      writeAlertResult(queryClient, alertId, plantId, updated)
    },
  })
}

/**
 * Bulk acknowledge: loops the existing per-alert acknowledge endpoint, one request
 * at a time, and writes each result into the cache. Returns how many failed.
 */
export function useBulkAcknowledge(plantId: string | null) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (alertIds: readonly string[]) => {
      let failed = 0
      let lastError: unknown = null
      for (const alertId of alertIds) {
        try {
          const updated = await postJson<AlertItem>(`/api/v1/alerts/${alertId}/acknowledge`)
          writeAlertResult(queryClient, alertId, plantId, updated)
        } catch (error) {
          failed += 1
          lastError = error
        }
      }
      if (failed > 0) {
        notifyFailure(lastError, `Could not acknowledge ${failed} of ${alertIds.length} alerts`)
      }
      return { failed }
    },
  })
}

export function useResolveAlert(alertId: string | null, plantId: string | null) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (note: string) => {
      if (alertId === null) {
        throw new Error('Missing alert')
      }
      return postJson<AlertItem>(`/api/v1/alerts/${alertId}/resolve`, { note })
    },
    onMutate: (note) => {
      if (alertId === null) {
        return undefined
      }
      return beginAlertUpdate(queryClient, alertId, plantId, {
        status: 'resolved',
        resolved_at: new Date().toISOString(),
        resolution_note: note,
      })
    },
    onError: (error, _variables, context) => {
      restoreAlertCache(queryClient, context)
      notifyFailure(error, 'Could not resolve the alert')
    },
    onSuccess: (updated) => {
      if (alertId === null) {
        return
      }
      writeAlertResult(queryClient, alertId, plantId, updated)
    },
  })
}
