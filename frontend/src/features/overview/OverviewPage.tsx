import { Anchor, Badge, Box, Group, Paper, SimpleGrid, Stack, Text, Title, VisuallyHidden } from '@mantine/core'
import { type ReactNode, useMemo } from 'react'
import { Link } from 'react-router'
import { Bar, BarChart, Line, LineChart, ResponsiveContainer, XAxis, YAxis } from 'recharts'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { formatEnergyKwh, formatIrradiance, formatPowerKw } from '../../lib/format.ts'
import {
  formatInTimeZone,
  HOUR_MS,
  parseInstant,
  plantReadingsDayAnchor,
  windowEndsAtNow,
} from '../../lib/time.ts'
import { heatmapStyle } from '../strings/heatmap.ts'
import {
  useDetectionThresholds,
  useInverters,
  useInverterStringLists,
  useLatestReadings,
} from '../strings/queries.ts'
import { lowestStringRatios, skyLabel } from './conditions.ts'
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

const heroBackground = {
  backgroundColor: '#0b2148',
  backgroundImage:
    'linear-gradient(rgba(255,255,255,0.04) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.04) 1px, transparent 1px)',
  backgroundSize: '28px 28px',
  borderRadius: 12,
} as const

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
  const thresholds = useDetectionThresholds()
  const invertersQuery = useInverters(plantId)
  const inverterIds = (invertersQuery.data ?? []).map((inverter) => inverter.id)
  const stringQueries = useInverterStringLists(inverterIds)
  const latest = useLatestReadings(plantId)
  const yieldBars = useMemo(() => {
    const dayAnchor = plantReadingsDayAnchor(new Date(), reading.data?.observed_at)
    return hourlyYieldBars(plantReadingsToday.data?.items ?? [], dayAnchor, timeZone)
  }, [plantReadingsToday.data?.items, plantReadingsToday.dataUpdatedAt, reading.data?.observed_at, timeZone])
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
  const openAlertTotal =
    severity === null ? null : severity.high + severity.medium + severity.low + severity.other
  const site = latestSite(environment.data?.items)
  const ranked = useMemo(
    () => rankStrings(stringQueries.map((query) => query.data), latest.data?.items),
    [stringQueries, latest.data?.items],
  )
  const inRange = useMemo(
    () => countInRange(stringQueries.map((query) => query.data), latest.data?.items, thresholds.low, thresholds.high),
    [stringQueries, latest.data?.items, thresholds.low, thresholds.high],
  )

  return (
    <Stack gap="lg">
      <VisuallyHidden>
        <Title order={1}>Overview</Title>
      </VisuallyHidden>
      {readingsAsOf !== null ? <Text>Readings as of {formatInTimeZone(readingsAsOf, timeZone)}</Text> : null}
      {detail.error != null ? <Text c="red">{apiErrorMessage(detail.error, 'Could not load the plant')}</Text> : null}
      <PlantStatus />
      <Box px="lg" py="lg" style={heroBackground}>
        <Stack gap="lg">
          {detail.data ? (
            <Title order={2} c="white">
              {detail.data.name}
            </Title>
          ) : detail.isPending && plantId !== null ? (
            <Text c="white">Loading plant</Text>
          ) : null}
          <Group align="center" justify="space-between" wrap="wrap" gap="xl">
            <SimpleGrid cols={{ base: 2, sm: 3 }} spacing="lg" style={{ flex: '1 1 280px' }}>
              <PowerStat reading={reading.data} pending={reading.isPending && plantId !== null} error={reading.error} />
              <Box component="section" aria-label="Energy">
                <HeroLabel>Yield today</HeroLabel>
                <HeroValue>
                  {reading.data
                    ? reading.data.daily_yield_kwh === null
                      ? 'No daily yield'
                      : formatEnergyKwh(reading.data.daily_yield_kwh)
                    : reading.isPending
                      ? 'Loading energy'
                      : '—'}
                </HeroValue>
                <Text size="sm" c="gray.4">
                  Total {reading.data?.total_yield_kwh == null ? '—' : formatEnergyKwh(reading.data.total_yield_kwh)}
                </Text>
              </Box>
              <Box>
                <HeroLabel>Irradiance</HeroLabel>
                <HeroValue>
                  {environment.error != null
                    ? 'Could not load environment'
                    : site === undefined
                      ? 'Loading irradiance'
                      : site.irradiance === null
                        ? 'No environment'
                        : formatIrradiance(site.irradiance)}
                </HeroValue>
                {site?.irradiance != null ? (
                  <Text size="sm" c="gray.4">
                    {skyLabel(site.irradiance)}
                  </Text>
                ) : null}
                {environment.data?.items ? <IrradianceStrip items={environment.data.items} /> : null}
              </Box>
              <Box>
                <HeroLabel>Ambient</HeroLabel>
                <HeroValue>{formatTemp(site?.ambient ?? null)}</HeroValue>
              </Box>
              <Box>
                <HeroLabel>Module</HeroLabel>
                <HeroValue>{formatTemp(site?.module ?? null)}</HeroValue>
              </Box>
              <Box>
                <HeroLabel>Wind</HeroLabel>
                <HeroValue>{site?.wind == null ? '—' : `${formatNumber(site.wind)} m/s`}</HeroValue>
              </Box>
            </SimpleGrid>
            <Ring
              value={latest.isSuccess ? String(inRange) : '–'}
              label="Strings in range"
              color="#2f9e44"
              legend={
                <Stack gap={4}>
                  <LegendDot color="#2f9e44" label="Normal" />
                  <LegendDot color="#f59f00" label="Low" />
                  <LegendDot color="#e03131" label="High" />
                  <LegendDot color="#ced4da" label="Not monitored" />
                  <Box component="section" aria-label="Strings">
                    <Text size="sm" c="gray.4">
                      {detail.data ? `${detail.data.monitored_count} / ${detail.data.string_count}` : '—'}
                    </Text>
                  </Box>
                </Stack>
              }
            />
            <Ring
              value={openAlertTotal === null ? '–' : String(openAlertTotal)}
              label="Open alerts"
              color="#f08c00"
              legend={
                <Stack gap={4}>
                  <Text size="sm" c="white">
                    High: {severity?.high ?? '–'}
                  </Text>
                  <Text size="sm" c="white">
                    Medium: {severity?.medium ?? '–'}
                  </Text>
                  <Text size="sm" c="white">
                    Low: {severity?.low ?? '–'}
                  </Text>
                  <Box component="section" aria-label="Flags">
                    <Text size="sm" c="white">
                      Flags {flags.data?.total ?? '–'}
                    </Text>
                  </Box>
                  {severity?.other ? <Text size="sm" c="white">Other: {severity.other}</Text> : null}
                  {severityIncomplete ? <Text size="sm" c="gray.4">Severity counts are incomplete.</Text> : null}
                  {flags.error != null ? (
                    <Text size="sm" c="red.4">
                      {apiErrorMessage(flags.error, 'Could not load flags')}
                    </Text>
                  ) : null}
                </Stack>
              }
            />
          </Group>
        </Stack>
      </Box>
      {reading.error != null ? <Text c="red">{apiErrorMessage(reading.error, 'Could not load plant power')}</Text> : null}
      {environment.error != null ? (
        <Text c="red">{apiErrorMessage(environment.error, 'Could not load environment')}</Text>
      ) : null}
      <SimpleGrid cols={{ base: 1, lg: 2 }} spacing="md">
        <YieldTodayChart
          bars={yieldBars}
          pending={plantReadingsToday.isPending && plantId !== null}
          error={plantReadingsToday.error}
        />
        <Stack gap="md">
          <Paper component="section" aria-label="String ranking" withBorder p="md" radius="md" bg="white">
            <Stack gap="sm">
              <Title order={2}>String ranking</Title>
              <Text size="sm" c="dimmed">
                Lowest deviation ratios
              </Text>
              {latest.error != null ? (
                <Text c="red">{apiErrorMessage(latest.error, 'Could not load latest readings')}</Text>
              ) : ranked.length === 0 ? (
                <Text>No ranked strings</Text>
              ) : (
                ranked.map((item) => <RankBar key={item.code} code={item.code} ratio={item.ratio} />)
              )}
            </Stack>
          </Paper>
          <Paper component="section" aria-label="Site conditions" withBorder p="md" radius="md" bg="white">
            <Stack gap="sm">
              <Title order={2}>Site conditions</Title>
              <Group justify="space-around" wrap="wrap">
                <ConditionBubble label="Irradiance" value={site?.irradiance == null ? '—' : formatNumber(site.irradiance)} tint="#f3e8ff" />
                <ConditionBubble label="Ambient" value={formatTemp(site?.ambient ?? null)} tint="#e7f5ff" />
                <ConditionBubble
                  label="Wind"
                  value={site?.wind == null ? '—' : `${formatNumber(site.wind)} m/s`}
                  tint="#e6fcf5"
                />
              </Group>
            </Stack>
          </Paper>
        </Stack>
      </SimpleGrid>
      <CycleStrip plant={detail.data} timeZone={timeZone} />
      <Paper component="section" aria-label="Alert timeline" withBorder p="md" radius="md" bg="white">
        <Stack gap="sm">
          <Title order={2}>Alerts in the last 24 hours</Title>
          {timeline.error != null ? <Text c="red">{apiErrorMessage(timeline.error, 'Could not load alerts')}</Text> : null}
          {timeline.data === undefined ? (
            timeline.isPending && plantId !== null ? <Text>Loading alerts</Text> : null
          ) : (
            <AlertTimeline alerts={timeline.data.alerts} truncated={timeline.data.truncated} timeZone={timeZone} />
          )}
        </Stack>
      </Paper>
    </Stack>
  )
}

function HeroLabel({ children }: { readonly children: ReactNode }) {
  return (
    <Text size="xs" c="gray.5" tt="uppercase">
      {children}
    </Text>
  )
}

function HeroValue({ children }: { readonly children: ReactNode }) {
  return (
    <Text fw={700} c="white" size="lg">
      {children}
    </Text>
  )
}

function PowerStat({
  reading,
  pending,
  error,
}: {
  readonly reading: PlantReading | undefined
  readonly pending: boolean
  readonly error: unknown
}) {
  return (
    <Box component="section" aria-label="Power">
      <HeroLabel>Current power</HeroLabel>
      {error != null ? <HeroValue>Could not load plant power</HeroValue> : null}
      {reading ? (
        <HeroValue>
          {reading.active_power_kw === null ? 'No plant reading' : formatPowerKw(reading.active_power_kw)}
        </HeroValue>
      ) : pending ? (
        <HeroValue>Loading plant power</HeroValue>
      ) : null}
    </Box>
  )
}

function Ring({
  value,
  label,
  color,
  legend,
}: {
  readonly value: string
  readonly label: string
  readonly color: string
  readonly legend: ReactNode
}) {
  return (
    <Group align="center" wrap="nowrap" gap="md">
      <Box
        style={{
          width: 148,
          height: 148,
          borderRadius: '50%',
          border: `14px solid ${color}`,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          flex: '0 0 auto',
        }}
      >
        <Text fz={36} fw={700} c="white" lh={1}>
          {value}
        </Text>
        <Text size="xs" c="gray.4" ta="center" maw={90}>
          {label}
        </Text>
      </Box>
      {legend}
    </Group>
  )
}

function LegendDot({ color, label }: { readonly color: string; readonly label: string }) {
  return (
    <Group gap={6} wrap="nowrap">
      <span aria-hidden style={{ width: 8, height: 8, borderRadius: 99, background: color, display: 'inline-block' }} />
      <Text size="sm" c="white">
        {label}
      </Text>
    </Group>
  )
}

function RankBar({ code, ratio }: { readonly code: string; readonly ratio: number }) {
  const width = Math.max(0, Math.min(ratio, 1)) * 100
  return (
    <Group gap="sm" wrap="nowrap">
      <Text size="sm" w={88} truncate>
        {code}
      </Text>
      <Box style={{ flex: 1, height: 10, borderRadius: 99, background: '#e9ecef' }}>
        <Box style={{ width: `${width}%`, height: '100%', borderRadius: 99, background: '#1c7ed6' }} />
      </Box>
      <Text size="sm" w={48} ta="right">
        {ratio.toFixed(2)}
      </Text>
    </Group>
  )
}

function ConditionBubble({ label, value, tint }: { readonly label: string; readonly value: string; readonly tint: string }) {
  return (
    <Stack align="center" gap={6}>
      <Box
        style={{
          width: 96,
          height: 96,
          borderRadius: '50%',
          background: tint,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          textAlign: 'center',
          padding: 8,
        }}
      >
        <Text size="sm" fw={700}>
          {value}
        </Text>
      </Box>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
    </Stack>
  )
}

interface SitePoint {
  irradiance: number | null
  ambient: number | null
  module: number | null
  wind: number | null
}

function latestSite(
  items:
    | readonly {
        observed_at: string
        irradiance_w_m2: number | null
        ambient_temp_c: number | null
        module_temp_c: number | null
        wind_speed_ms: number | null
      }[]
    | undefined,
): SitePoint | undefined {
  if (items === undefined) {
    return undefined
  }
  if (items.length === 0) {
    return { irradiance: null, ambient: null, module: null, wind: null }
  }
  let latest = items[0]
  if (latest === undefined) {
    return { irradiance: null, ambient: null, module: null, wind: null }
  }
  for (const item of items) {
    if (Date.parse(item.observed_at) > Date.parse(latest.observed_at)) {
      latest = item
    }
  }
  return {
    irradiance: latestIrradiance(items),
    ambient: latest.ambient_temp_c,
    module: latest.module_temp_c,
    wind: latest.wind_speed_ms,
  }
}

function rankStrings(
  stringLists: readonly ({ id: string; code: string; monitored: boolean }[] | undefined)[],
  readings: readonly { string_id: string; deviation_ratio: number | null }[] | undefined,
) {
  if (readings === undefined) {
    return []
  }
  const byId = new Map(readings.map((item) => [item.string_id, item.deviation_ratio]))
  const rows: { code: string; ratio: number }[] = []
  for (const list of stringLists) {
    if (list === undefined) {
      continue
    }
    for (const item of list) {
      const ratio = byId.get(item.id)
      if (!item.monitored || ratio === undefined || ratio === null) {
        continue
      }
      rows.push({ code: item.code, ratio })
    }
  }
  return lowestStringRatios(rows)
}

function countInRange(
  stringLists: readonly ({ id: string; monitored: boolean }[] | undefined)[],
  readings: readonly { string_id: string; deviation_ratio: number | null }[] | undefined,
  low: number,
  high: number,
): number {
  if (readings === undefined) {
    return 0
  }
  const byId = new Map(readings.map((item) => [item.string_id, item.deviation_ratio]))
  let count = 0
  for (const list of stringLists) {
    if (list === undefined) {
      continue
    }
    for (const item of list) {
      const ratio = byId.get(item.id) ?? null
      if (heatmapStyle(item.monitored, ratio, low, high).tone === 'normal') {
        count += 1
      }
    }
  }
  return count
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 }).format(value)
}

function formatTemp(value: number | null): string {
  if (value === null) {
    return '—'
  }
  return `${formatNumber(value)} °C`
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
    <Paper component="section" aria-label="Yield today" withBorder p="md" radius="md" bg="white">
      <Stack gap="sm">
        <Title order={2}>Yield today</Title>
        {error != null ? <Text c="red">{apiErrorMessage(error, 'Could not load yield history')}</Text> : null}
        {pending ? <Text>Loading yield history</Text> : null}
        {!pending && error == null ? (
          hasYieldChartData(bars) ? (
            <div style={{ width: '100%', height: 220 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={bars} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                  <XAxis dataKey="label" tick={{ fontSize: 11 }} interval={2} />
                  <YAxis tick={{ fontSize: 11 }} width={48} />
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
    <div aria-hidden style={{ width: 112, height: 36, flex: '0 0 auto' }}>
      <LineChart width={112} height={36} data={points} margin={{ top: 4, right: 4, bottom: 4, left: 4 }}>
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

function CycleStrip({ plant, timeZone }: { readonly plant: PlantDetail | undefined; readonly timeZone: string }) {
  const cycle = plant?.last_cycle ?? null
  return (
    <Paper component="section" aria-label="Last cycle" withBorder p="sm" radius="md" bg="white">
      {plant === undefined ? null : cycle === null ? (
        <Text>Last cycle: none</Text>
      ) : (
        <Group gap="sm">
          <Text size="sm">Last cycle</Text>
          <Badge variant="filled" color={cycleColor(cycle.status)}>
            {cycle.status}
          </Badge>
          <Text size="sm">
            {formatInTimeZone(cycle.window_start, timeZone)} – {formatInTimeZone(cycle.window_end, timeZone)}
          </Text>
        </Group>
      )}
    </Paper>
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
