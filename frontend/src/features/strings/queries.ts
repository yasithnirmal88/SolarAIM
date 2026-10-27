import { useQueries, useQuery } from '@tanstack/react-query'
import { apiPath, getJson } from '../../api/json.ts'
import type { components } from '../../api/schema.d.ts'
import { live, liveWindowRefetchInterval } from '../../lib/liveQuery.ts'
import { parseInstant } from '../../lib/time.ts'
import { usePlantReading } from '../overview/queries.ts'
import {
  chartRange,
  chartRangeEndsAtNow,
  type ChartPreset,
} from './chartData.ts'
import {
  configNumber,
  DEFAULT_EVAL_MIN_IRRADIANCE_W_M2,
  DEFAULT_HIGH_CURRENT_RATIO,
  DEFAULT_LOW_CURRENT_RATIO,
  DEFAULT_STALE_TOLERANCE_MINUTES,
  DEFAULT_ZERO_CURRENT_A,
} from './heatmap.ts'

export type InverterItem = components['schemas']['InverterResponse']
export type StringItem = components['schemas']['StringResponse']
export type LatestPage = components['schemas']['Page_LatestStringReading_']
export type LatestItem = components['schemas']['LatestStringReading']
export type StringSnapshot = components['schemas']['StringSnapshotResponse']
export type FlagItem = components['schemas']['FlagResponse']
export type AlertItem = components['schemas']['AlertResponse']
export type MaintenanceItem = components['schemas']['MaintenanceTaskResponse']
export type StringReadingPage = components['schemas']['Page_StringReadingPoint_']
export type EnvironmentPage = components['schemas']['Page_EnvironmentReadingPoint_']
export type EvaluationPage = components['schemas']['Page_EvaluationResponse_']
export type ConfigurationCategory = components['schemas']['ConfigurationCategoryResponse']

const PAGE_LIMIT = 200

interface ItemPage<T> {
  items: T[]
  total: number
}


async function fetchAll<T>(
  path: string,
  query: Record<string, string | number | undefined>,
): Promise<T[]> {
  const items: T[] = []
  let offset = 0
  let total = Number.POSITIVE_INFINITY
  while (offset < total) {
    const page = await getJson<ItemPage<T>>(
      apiPath(path, { ...query, limit: PAGE_LIMIT, offset }),
    )
    items.push(...page.items)
    total = page.total
    if (page.items.length === 0 || page.items.length < PAGE_LIMIT) {
      break
    }
    offset += page.items.length
  }
  return items
}

export function useInverters(plantId: string | null) {
  return useQuery({
    queryKey: ['plants', plantId, 'inverters'],
    enabled: plantId !== null,
    queryFn: () => getJson<InverterItem[]>(`/api/v1/plants/${plantId}/inverters`),
  })
}

export function useInverterStringLists(inverterIds: readonly string[]) {
  return useQueries({
    queries: inverterIds.map((inverterId) => ({
      queryKey: ['inverters', inverterId, 'strings'],
      queryFn: () => getJson<StringItem[]>(`/api/v1/inverters/${inverterId}/strings`),
    })),
  })
}

export function useLatestReadings(plantId: string | null) {
  return useQuery({
    queryKey: ['plants', plantId, 'latest'],
    enabled: plantId !== null,
    ...live,
    queryFn: () => getJson<LatestPage>(`/api/v1/plants/${plantId}/latest`),
  })
}

/** Latest values, or the last daylight cycle when the latest cannot be judged (night). */
export function useStringSnapshot(plantId: string | null) {
  return useQuery({
    queryKey: ['plants', plantId, 'string-snapshot'],
    enabled: plantId !== null,
    ...live,
    queryFn: () => getJson<StringSnapshot>(`/api/v1/plants/${plantId}/string-snapshot`),
  })
}

export function useFlags(plantId: string | null) {
  return useQuery({
    queryKey: ['plants', plantId, 'flags', 'all'],
    enabled: plantId !== null,
    ...live,
    queryFn: () => fetchAll<FlagItem>(`/api/v1/plants/${plantId}/flags`, {}),
  })
}

function useAlertsByStatus(plantId: string | null, status: 'open' | 'acknowledged') {
  return useQuery({
    queryKey: ['plants', plantId, 'alerts', { status, scope: 'all' }],
    enabled: plantId !== null,
    ...live,
    queryFn: () => fetchAll<AlertItem>(`/api/v1/plants/${plantId}/alerts`, { status }),
  })
}

export function useAlertBadges(plantId: string | null) {
  const open = useAlertsByStatus(plantId, 'open')
  const acknowledged = useAlertsByStatus(plantId, 'acknowledged')
  return {
    alerts: [...(open.data ?? []), ...(acknowledged.data ?? [])],
    isLoading: open.isLoading || acknowledged.isLoading,
    isSuccess: open.isSuccess && acknowledged.isSuccess,
    error: open.error ?? acknowledged.error,
  }
}

export function useDetectionThresholds() {
  const query = useQuery({
    queryKey: ['configuration', 'detection'],
    queryFn: () => getJson<ConfigurationCategory>('/api/v1/configuration/detection'),
  })
  const items = Array.isArray(query.data?.items) ? query.data.items : undefined
  return {
    low:
      items === undefined
        ? DEFAULT_LOW_CURRENT_RATIO
        : configNumber(items, 'low_current_ratio', DEFAULT_LOW_CURRENT_RATIO),
    high:
      items === undefined
        ? DEFAULT_HIGH_CURRENT_RATIO
        : configNumber(items, 'high_current_ratio', DEFAULT_HIGH_CURRENT_RATIO),
    zeroCurrentA:
      items === undefined ? DEFAULT_ZERO_CURRENT_A : configNumber(items, 'zero_current_a', DEFAULT_ZERO_CURRENT_A),
    minIrradianceWm2:
      items === undefined
        ? DEFAULT_EVAL_MIN_IRRADIANCE_W_M2
        : configNumber(items, 'eval_min_irradiance_w_m2', DEFAULT_EVAL_MIN_IRRADIANCE_W_M2),
    staleToleranceMinutes:
      items === undefined
        ? DEFAULT_STALE_TOLERANCE_MINUTES
        : configNumber(items, 'stale_tolerance_minutes', DEFAULT_STALE_TOLERANCE_MINUTES),
    error: query.error,
  }
}

export function useString(stringId: string | null) {
  return useQuery({
    queryKey: ['strings', stringId],
    enabled: stringId !== null,
    queryFn: () => getJson<StringItem>(`/api/v1/strings/${stringId}`),
  })
}

export function useInverter(inverterId: string | null) {
  return useQuery({
    queryKey: ['inverters', inverterId],
    enabled: inverterId !== null,
    queryFn: () => getJson<InverterItem>(`/api/v1/inverters/${inverterId}`),
  })
}

export function useStringChart(stringId: string | null, plantId: string | null, preset: ChartPreset) {
  const latest = useLatestReadings(plantId)
  const reading = usePlantReading(plantId)
  const stringObserved =
    stringId === null
      ? null
      : (latest.data?.items.find((item) => item.string_id === stringId)?.observed_at ?? null)
  const anchorIso = stringObserved ?? reading.data?.observed_at ?? null
  const anchor = parseInstant(anchorIso)
  const settled = (latest.isSuccess || latest.isError) && (reading.isSuccess || reading.isError)
  const liveWindow = chartRangeEndsAtNow(preset, new Date(), anchor)
  return useQuery({
    queryKey: ['strings', stringId, 'chart', preset, anchorIso],
    enabled: stringId !== null && plantId !== null && settled,
    // Poll only while the selected range ends at now.
    refetchInterval: liveWindowRefetchInterval(liveWindow),
    queryFn: async () => {
      const now = new Date()
      const range = chartRange(preset, now, anchor)
      const endsAtNow = chartRangeEndsAtNow(preset, now, anchor)
      const [readings, environment, evaluations] = await Promise.all([
        getJson<StringReadingPage>(apiPath(`/api/v1/strings/${stringId}/readings`, range)),
        getJson<EnvironmentPage>(apiPath(`/api/v1/plants/${plantId}/environment`, range)),
        getJson<EvaluationPage>(apiPath(`/api/v1/strings/${stringId}/evaluations`, range)),
      ])
      return { readings, environment, evaluations, asOf: endsAtNow ? null : range.to }
    },
  })
}

export function useMaintenanceTasks(plantId: string | null) {
  return useQuery({
    queryKey: ['plants', plantId, 'maintenance', 'all'],
    enabled: plantId !== null,
    queryFn: () => fetchAll<MaintenanceItem>(`/api/v1/plants/${plantId}/maintenance`, {}),
  })
}
