import { Anchor, Badge, Group, Paper, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { type ReactNode, useMemo } from 'react'
import { Link } from 'react-router'
import { Bar, BarChart, Line, LineChart, ResponsiveContainer, XAxis, YAxis } from 'recharts'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { formatEnergyKwh, formatIrradiance, formatPowerKw } from '../../lib/format.ts'
import { DAY_MS, formatInTimeZone, HOUR_MS, parseInstant, windowEnd, windowEndsAtNow } from '../../lib/time.ts'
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
  usePlantReadingsToday,
  useRecentEnvironment,
  type AlertItem,
  type PlantDetail,
  type PlantReading,
} from './queries.ts'
import { hasYieldChartData, hourlyYieldBars } from './yieldToday.ts'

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

function cycleColor(status: string): string {
  if (status === 'succeeded') {
    return 'green'
  }
  if (status === 'partial') {
    return 'yellow'
  }
  if (status === 'failed') {
    return 'red'
  }
  return 'gray'
}

export function OverviewPage() {
  const { plantId, plant } = useSelectedPlant()
  const detail = usePlantDetail(plantId)
  const reading = usePlantReading(plantId)
  const timeZone = detail.data?.timezone ?? plant?.timezone ?? 'UTC'
  const plantReadingsToday = usePlantReadingsToday(plantId, timeZone)
  const environment = useRecentEnvironment(plantId)
  const flags = useFlagCount(plantId)
  const timeline = useAlertTimeline(plantId)
  const openAlerts = useAlertsByStatus(plantId, 'open')
  const acknowledgedAlerts = useAlertsByStatus(plantId, 'acknowledged')
  const dayAnchor = useMemo(() => {
    const anchor = parseInstant(reading.data?.observed_at ?? null)
    return windowEnd(new Date(), anchor, DAY_MS)
  }, [reading.data?.observed_at])
  const yieldBars = useMemo(
    () => hourlyYieldBars(plantReadingsToday.data?.items ?? [], dayAnchor, timeZone),
    [plantReadingsToday.data?.items, dayAnchor, timeZone],
  )
  const storedAt = reading.data?.observed_at ?? null
  const irradianceAsOf =
    storedAt !== null && !windowEndsAtNow(new Date(), parseInstant(storedAt), HOUR_MS) ? storedAt : null
  const readingsAsOf = irradianceAsOf ?? timeline.data?.asOf ?? null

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
      {readingsAsOf !== null ? (
        <Text>Readings as of {formatInTimeZone(readingsAsOf, timeZone)}</Text>
      ) : null}
      {detail.error != null ? (
        <Text c="red">{apiErrorMessage(detail.error, 'Could not load the plant')}</Text>
      ) : null}
      {detail.data ? (
        <Stack gap={4}>
          <Title order={2}>{detail.data.name}</Title>
          <Text size="sm" c="dimmed">
            {detail.data.timezone}
          </Text>
        </Stack>
      ) : detail.isPending && plantId !== null ? (
        <Text>Loading plant</Text>
      ) : null}
      <SimpleGrid cols={{ base: 1, xs: 2, sm: 3, md: 4 }} spacing="sm">
        <PowerTile reading={reading.data} pending={reading.isPending && plantId !== null} error={reading.error} timeZone={timeZone} />
        <EnergyTile reading={reading.data} pending={reading.isPending && plantId !== null} error={reading.error} />
        <IrradianceTile
          items={environment.data?.items}
          pending={environment.isPending && plantId !== null}
          error={environment.error}
        />
        <StringsTile plant={detail.data} pending={detail.isPending && plantId !== null} />
        <AlertsTile severity={severity} incomplete={severityIncomplete} pending={openAlerts.isPending || acknowledgedAlerts.isPending} />
        <FlagsTile total={flags.data?.total} pending={flags.isPending && plantId !== null} error={flags.error} />
        <CycleTile plant={detail.data} timeZone={timeZone} />
      </SimpleGrid>
      <YieldTodayChart
        bars={yieldBars}
        pending={plantReadingsToday.isPending && plantId !== null}
        error={plantReadingsToday.error}
      />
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

function Tile({ label, children }: { readonly label: string; readonly children: ReactNode }) {
  return (
    <Paper component="section" aria-label={label} withBorder p="sm" radius="md">
      <Stack gap={6}>
        <Text size="xs" c="dimmed" tt="uppercase">
          {label}
        </Text>
        {children}
      </Stack>
    </Paper>
  )
}

function PowerTile({
  reading,
  pending,
  error,
  timeZone,
}: {
  readonly reading: PlantReading | undefined
  readonly pending: boolean
  readonly error: unknown
  readonly timeZone: string
}) {
  return (
    <Tile label="Power">
      {error != null ? <Text c="red">{apiErrorMessage(error, 'Could not load plant power')}</Text> : null}
      {reading ? (
        reading.active_power_kw === null ? (
          <Text>No plant reading</Text>
        ) : (
          <Stack gap={2}>
            <Text fw={600}>{formatPowerKw(reading.active_power_kw)}</Text>
            {reading.observed_at !== null ? (
              <Text size="sm">{formatInTimeZone(reading.observed_at, timeZone)}</Text>
            ) : null}
          </Stack>
        )
      ) : pending ? (
        <Text>Loading plant power</Text>
      ) : null}
    </Tile>
  )
}

function EnergyTile({
  reading,
  pending,
  error,
}: {
  readonly reading: PlantReading | undefined
  readonly pending: boolean
  readonly error: unknown
}) {
  return (
    <Tile label="Energy">
      {error != null ? <Text c="red">{apiErrorMessage(error, 'Could not load plant power')}</Text> : null}
      {reading ? (
        <Stack gap={2}>
          <Text fw={600}>
            {reading.daily_yield_kwh === null ? 'No daily yield' : formatEnergyKwh(reading.daily_yield_kwh)}
          </Text>
          <Text size="sm">
            Total {reading.total_yield_kwh === null ? '—' : formatEnergyKwh(reading.total_yield_kwh)}
          </Text>
        </Stack>
      ) : pending ? (
        <Text>Loading energy</Text>
      ) : null}
    </Tile>
  )
}

function IrradianceTile({
  items,
  pending,
  error,
}: {
  readonly items: readonly { observed_at: string; irradiance_w_m2: number | null }[] | undefined
  readonly pending: boolean
  readonly error: unknown
}) {
  const irradiance = items === undefined ? null : latestIrradiance(items)
  return (
    <Tile label="Irradiance">
      {error != null ? <Text c="red">{apiErrorMessage(error, 'Could not load environment')}</Text> : null}
      {items === undefined ? (
        pending ? <Text>Loading irradiance</Text> : null
      ) : irradiance === null ? (
        <Text>No environment</Text>
      ) : (
        <Group align="center" wrap="wrap" gap="sm">
          <Text fw={600}>{formatIrradiance(irradiance)}</Text>
          <IrradianceStrip items={items} />
        </Group>
      )}
    </Tile>
  )
}

const yieldBarFill = '#2f9e44'

function YieldTodayChart({
  bars,
  pending,
  error,
}: {
  readonly bars: ReturnType<typeof hourlyYieldBars>
  readonly pending: boolean
  readonly error: unknown
}) {
  return (
    <Paper component="section" aria-label="Yield today" withBorder p="md" radius="md">
      <Stack gap="sm">
        <Title order={2}>Yield today</Title>
        {error != null ? (
          <Text c="red">{apiErrorMessage(error, 'Could not load yield history')}</Text>
        ) : null}
        {pending ? <Text>Loading yield history</Text> : null}
        {!pending && error == null ? (
          hasYieldChartData(bars) ? (
            <div style={{ width: '100%', height: 220 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={bars} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} interval={2} />
                  <YAxis tick={{ fontSize: 11 }} width={40} unit=" kWh" />
                  <Bar dataKey="yield_kwh" fill={yieldBarFill} isAnimationActive={false} name="Yield" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <Text>No yield readings for this day</Text>
          )
        ) : null}
      </Stack>
    </Paper>
  )
}

function IrradianceStrip({
  items,
}: {
  readonly items: readonly { observed_at: string; irradiance_w_m2: number | null }[]
}) {
  const points = items
    .filter((item) => item.irradiance_w_m2 !== null)
    .map((item) => ({ time: item.observed_at, irradiance: item.irradiance_w_m2 }))
    .sort((left, right) => left.time.localeCompare(right.time))
  if (points.length === 0) {
    return null
  }
  return (
    <div aria-hidden style={{ width: 112, height: 44, flex: '0 0 auto' }}>
      <LineChart width={112} height={44} data={points} margin={{ top: 4, right: 4, bottom: 4, left: 4 }}>
        <Line
          type="monotone"
          dataKey="irradiance"
          stroke="#f08c00"
          strokeWidth={2}
          dot={points.length < 2}
          isAnimationActive={false}
        />
      </LineChart>
    </div>
  )
}

function StringsTile({
  plant,
  pending,
}: {
  readonly plant: PlantDetail | undefined
  readonly pending: boolean
}) {
  return (
    <Tile label="Strings">
      {plant ? (
        <Text fw={600}>
          {plant.monitored_count} / {plant.string_count}
        </Text>
      ) : pending ? (
        <Text>Loading plant</Text>
      ) : null}
    </Tile>
  )
}

function AlertsTile({
  severity,
  incomplete,
  pending,
}: {
  readonly severity: SeverityCounts | null
  readonly incomplete: boolean
  readonly pending: boolean
}) {
  return (
    <Tile label="Alerts">
      {severity === null ? (
        pending ? <Text>Loading alert severity</Text> : null
      ) : (
        <Stack gap={4}>
          <Group gap={6} wrap="wrap">
            <Badge color="red" variant="filled">
              High: {severity.high}
            </Badge>
            <Badge color="orange" variant="filled">
              Medium: {severity.medium}
            </Badge>
            <Badge color="yellow" variant="filled">
              Low: {severity.low}
            </Badge>
          </Group>
          {severity.other > 0 ? <Text>Other: {severity.other}</Text> : null}
          {incomplete ? <Text>Severity counts are incomplete.</Text> : null}
        </Stack>
      )}
    </Tile>
  )
}

function FlagsTile({
  total,
  pending,
  error,
}: {
  readonly total: number | undefined
  readonly pending: boolean
  readonly error: unknown
}) {
  return (
    <Tile label="Flags">
      {error != null ? (
        <Text c="red">{apiErrorMessage(error, 'Could not load flags')}</Text>
      ) : total === undefined ? (
        pending ? <Text>Loading flags</Text> : null
      ) : (
        <Badge variant="outline" color="gray" size="lg">
          {total}
        </Badge>
      )}
    </Tile>
  )
}

function CycleTile({ plant, timeZone }: { readonly plant: PlantDetail | undefined; readonly timeZone: string }) {
  const cycle = plant?.last_cycle ?? null
  return (
    <Tile label="Last cycle">
      {plant === undefined ? null : cycle === null ? (
        <Text>Last cycle: none</Text>
      ) : (
        <Stack gap={4}>
          <Badge variant="filled" color={cycleColor(cycle.status)}>
            {cycle.status}
          </Badge>
          <Text size="sm">
            {formatInTimeZone(cycle.window_start, timeZone)} – {formatInTimeZone(cycle.window_end, timeZone)}
          </Text>
        </Stack>
      )}
    </Tile>
  )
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
    <Stack gap={6}>
      {truncated ? (
        <Text>The timeline is truncated. More alerts were confirmed in this window than this page shows.</Text>
      ) : null}
      {alerts.map((alert) => (
        <Group key={alert.id} gap="xs" wrap="wrap">
          <Badge color={severityColor(alert.severity)} variant="filled" size="sm">
            {alert.severity}
          </Badge>
          <Anchor component={Link} to={`/alerts/${alert.id}`}>
            {alert.fingerprint}
          </Anchor>
          <Text size="sm">{alert.status}</Text>
          <Text size="sm">{formatInTimeZone(alert.confirmed_at, timeZone)}</Text>
        </Group>
      ))}
    </Stack>
  )
}
