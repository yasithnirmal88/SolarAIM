import { Badge, Box, Group, Stack, Text } from '@mantine/core'
import { type ReactNode, useMemo } from 'react'
import { Link } from 'react-router'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, XAxis, YAxis } from 'recharts'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { BoltIcon, PanelIcon, StringsIcon, SunIcon, ThermoIcon, WindIcon, YieldIcon } from '../../app/icons.tsx'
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
import { hasYieldChartData, hourlyYieldBars, plantHistoryErrorMessage, powerTrendPoints } from './yieldToday.ts'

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

function severityClass(severity: string): string {
  if (severity === 'high' || severity === 'medium' || severity === 'low') {
    return `aim-sev aim-sev-${severity}`
  }
  return 'aim-sev aim-sev-other'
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
  const thresholds = useDetectionThresholds()
  const invertersQuery = useInverters(plantId)
  const inverterIds = (invertersQuery.data ?? []).map((inverter) => inverter.id)
  const stringQueries = useInverterStringLists(inverterIds)
  const latest = useLatestReadings(plantId)
  const dayAnchor = useMemo(() => {
    void plantReadingsToday.dataUpdatedAt
    return plantReadingsDayAnchor(new Date(), reading.data?.observed_at)
  }, [plantReadingsToday.dataUpdatedAt, reading.data?.observed_at])
  const yieldBars = useMemo(
    () => hourlyYieldBars(plantReadingsToday.data?.items ?? [], dayAnchor, timeZone),
    [plantReadingsToday.data?.items, dayAnchor, timeZone],
  )
  const powerPoints = useMemo(
    () => powerTrendPoints(plantReadingsToday.data?.items ?? [], dayAnchor, timeZone),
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
    <Stack className="aim-page-stack" gap="md">
      <PlantStatus />
      {detail.error != null ? <Text c="red">{apiErrorMessage(detail.error, 'Could not load the plant')}</Text> : null}
      {reading.error != null ? <Text c="red">{apiErrorMessage(reading.error, 'Could not load plant power')}</Text> : null}
      {environment.error != null ? (
        <Text c="red">{apiErrorMessage(environment.error, 'Could not load environment')}</Text>
      ) : null}
      <section className="aim-hero aim-bleed">
        <div className="aim-hero-head">
          <div>
            <h1 className="aim-kicker">Overview</h1>
            {detail.data ? (
              <h2 className="aim-banner-title">{detail.data.name}</h2>
            ) : detail.isPending && plantId !== null ? (
              <p className="aim-banner-title">Loading plant</p>
            ) : null}
            {readingsAsOf !== null ? (
              <p className="aim-asof">Readings as of {formatInTimeZone(readingsAsOf, timeZone)}</p>
            ) : null}
          </div>
        </div>
        <div className="aim-hero-layout">
          <div className="aim-kpi-grid">
            <PowerStat reading={reading.data} pending={reading.isPending && plantId !== null} error={reading.error} />
            <StringsStat
              monitored={detail.data?.monitored_count}
              total={detail.data?.string_count}
            />
            <EnergyStat reading={reading.data} pending={reading.isPending && plantId !== null} />
            <IrradianceStat
              error={environment.error}
              site={site}
              items={environment.data?.items}
            />
            <Kpi icon={<ThermoIcon />} label="Ambient" value={formatTemp(site?.ambient ?? null)} />
            <Kpi
              icon={<WindIcon />}
              label="Wind"
              value={site?.wind == null ? '—' : `${formatNumber(site.wind)} m/s`}
            />
          </div>
          <Ring
            value={latest.isSuccess ? String(inRange) : '–'}
            label="Strings in range"
            color="#2fbf71"
            legend={
              <ul className="aim-legend">
                <LegendDot color="#2fbf71" label="Normal" />
                <LegendDot color="#f0b429" label="Low" />
                <LegendDot color="#e35d5d" label="High" />
                <LegendDot color="#d5d8de" label="Not monitored" />
              </ul>
            }
          />
          <Ring
            value={openAlertTotal === null ? '–' : String(openAlertTotal)}
            label="Open alerts"
            color="#f08c00"
            legend={
              <ul className="aim-legend">
                <li>
                  <span className="aim-dot" style={{ background: 'var(--aim-severity-high)' }} />
                  High: {severity?.high ?? '–'}
                </li>
                <li>
                  <span className="aim-dot" style={{ background: 'var(--aim-severity-medium)' }} />
                  Medium: {severity?.medium ?? '–'}
                </li>
                <li>
                  <span className="aim-dot" style={{ background: 'var(--aim-severity-low)' }} />
                  Low: {severity?.low ?? '–'}
                </li>
                <li>
                  <Box component="section" aria-label="Flags" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span className="aim-dot" style={{ background: 'var(--aim-severity-info)' }} />
                    Flags {flags.data?.total ?? '–'}
                  </Box>
                </li>
                {severity?.other ? (
                  <li>
                    <span className="aim-dot" style={{ background: '#94a3b8' }} />
                    Other: {severity.other}
                  </li>
                ) : null}
                {severityIncomplete ? <li>Severity counts are incomplete.</li> : null}
                {flags.error != null ? (
                  <li>{apiErrorMessage(flags.error, 'Could not load flags')}</li>
                ) : null}
              </ul>
            }
          />
        </div>
      </section>
      <div className="aim-split">
        <YieldTodayChart
          bars={yieldBars}
          pending={plantReadingsToday.isPending && plantId !== null}
          error={plantReadingsToday.error}
        />
        <section className="aim-card" aria-label="String ranking">
          <h2 className="aim-card-title">String ranking</h2>
          <p className="aim-card-note">Lowest deviation ratios</p>
          {latest.error != null ? (
            <Text c="red">{apiErrorMessage(latest.error, 'Could not load latest readings')}</Text>
          ) : ranked.length === 0 ? (
            <Text>No ranked strings</Text>
          ) : (
            <Stack gap="sm">
              {ranked.map((item, index) => (
                <RankBar key={`${item.code}-${index}`} code={item.code} ratio={item.ratio} />
              ))}
            </Stack>
          )}
        </section>
      </div>
      <div className="aim-split">
        <EnergyTrendChart
          points={powerPoints}
          pending={plantReadingsToday.isPending && plantId !== null}
          error={plantReadingsToday.error}
        />
        <section className="aim-card" aria-label="Alert timeline">
          <h2 className="aim-card-title">Alerts</h2>
          <p className="aim-card-note">Last 24 hours</p>
          {timeline.error != null ? <Text c="red">{apiErrorMessage(timeline.error, 'Could not load alerts')}</Text> : null}
          {timeline.data === undefined ? (
            timeline.isPending && plantId !== null ? <Text>Loading alerts</Text> : null
          ) : (
            <AlertTimeline alerts={timeline.data.alerts} truncated={timeline.data.truncated} timeZone={timeZone} />
          )}
        </section>
      </div>
      <section className="aim-card" aria-label="Site conditions">
        <h2 className="aim-card-title">Site conditions</h2>
        <div className="aim-conditions">
          <Condition
            icon={<ThermoIcon />}
            tint="#fff1f0"
            color="#d64545"
            label="Ambient"
            value={formatTemp(site?.ambient ?? null)}
          />
          <Condition
            icon={<PanelIcon />}
            tint="#fff6e8"
            color="#d97706"
            label="Module"
            value={formatTemp(site?.module ?? null)}
          />
          <Condition
            icon={<WindIcon />}
            tint="#e8f7ff"
            color="#0284c7"
            label="Wind"
            value={site?.wind == null ? '—' : `${formatNumber(site.wind)} m/s`}
          />
          <Condition
            icon={<SunIcon />}
            tint="#fff8db"
            color="#ca8a04"
            label="Irradiance"
            value={site?.irradiance == null ? '—' : formatNumber(site.irradiance)}
            unit={site?.irradiance == null ? undefined : 'W/m²'}
          />
        </div>
      </section>
      <CycleStrip plant={detail.data} timeZone={timeZone} />
    </Stack>
  )
}

function Kpi({
  icon,
  label,
  value,
  detail,
}: {
  readonly icon: ReactNode
  readonly label: string
  readonly value: ReactNode
  readonly detail?: ReactNode
}) {
  return (
    <div className="aim-kpi">
      <span className="aim-kpi-icon">{icon}</span>
      <div>
        <p className="aim-kpi-label">{label}</p>
        <p className="aim-kpi-value">{value}</p>
        {detail}
      </div>
    </div>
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
  let value: string = '—'
  if (error != null) {
    value = 'Could not load plant power'
  } else if (reading) {
    value = reading.active_power_kw === null ? 'No plant reading' : formatPowerKw(reading.active_power_kw)
  } else if (pending) {
    value = 'Loading plant power'
  }
  return (
    <Box component="section" aria-label="Power">
      <Kpi icon={<BoltIcon />} label="Current power" value={value} />
    </Box>
  )
}

function StringsStat({
  monitored,
  total,
}: {
  readonly monitored: number | undefined
  readonly total: number | undefined
}) {
  return (
    <Box component="section" aria-label="Strings">
      <Kpi
        icon={<StringsIcon />}
        label="Strings monitored"
        value={monitored === undefined || total === undefined ? '—' : `${monitored} / ${total}`}
      />
    </Box>
  )
}

function EnergyStat({
  reading,
  pending,
}: {
  readonly reading: PlantReading | undefined
  readonly pending: boolean
}) {
  const yieldValue = reading
    ? reading.daily_yield_kwh === null
      ? 'No daily yield'
      : formatEnergyKwh(reading.daily_yield_kwh)
    : pending
      ? 'Loading energy'
      : '—'
  const total = reading?.total_yield_kwh == null ? '—' : formatEnergyKwh(reading.total_yield_kwh)
  return (
    <Box component="section" aria-label="Energy" className="aim-kpi-wide">
      <Kpi icon={<YieldIcon />} label="Yield today" value={yieldValue} />
      <Kpi icon={<YieldIcon />} label="Total yield" value={total} />
    </Box>
  )
}

function IrradianceStat({
  error,
  site,
  items,
}: {
  readonly error: unknown
  readonly site: SitePoint | undefined
  readonly items: readonly { observed_at: string; irradiance_w_m2: number | null }[] | undefined
}) {
  const value =
    error != null
      ? 'Could not load environment'
      : site === undefined
        ? 'Loading irradiance'
        : site.irradiance === null
          ? 'No environment'
          : formatIrradiance(site.irradiance)
  return (
    <Kpi
      icon={<SunIcon />}
      label="Irradiance"
      value={value}
      detail={
        <>
          {site?.irradiance != null ? <p className="aim-kpi-sub">{skyLabel(site.irradiance)}</p> : null}
          {items ? <IrradianceStrip items={items} /> : null}
        </>
      }
    />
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
    <div className="aim-ring-wrap">
      <div className="aim-ring">
        <svg viewBox="0 0 120 120" aria-hidden="true">
          <circle cx="60" cy="60" r="48" fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth="10" />
          <circle
            cx="60"
            cy="60"
            r="48"
            fill="none"
            stroke={color}
            strokeWidth="10"
            strokeLinecap="round"
            strokeDasharray="276 26"
            transform="rotate(128 60 60)"
          />
        </svg>
        <div className="aim-ring-copy">
          <p className="aim-ring-value">{value}</p>
          <p className="aim-ring-label">{label}</p>
        </div>
      </div>
      {legend}
    </div>
  )
}

function LegendDot({ color, label }: { readonly color: string; readonly label: string }) {
  return (
    <li>
      <span className="aim-dot" style={{ background: color }} />
      {label}
    </li>
  )
}

function RankBar({ code, ratio }: { readonly code: string; readonly ratio: number }) {
  const width = Math.max(0, Math.min(ratio, 1)) * 100
  return (
    <div className="aim-rank">
      <Text size="sm" truncate>
        {code}
      </Text>
      <div className="aim-rank-track" aria-hidden>
        <div className="aim-rank-fill" style={{ width: `${width}%` }} />
      </div>
      <Text size="sm" ta="right">
        {ratio.toFixed(2)}
      </Text>
    </div>
  )
}

function Condition({
  icon,
  tint,
  color,
  label,
  value,
  unit,
}: {
  readonly icon: ReactNode
  readonly tint: string
  readonly color: string
  readonly label: string
  readonly value: string
  readonly unit?: string
}) {
  return (
    <div className="aim-condition">
      <span className="aim-condition-icon" style={{ background: tint, color }}>
        {icon}
      </span>
      <div>
        <p className="aim-condition-label">{label}</p>
        <p className="aim-condition-value"><span>{value}</span>{unit === undefined ? null : <span className="aim-condition-unit">{unit}</span>}</p>
      </div>
    </div>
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
  readings: readonly { string_id: string; deviation_ratio?: number | null }[] | undefined,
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
  readings: readonly { string_id: string; deviation_ratio?: number | null }[] | undefined,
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

const yieldBarFill = '#2fbf71'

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
    <section className="aim-card" aria-label="Yield today">
      <div className="aim-card-head">
        <h2 className="aim-card-title">Yield today</h2>
        <div className="aim-tabs" role="tablist" aria-label="Yield period">
          <button type="button" className="aim-tab is-active" role="tab" aria-selected="true">
            Day
          </button>
          <button type="button" className="aim-tab" role="tab" aria-selected="false" disabled title="Month view is not available">
            Month
          </button>
          <button type="button" className="aim-tab" role="tab" aria-selected="false" disabled title="Year view is not available">
            Year
          </button>
        </div>
      </div>
      <p className="aim-chart-key">
        <span className="aim-chart-swatch" style={{ background: yieldBarFill }} />
        Yield
      </p>
      {error != null ? <Text c="red">{plantHistoryErrorMessage(error, 'Could not load yield history')}</Text> : null}
      {pending ? <Text>Loading yield history</Text> : null}
      {!pending && error == null ? (
        hasYieldChartData(bars) ? (
          <div className="aim-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bars} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke="#eef1f5" vertical={false} />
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
    </section>
  )
}

function EnergyTrendChart({
  points,
  pending,
  error,
}: {
  readonly points: ReturnType<typeof powerTrendPoints>
  readonly pending: boolean
  readonly error: unknown
}) {
  return (
    <section className="aim-card" aria-label="Energy trend">
      <h2 className="aim-card-title">Energy trend</h2>
      <p className="aim-chart-key">
        <span className="aim-chart-swatch" style={{ background: '#1f9d55' }} />
        Active power (kW)
      </p>
      {error != null ? <Text c="red">{plantHistoryErrorMessage(error, 'Could not load power history')}</Text> : null}
      {pending ? <Text>Loading power history</Text> : null}
      {!pending && error == null && points.length > 0 ? (
        <div className="aim-chart">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="#eef1f5" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} width={48} />
              <Area
                type="monotone"
                dataKey="power_kw"
                stroke="#1f9d55"
                fill="#b7ebc9"
                strokeWidth={2}
                isAnimationActive={false}
                name="Active power"
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      ) : null}
      {!pending && error == null && points.length === 0 ? <Text>No power readings for this day</Text> : null}
    </section>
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
    <div aria-hidden style={{ width: 112, height: 36 }}>
      <LineChart width={112} height={36} data={points} margin={{ top: 4, right: 4, bottom: 4, left: 4 }}>
        <Line
          type="monotone"
          dataKey="irradiance"
          stroke="#f0b429"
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
    <section className="aim-card" aria-label="Last cycle">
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
    </section>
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
    <div>
      {truncated ? (
        <Text>The timeline is truncated. More alerts were confirmed in this window than this page shows.</Text>
      ) : null}
      {alerts.map((alert) => (
        <div key={alert.id} className="aim-alert-row">
          <span className={severityClass(alert.severity)}>{alert.severity}</span>
          <Link to={`/alerts/${alert.id}`}>{alert.fingerprint}</Link>
          <Text size="sm">{alert.status}</Text>
          <Text size="sm">{formatInTimeZone(alert.confirmed_at, timeZone)}</Text>
        </div>
      ))}
    </div>
  )
}
