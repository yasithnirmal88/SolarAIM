import { Stack, Text, Title } from '@mantine/core'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { HeatmapGrid, HeatmapLegend } from './HeatmapGrid.tsx'
import type { HeatmapGroupModel } from './heatmap.ts'
import {
  useAlertBadges,
  useDetectionThresholds,
  useFlags,
  useInverters,
  useInverterStringLists,
  useLatestReadings,
  type LatestItem,
  type StringItem,
} from './queries.ts'

function compareStrings(left: StringItem, right: StringItem): number {
  if (left.input_index !== right.input_index) {
    return left.input_index - right.input_index
  }
  return left.code.localeCompare(right.code)
}

function ratioOf(reading: LatestItem | undefined): number | null {
  const ratio = reading?.deviation_ratio
  if (ratio === undefined || ratio === null) {
    return null
  }
  return ratio
}

export function HeatmapPage() {
  const { plantId, plant } = useSelectedPlant()
  const timeZone = plant?.timezone ?? 'UTC'
  const invertersQuery = useInverters(plantId)
  const inverters = [...(invertersQuery.data ?? [])].sort((left, right) =>
    left.code.localeCompare(right.code),
  )
  const inverterIds = inverters.map((inverter) => inverter.id)
  const stringQueries = useInverterStringLists(inverterIds)
  const latest = useLatestReadings(plantId)
  const flags = useFlags(plantId)
  const alerts = useAlertBadges(plantId)
  const thresholds = useDetectionThresholds()

  const stringsLoading = stringQueries.some((query) => query.isLoading)
  const stringError = stringQueries.find((query) => query.error)?.error
  const loading =
    invertersQuery.isLoading || stringsLoading || latest.isLoading || flags.isLoading || alerts.isLoading

  const readings = new Map<string, LatestItem>()
  for (const item of latest.data?.items ?? []) {
    readings.set(item.string_id, item)
  }

  const groups: HeatmapGroupModel[] =
    latest.data === undefined
      ? []
      : inverters.flatMap((inverter, index) => {
        const strings = stringQueries[index]?.data
        if (strings === undefined) {
          return []
        }
        return [
          {
            id: inverter.id,
            name: inverter.name,
            code: inverter.code,
              strings: [...strings].sort(compareStrings).map((item) => {
              const reading = readings.get(item.id)
              return {
                id: item.id,
                code: item.code,
                monitored: item.monitored,
                deviationRatio: ratioOf(reading),
                currentA: reading?.current_a ?? null,
                expectedCurrentA: reading?.expected_current_a ?? null,
                voltageV: reading?.voltage_v ?? null,
                quality: reading?.quality ?? null,
                observedAt: reading?.observed_at ?? null,
              }
            }),
          },
        ]
      })

  const gridReady = !loading && latest.data !== undefined && groups.length > 0

  return (
    <Stack gap="lg">
      <Title order={1}>Heatmap</Title>
      <PlantStatus />
      <Text size="sm">
        Low below {thresholds.low.toFixed(2)}, high above {thresholds.high.toFixed(2)}.
      </Text>
      <HeatmapLegend />
      {thresholds.error != null ? (
        <Text c="red">
          {apiErrorMessage(thresholds.error, 'Could not load detection thresholds. Showing 0.60 and 1.40.')}
        </Text>
      ) : null}
      {invertersQuery.error != null ? (
        <Text c="red">{apiErrorMessage(invertersQuery.error, 'Could not load inverters')}</Text>
      ) : null}
      {stringError != null ? (
        <Text c="red">{apiErrorMessage(stringError, 'Could not load strings')}</Text>
      ) : null}
      {latest.error != null ? (
        <Text c="red">{apiErrorMessage(latest.error, 'Could not load latest readings')}</Text>
      ) : null}
      {flags.error != null ? (
        <Text c="red">Flags did not load, so flag badges are missing.</Text>
      ) : null}
      {alerts.error != null ? (
        <Text c="red">Some alerts did not load, so alert badges may be missing.</Text>
      ) : null}
      {loading ? <Text>Loading heatmap</Text> : null}
      {!loading && invertersQuery.isSuccess && inverters.length === 0 ? <Text>No inverters</Text> : null}
      {gridReady ? (
        <HeatmapGrid
          groups={groups}
          flags={(flags.data ?? []).map((flag) => ({
            stringId: flag.string_id,
            fingerprint: flag.fingerprint,
          }))}
          alerts={alerts.alerts.map((alert) => ({
            id: alert.id,
            stringId: alert.string_id,
            status: alert.status,
            severity: alert.severity,
            recoveredAt: alert.recovered_at,
          }))}
          lowRatio={thresholds.low}
          highRatio={thresholds.high}
          timeZone={timeZone}
        />
      ) : null}
    </Stack>
  )
}
