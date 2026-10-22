import { useQuery } from '@tanstack/react-query'
import { apiPath, getJson } from '../../api/json.ts'
import type { components } from '../../api/schema.d.ts'
import { LIVE_REFETCH_INTERVAL_MS } from '../../lib/liveQuery.ts'
import { lastHourRange } from '../../lib/time.ts'
import { recentAlerts } from './overviewStats.ts'

export type PlantDetail = components['schemas']['PlantDetailResponse']
export type PlantReading = components['schemas']['PlantReadingResponse']
export type EnvironmentPage = components['schemas']['Page_EnvironmentReadingPoint_']
export type FlagPage = components['schemas']['Page_FlagResponse_']
export type AlertPage = components['schemas']['Page_AlertResponse_']
export type AlertItem = components['schemas']['AlertResponse']
export type CyclePage = components['schemas']['Page_IngestionCycleResponse_']
export type CycleItem = components['schemas']['IngestionCycleResponse']
export type SourceHealth = components['schemas']['SourceHealthResponse']
export type RunCycleResponse = components['schemas']['RunCycleResponse']
export type RebuildBaselinesResponse = components['schemas']['RebuildBaselinesResponse']

const live = { refetchInterval: LIVE_REFETCH_INTERVAL_MS } as const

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

export function useRecentEnvironment(plantId: string | null) {
  return useQuery({
    queryKey: ['plants', plantId, 'environment', 'recent'],
    enabled: plantId !== null,
    ...live,
    queryFn: () => {
      const range = lastHourRange(new Date())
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
  return useQuery({
    queryKey: ['plants', plantId, 'alerts', { limit: 200 }],
    enabled: plantId !== null,
    ...live,
    queryFn: async () => {
      const page = await getJson<AlertPage>(apiPath(`/api/v1/plants/${plantId}/alerts`, { limit: 200 }))
      return recentAlerts(page.items, page.total, Date.now())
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
