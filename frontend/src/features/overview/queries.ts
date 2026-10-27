import { useQuery } from '@tanstack/react-query'
import { apiPath, getJson } from '../../api/json.ts'
import type { components } from '../../api/schema.d.ts'
import { LIVE_REFETCH_INTERVAL_MS, isClientError, live, liveWindowRefetchInterval } from '../../lib/liveQuery.ts'
import {
  DAY_MS,
  HOUR_MS,
  lastHourRange,
  parseInstant,
  plantLocalCalendarDayRange,
  plantLocalDate,
  plantReadingsDayAnchor,
  windowEnd,
  windowEndsAtNow,
} from '../../lib/time.ts'
import { newestConfirmedAt, recentAlerts } from './overviewStats.ts'
import { yieldPeriodRange } from './yieldToday.ts'
import { YESTERDAY_TOLERANCE_MS } from './kpiTrend.ts'

export type PlantDetail = components['schemas']['PlantDetailResponse']
export type PlantReading = components['schemas']['PlantReadingResponse']
export type PlantReadingsPage = components['schemas']['Page_PlantReadingHistoryPoint_']
export type DailyYieldPage = components['schemas']['Page_DailyYieldPoint_']
export type EnvironmentPage = components['schemas']['Page_EnvironmentReadingPoint_']
export type FlagPage = components['schemas']['Page_FlagResponse_']
export type AlertPage = components['schemas']['Page_AlertResponse_']
export type AlertItem = components['schemas']['AlertResponse']
export type CyclePage = components['schemas']['Page_IngestionCycleResponse_']
export type CycleItem = components['schemas']['IngestionCycleResponse']
export type SourceHealth = components['schemas']['SourceHealthResponse']
export type RunCycleResponse = components['schemas']['RunCycleResponse']
export type RebuildBaselinesResponse = components['schemas']['RebuildBaselinesResponse']


export function plantQueryPrefix(plantId: string): readonly [string, string] {
  return ['plants', plantId]
}

export function usePlantDetail(plantId: string | null) {
  return useQuery({
    queryKey: plantQueryPrefix(plantId ?? 'none'),
    enabled: plantId !== null,
    ...live,
    queryFn: () => getJson<PlantDetail>(`/api/v1/plants/${plantId}`),
  })
}

export function usePlantReading(plantId: string | null) {
  return useQuery({
    queryKey: ['plants', plantId, 'plant-reading'],
    enabled: plantId !== null,
    ...live,
    queryFn: () => getJson<PlantReading>(`/api/v1/plants/${plantId}/plant-reading`),
  })
}

export function usePlantReadingsToday(plantId: string | null, timeZone: string) {
  const reading = usePlantReading(plantId)
  const anchorIso = reading.data?.observed_at ?? null
  const anchor = parseInstant(anchorIso)
  const readingSettled = reading.isSuccess || reading.isError
  const liveWindow = windowEndsAtNow(new Date(), anchor, DAY_MS)
  return useQuery({
    queryKey: ['plants', plantId, 'plant-readings', 'day', anchorIso, timeZone],
    enabled: plantId !== null && readingSettled && timeZone.length > 0,
    refetchInterval: liveWindowRefetchInterval(liveWindow),
    queryFn: () => {
      const now = new Date()
      const dayAnchor = plantReadingsDayAnchor(now, anchorIso)
      const range = plantLocalCalendarDayRange(dayAnchor, timeZone)
      return getJson<PlantReadingsPage>(
        apiPath(`/api/v1/plants/${plantId}/plant-readings`, { from: range.from, to: range.to }),
      )
    },
  })
}

/**
 * Daily yield for the plant-local month or year that contains the plant-readings day anchor.
 * Only fetched while that view is open.
 */
export function usePlantDailyYield(
  plantId: string | null,
  timeZone: string,
  period: 'month' | 'year',
  enabled: boolean,
) {
  const reading = usePlantReading(plantId)
  const anchorIso = reading.data?.observed_at ?? null
  const readingSettled = reading.isSuccess || reading.isError
  const dayAnchor = plantReadingsDayAnchor(new Date(), anchorIso)
  const local = plantLocalDate(dayAnchor, timeZone)
  const range = yieldPeriodRange(period, local.year, local.month)
  const liveWindow = windowEndsAtNow(new Date(), parseInstant(anchorIso), DAY_MS)
  const query = useQuery({
    queryKey: ['plants', plantId, 'daily-yield', range.from, range.to],
    enabled: enabled && plantId !== null && readingSettled && timeZone.length > 0,
    refetchInterval: liveWindowRefetchInterval(liveWindow),
    queryFn: () =>
      getJson<DailyYieldPage>(apiPath(`/api/v1/plants/${plantId}/daily-yield`, { from: range.from, to: range.to })),
  })
  return { ...query, year: local.year, month: local.month }
}

export function useRecentEnvironment(plantId: string | null) {
  const reading = usePlantReading(plantId)
  const anchorIso = reading.data?.observed_at ?? null
  const anchor = parseInstant(anchorIso)
  const readingSettled = reading.isSuccess || reading.isError
  const liveWindow = windowEndsAtNow(new Date(), anchor, HOUR_MS)
  return useQuery({
    queryKey: ['plants', plantId, 'environment', 'recent', anchorIso],
    enabled: plantId !== null && readingSettled,
    refetchInterval: liveWindowRefetchInterval(liveWindow),
    queryFn: () => {
      const range = lastHourRange(new Date(), anchor)
      return getJson<EnvironmentPage>(
        apiPath(`/api/v1/plants/${plantId}/environment`, { from: range.from, to: range.to }),
      )
    },
  })
}

export function useFlagCount(plantId: string | null) {
  return useQuery({
    queryKey: ['plants', plantId, 'flags', { limit: 1 }],
    enabled: plantId !== null,
    ...live,
    queryFn: () => getJson<FlagPage>(apiPath(`/api/v1/plants/${plantId}/flags`, { limit: 1 })),
  })
}

export function useAlertTimeline(plantId: string | null) {
  const reading = usePlantReading(plantId)
  const anchorIso = reading.data?.observed_at ?? null
  const readingSettled = reading.isSuccess || reading.isError
  return useQuery({
    queryKey: ['plants', plantId, 'alerts', { limit: 200, anchor: anchorIso }],
    enabled: plantId !== null && readingSettled,
    refetchInterval: (query) => {
      if (isClientError(query.state.error)) {
        return false
      }
      const now = new Date()
      const plantAnchor = parseInstant(anchorIso)
      if (plantAnchor !== null) {
        return windowEndsAtNow(now, plantAnchor, DAY_MS) ? LIVE_REFETCH_INTERVAL_MS : false
      }
      return query.state.data?.asOf == null ? LIVE_REFETCH_INTERVAL_MS : false
    },
    queryFn: async () => {
      const page = await getJson<AlertPage>(apiPath(`/api/v1/plants/${plantId}/alerts`, { limit: 200 }))
      const now = new Date()
      const anchor = parseInstant(anchorIso) ?? newestConfirmedAt(page.items)
      const end = windowEnd(now, anchor, DAY_MS)
      const result = recentAlerts(page.items, page.total, end.getTime())
      return { ...result, asOf: end.getTime() === now.getTime() ? null : end.toISOString() }
    },
  })
}

export function useAlertsByStatus(plantId: string | null, status: 'open' | 'acknowledged') {
  return useQuery({
    queryKey: ['plants', plantId, 'alerts', { status, limit: 200 }],
    enabled: plantId !== null,
    ...live,
    queryFn: () =>
      getJson<AlertPage>(apiPath(`/api/v1/plants/${plantId}/alerts`, { status, limit: 200 })),
  })
}

export function useRecentCycles(plantId: string | null) {
  return useQuery({
    queryKey: ['plants', plantId, 'cycles', { limit: 50 }],
    enabled: plantId !== null,
    ...live,
    queryFn: () => getJson<CyclePage>(apiPath(`/api/v1/plants/${plantId}/cycles`, { limit: 50 })),
  })
}

export function useSourceHealth() {
  return useQuery({
    queryKey: ['operations', 'source-health'],
    ...live,
    queryFn: () => getJson<SourceHealth>('/api/v1/operations/source-health'),
  })
}

/** Newest successful cycles, for the live/stale indicator. Polled with the other live queries. */
export function useSucceededCycles(plantId: string | null) {
  return useQuery({
    queryKey: ['plants', plantId, 'cycles', { status: 'succeeded', limit: 5 }],
    enabled: plantId !== null,
    ...live,
    queryFn: () =>
      getJson<CyclePage>(apiPath(`/api/v1/plants/${plantId}/cycles`, { status: 'succeeded', limit: 5 })),
  })
}

type ConfigurationCategoryResponse = components['schemas']['ConfigurationCategoryResponse']

/** Live ingestion interval in minutes (`cycle_interval_minutes`), or null until known. */
export function useIngestionIntervalMinutes(): number | null {
  const query = useQuery({
    queryKey: ['configuration', 'ingestion'],
    staleTime: 5 * 60_000,
    queryFn: () => getJson<ConfigurationCategoryResponse>('/api/v1/configuration/ingestion'),
  })
  const items: readonly { key: string; value: unknown }[] = Array.isArray(query.data?.items) ? query.data.items : []
  const value = items.find((item) => item.key === 'cycle_interval_minutes')?.value
  return typeof value === 'number' ? value : null
}

/** Stored plant readings around the same instant yesterday (latest observation minus 24 h). */
export function usePlantReadingsYesterday(plantId: string | null) {
  const reading = usePlantReading(plantId)
  const observedAt = reading.data?.observed_at ?? null
  const anchor = parseInstant(observedAt)
  return useQuery({
    queryKey: ['plants', plantId, 'plant-readings', 'yesterday', observedAt],
    enabled: plantId !== null && anchor !== null,
    staleTime: 5 * 60_000,
    queryFn: () => {
      const target = (anchor ?? new Date()).getTime() - DAY_MS
      return getJson<PlantReadingsPage>(
        apiPath(`/api/v1/plants/${plantId}/plant-readings`, {
          from: new Date(target - YESTERDAY_TOLERANCE_MS).toISOString(),
          to: new Date(target + YESTERDAY_TOLERANCE_MS).toISOString(),
        }),
      )
    },
  })
}

/**
 * Environment readings for the 24 h up to the latest plant observation (plus tolerance),
 * for today's sparklines and the same-time-yesterday comparison.
 */
export function useEnvironmentLastDay(plantId: string | null) {
  const reading = usePlantReading(plantId)
  const observedAt = reading.data?.observed_at ?? null
  const anchor = parseInstant(observedAt)
  const readingSettled = reading.isSuccess || reading.isError
  const liveWindow = windowEndsAtNow(new Date(), anchor, HOUR_MS)
  return useQuery({
    queryKey: ['plants', plantId, 'environment', 'last-day', observedAt],
    enabled: plantId !== null && readingSettled,
    refetchInterval: liveWindowRefetchInterval(liveWindow),
    queryFn: () => {
      const end = windowEnd(new Date(), anchor, HOUR_MS).getTime()
      return getJson<EnvironmentPage>(
        apiPath(`/api/v1/plants/${plantId}/environment`, {
          from: new Date(end - DAY_MS - YESTERDAY_TOLERANCE_MS).toISOString(),
          to: new Date(end + 1000).toISOString(),
        }),
      )
    },
  })
}
