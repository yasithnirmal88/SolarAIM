import { Anchor, Badge, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { Link } from 'react-router'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { formatIrradiance, formatPowerKw } from '../../lib/format.ts'
import { formatInTimeZone } from '../../lib/time.ts'
import {
  addSeverity,
  countBySeverity,
  latestIrradiance,
  severityPageTruncated,
  type SeverityCounts,
} from './overviewStats.ts'
import {
  useAlertTimeline,
  useAlertsByStatus,
  useFlagCount,
  usePlantDetail,
  usePlantReading,
  useRecentEnvironment,
  type AlertItem,
  type PlantDetail,
} from './queries.ts'

function severityColor(severity: string): string {
  if (severity === 'high') {
    return 'red'
  }
  if (severity === 'medium') {
    return 'orange'
  }
  if (severity === 'low') {
    return 'yellow'
  }
  return 'gray'
}

export function OverviewPage() {
  const { plantId, plant } = useSelectedPlant()
  const detail = usePlantDetail(plantId)
  const reading = usePlantReading(plantId)
  const environment = useRecentEnvironment(plantId)
  const flags = useFlagCount(plantId)
  const timeline = useAlertTimeline(plantId)
  const openAlerts = useAlertsByStatus(plantId, 'open')
  const acknowledgedAlerts = useAlertsByStatus(plantId, 'acknowledged')
  const timeZone = detail.data?.timezone ?? plant?.timezone ?? 'UTC'

  const severity =
    openAlerts.data !== undefined && acknowledgedAlerts.data !== undefined
      ? addSeverity(countBySeverity(openAlerts.data.items), countBySeverity(acknowledgedAlerts.data.items))
      : null
  const severityIncomplete =
    openAlerts.data !== undefined &&
    acknowledgedAlerts.data !== undefined &&
    (severityPageTruncated(openAlerts.data.total, openAlerts.data.items.length) ||
      severityPageTruncated(acknowledgedAlerts.data.total, acknowledgedAlerts.data.items.length))

  return (
    <Stack gap="lg">
      <Title order={1}>Overview</Title>
      <PlantStatus />
      {detail.error != null ? (
        <Text c="red">{apiErrorMessage(detail.error, 'Could not load the plant')}</Text>
      ) : null}
      {detail.data ? (
        <PlantTile
          plant={detail.data}
          timeZone={timeZone}
          flagTotal={flags.data?.total}
          flagsError={flags.error}
          severity={severity}
          severityIncomplete={severityIncomplete}
        />
      ) : detail.isPending && plantId !== null ? (
        <Text>Loading plant</Text>
      ) : null}
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <section aria-label="Plant power">
          <Title order={2}>Plant power</Title>
          {reading.error != null ? (
            <Text c="red">{apiErrorMessage(reading.error, 'Could not load plant power')}</Text>
          ) : null}
          {reading.data ? (
            reading.data.active_power_kw === null ? (
              <Text>No plant reading</Text>
            ) : (
              <Stack gap={4}>
                <Text>{formatPowerKw(reading.data.active_power_kw)}</Text>
                {reading.data.observed_at !== null ? (
                  <Text size="sm">{formatInTimeZone(reading.data.observed_at, timeZone)}</Text>
                ) : null}
              </Stack>
            )
          ) : reading.isPending && plantId !== null ? (
            <Text>Loading plant power</Text>
          ) : null}
        </section>
        <section aria-label="Irradiance">
          <Title order={2}>Irradiance</Title>
          {environment.error != null ? (
            <Text c="red">{apiErrorMessage(environment.error, 'Could not load environment')}</Text>
          ) : null}
          {environment.data ? (
            <IrradianceNow items={environment.data.items} />
          ) : environment.isPending && plantId !== null ? (
            <Text>Loading irradiance</Text>
          ) : null}
        </section>
      </SimpleGrid>
      <section aria-label="Alert timeline">
        <Title order={2}>Alerts in the last 24 hours</Title>
        {timeline.error != null ? (
          <Text c="red">{apiErrorMessage(timeline.error, 'Could not load alerts')}</Text>
        ) : null}
        {timeline.data === undefined ? (
          timeline.isPending && plantId !== null ? <Text>Loading alerts</Text> : null
        ) : (
          <AlertTimeline
            alerts={timeline.data.alerts}
            truncated={timeline.data.truncated}
            timeZone={timeZone}
          />
        )}
      </section>
    </Stack>
  )
}

function PlantTile({
  plant,
  timeZone,
  flagTotal,
  flagsError,
  severity,
  severityIncomplete,
}: {
  readonly plant: PlantDetail
  readonly timeZone: string
  readonly flagTotal: number | undefined
  readonly flagsError: unknown
  readonly severity: SeverityCounts | null
  readonly severityIncomplete: boolean
}) {
  return (
    <section aria-label="Plant summary">
      <Stack gap="xs">
        <Title order={2}>{plant.name}</Title>
        <Text>Timezone: {plant.timezone}</Text>
        <Text>Strings: {plant.string_count}</Text>
        <Text>Monitored: {plant.monitored_count}</Text>
        <Text>Open alerts: {plant.open_alert_count}</Text>
        {severity === null ? (
          <Text>Loading alert severity</Text>
        ) : (
          <Stack gap={0}>
            <Text>High: {severity.high}</Text>
            <Text>Medium: {severity.medium}</Text>
            <Text>Low: {severity.low}</Text>
            {severity.other > 0 ? <Text>Other: {severity.other}</Text> : null}
            {severityIncomplete ? <Text>Severity counts are incomplete.</Text> : null}
          </Stack>
        )}
        {flagsError != null ? (
          <Text c="red">{apiErrorMessage(flagsError, 'Could not load flags')}</Text>
        ) : flagTotal === undefined ? (
          <Text>Loading flags</Text>
        ) : (
          <Text>Flags: {flagTotal}</Text>
        )}
        {plant.last_cycle === null ? (
          <Text>Last cycle: none</Text>
        ) : (
          <Stack gap={0}>
            <Text>Last cycle: {plant.last_cycle.status}</Text>
            <Text size="sm">
              {formatInTimeZone(plant.last_cycle.window_start, timeZone)} –{' '}
              {formatInTimeZone(plant.last_cycle.window_end, timeZone)}
            </Text>
          </Stack>
        )}
      </Stack>
    </section>
  )
}

function IrradianceNow({
  items,
}: {
  readonly items: readonly { observed_at: string; irradiance_w_m2: number | null }[]
}) {
  const irradiance = latestIrradiance(items)
  if (irradiance === null) {
    return <Text>No environment</Text>
  }
  return <Text>{formatIrradiance(irradiance)}</Text>
}

function AlertTimeline({
  alerts,
  truncated,
  timeZone,
}: {
  readonly alerts: readonly AlertItem[]
  readonly truncated: boolean
  readonly timeZone: string
}) {
  if (alerts.length === 0) {
    return <Text>No alerts in the last 24 hours</Text>
  }
  return (
    <Stack gap="sm">
      {truncated ? (
        <Text>The timeline is truncated. More alerts were confirmed in this window than this page shows.</Text>
      ) : null}
      {alerts.map((alert) => (
        <Text key={alert.id}>
          <Badge color={severityColor(alert.severity)} variant="filled">
            Alert {alert.severity}
          </Badge>{' '}
          <Anchor component={Link} to={`/alerts/${alert.id}`}>
            {alert.fingerprint}
          </Anchor>{' '}
          {alert.status} {formatInTimeZone(alert.confirmed_at, timeZone)}
        </Text>
      ))}
    </Stack>
  )
}
