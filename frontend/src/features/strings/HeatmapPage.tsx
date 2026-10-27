import { Box, Group, Paper, Stack, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { formatIrradiance } from '../../lib/format.ts'
import { skyLabel } from '../overview/conditions.ts'
import { latestIrradiance } from '../overview/overviewStats.ts'
import { useRecentEnvironment } from '../overview/queries.ts'
import { HeatmapGrid, HeatmapLegend } from './HeatmapGrid.tsx'
import { formatElectrical, heatmapStyle, type HeatmapGroupModel, type HeatmapStringModel } from './heatmap.ts'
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
  const environment = useRecentEnvironment(plantId)
  const [inspected, setInspected] = useState<HeatmapStringModel | null>(null)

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

  const irradiance = environment.data === undefined ? null : latestIrradiance(environment.data.items)
  const latestPoint = latestEnvironmentPoint(environment.data?.items)
  const inspectedStyle =
    inspected === null
      ? null
      : heatmapStyle(inspected.monitored, inspected.deviationRatio, thresholds.low, thresholds.high)

  return (
    <Stack gap="lg">
      <Box
        px="lg"
        py="md"
        style={{
          background: '#0b2148',
          borderRadius: 12,
          display: 'flex',
          justifyContent: 'space-between',
          gap: 16,
          flexWrap: 'wrap',
          alignItems: 'center',
        }}
      >
        <Stack gap={4}>
          <Text size="xs" c="blue.2" tt="uppercase">
            Heatmap
          </Text>
          <Title order={1} c="white">
            {plant?.name ?? 'Plant'}
          </Title>
        </Stack>
        <Paper p="sm" radius="md" aria-label="Weather">
          <Text size="sm" fw={700}>
            {environment.data === undefined ? 'Loading weather' : skyLabel(irradiance)}
          </Text>
          <Text size="sm">
            {latestPoint?.ambient_temp_c == null ? '—' : `${formatNumber(latestPoint.ambient_temp_c)} °C`}
            {' · '}
            {irradiance === null ? '—' : formatIrradiance(irradiance)}
            {' · '}
            wind {latestPoint?.wind_speed_ms == null ? '—' : `${formatNumber(latestPoint.wind_speed_ms)} m/s`}
          </Text>
        </Paper>
      </Box>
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
        <Group align="flex-start" wrap="wrap" gap="md">
          <Box style={{ flex: '1 1 36rem', minWidth: 0 }}>
            <Paper withBorder p="md" radius="md" bg="white">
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
                onInspect={setInspected}
              />
            </Paper>
          </Box>
          <Paper component="aside" aria-label="Latest reading" withBorder p="md" radius="md" bg="white" w={280}>
            <Stack gap="xs">
              <Title order={3}>Latest reading</Title>
              {inspected === null || inspectedStyle === null ? (
                <Text size="sm">Hover a string to read it here. Open the string for its chart.</Text>
              ) : (
                <>
                  <ReadingLine label="Selected string" value={inspected.code} />
                  <ReadingLine
                    label="Current"
                    value={inspected.currentA == null ? '—' : formatElectrical(inspected.currentA, 'A')}
                  />
                  <ReadingLine
                    label="Expected current"
                    value={inspected.expectedCurrentA == null ? '—' : formatElectrical(inspected.expectedCurrentA, 'A')}
                  />
                  <ReadingLine
                    label="Voltage"
                    value={inspected.voltageV == null ? '—' : formatElectrical(inspected.voltageV, 'V')}
                  />
                  <ReadingLine label="Irradiance" value={irradiance === null ? '—' : formatIrradiance(irradiance)} />
                  <ReadingLine label="Outcome" value={inspectedStyle.label} />
                </>
              )}
            </Stack>
          </Paper>
        </Group>
      ) : null}
    </Stack>
  )
}

function ReadingLine({ label, value }: { readonly label: string; readonly value: string }) {
  return (
    <Group justify="space-between" wrap="nowrap" gap="sm">
      <Text size="sm" c="dimmed">
        {label}
      </Text>
      <Text size="sm" fw={600}>
        {value}
      </Text>
    </Group>
  )
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 }).format(value)
}

function latestEnvironmentPoint(
  items: readonly { observed_at: string; ambient_temp_c: number | null; wind_speed_ms: number | null }[] | undefined,
) {
  if (items === undefined || items.length === 0) {
    return null
  }
  let latest = items[0]
  if (latest === undefined) {
    return null
  }
  for (const item of items) {
    if (Date.parse(item.observed_at) > Date.parse(latest.observed_at)) {
      latest = item
    }
  }
  return latest
}
