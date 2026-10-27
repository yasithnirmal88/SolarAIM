import { ChartSkeleton, SkeletonBar, TableSkeleton } from '../../components/Skeletons.tsx'
import { Stack, Table, Text } from '@mantine/core'
import { PageTitle } from '../../components/PageTitle.tsx'
import { AlertMark, StatusMark, cycleMark, sentence } from '../../components/StatusMark.tsx'
import { type ReactNode, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartTooltipCard } from '../../components/ChartTooltip.tsx'
import { firstPayload } from '../../lib/chartPayload.ts'
import { useChartPalette } from '../../app/chartPalette.ts'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { PerformanceCard } from '../reports/PerformanceCard.tsx'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { formatEnergyKwh, formatIrradiance, formatPowerKw } from '../../lib/format.ts'
import {
  formatInTimeZone,
  formatShortInTimeZone,
  HOUR_MS,
  parseInstant,
  plantReadingsDayAnchor,
  windowEndsAtNow,
} from '../../lib/time.ts'
import { heatmapStyle, snapshotNotice } from '../strings/heatmap.ts'
import {
  useDetectionThresholds,
  useInverters,
  useInverterStringLists,
  useLatestReadings,
  useStringSnapshot,
} from '../strings/queries.ts'
import { skyLabel } from './conditions.ts'
import { daySeries, formatDelta, kpiDelta, sameTimeYesterday, valueNear } from './kpiTrend.ts'
import { rankLowestStrings, stringShortLabel, type StringRanking } from './stringRanking.ts'
import {
  activeAlarms,
  addSeverity,
  countBySeverity,
  latestIrradiance,
  severityPageTruncated,
} from './overviewStats.ts'
import {
  useAlertTimeline,
  useAlertsByStatus,
  useFlagCount,
  usePlantDailyYield,
  usePlantDetail,
  usePlantReading,
  usePlantReadingsToday,
  useEnvironmentLastDay,
  usePlantReadingsYesterday,
  useRecentEnvironment,
  type AlertItem,
  type PlantDetail,
} from './queries.ts'
import {
  dailyYieldBars,
  dailyYieldErrorMessage,
  hasYieldChartData,
  hourlyYieldBars,
  monthLabel,
  monthlyYieldBars,
  plantHistoryErrorMessage,
  powerTrendPoints,
  yieldBeforeFirstReading,
  type PeriodYieldBar,
} from './yieldToday.ts'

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
  const snapshot = useStringSnapshot(plantId)
  const dayAnchor = useMemo(() => {
    void plantReadingsToday.dataUpdatedAt
    return plantReadingsDayAnchor(new Date(), reading.data?.observed_at)
  }, [plantReadingsToday.dataUpdatedAt, reading.data?.observed_at])
  const [yieldPeriod, setYieldPeriod] = useState<YieldPeriod>('day')
  const monthYield = usePlantDailyYield(plantId, timeZone, 'month', yieldPeriod === 'month')
  const yearYield = usePlantDailyYield(plantId, timeZone, 'year', yieldPeriod === 'year')
  const yieldBars = useMemo(
    () => hourlyYieldBars(plantReadingsToday.data?.items ?? [], dayAnchor, timeZone),
    [plantReadingsToday.data?.items, dayAnchor, timeZone],
  )
  const yieldBefore = useMemo(
    () => yieldBeforeFirstReading(plantReadingsToday.data?.items ?? [], dayAnchor, timeZone),
    [plantReadingsToday.data?.items, dayAnchor, timeZone],
  )
  const monthBars = useMemo(
    () => dailyYieldBars(monthYield.data?.items ?? [], monthYield.year, monthYield.month),
    [monthYield.data?.items, monthYield.year, monthYield.month],
  )
  const yearBars = useMemo(
    () => monthlyYieldBars(yearYield.data?.items ?? [], yearYield.year),
    [yearYield.data?.items, yearYield.year],
  )
  const yieldView: YieldView =
    yieldPeriod === 'day'
      ? {
          title: 'Yield today',
          bars: yieldBars,
          axisInterval: 2,
          pending: plantReadingsToday.isPending && plantId !== null,
          error: plantReadingsToday.error == null ? null : plantHistoryErrorMessage(plantReadingsToday.error, 'Could not load yield history'),
          empty: 'No yield readings for this day',
          note:
            yieldBefore === null
              ? null
              : `Stored readings start at ${yieldBefore.at}. The ${formatEnergyKwh(yieldBefore.kwh)} produced before then is in Yield today but not in an hourly bar.`,
        }
      : yieldPeriod === 'month'
        ? {
            title: `Yield by day, ${monthLabel(monthYield.year, monthYield.month)}`,
            bars: monthBars,
            axisInterval: 'preserveStartEnd',
            pending: monthYield.isPending && plantId !== null,
            error: monthYield.error == null ? null : dailyYieldErrorMessage(monthYield.error),
            empty: 'No yield readings this month',
            note: null,
          }
        : {
            title: `Yield by month, ${String(yearYield.year)}`,
            bars: yearBars,
            axisInterval: 0,
            pending: yearYield.isPending && plantId !== null,
            error: yearYield.error == null ? null : dailyYieldErrorMessage(yearYield.error),
            empty: 'No yield readings this year',
            note: null,
          }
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
  const active =
    openAlerts.data !== undefined && acknowledgedAlerts.data !== undefined
      ? activeAlarms(openAlerts.data.items, acknowledgedAlerts.data.items)
      : null
  const [alarmView, setAlarmView] = useState<'active' | 'recent'>('active')
  const site = latestSite(environment.data?.items)
  const { zeroCurrentA, minIrradianceWm2, staleToleranceMinutes } = thresholds
  const ranking = useMemo(
    () =>
      rankLowestStrings(
        invertersQuery.data ?? [],
        stringQueries.map((query) => query.data),
        latest.data?.items,
        site?.irradiance,
        { zeroCurrentA, minIrradianceWm2, staleToleranceMinutes },
      ),
    [
      invertersQuery.data,
      stringQueries,
      latest.data?.items,
      site?.irradiance,
      zeroCurrentA,
      minIrradianceWm2,
      staleToleranceMinutes,
    ],
  )
  const stringLabels = useMemo(() => {
    const inverterCodes = new Map((invertersQuery.data ?? []).map((inverter) => [inverter.id, inverter.code]))
    const labels = new Map<string, string>()
    for (const query of stringQueries) {
      for (const item of query.data ?? []) {
        labels.set(item.id, stringShortLabel(item, inverterCodes.get(item.inverter_id)))
      }
    }
    return labels
  }, [invertersQuery.data, stringQueries])
  const inRange = useMemo(
    () => countInRange(stringQueries.map((query) => query.data), latest.data?.items, thresholds.low, thresholds.high),
    [stringQueries, latest.data?.items, thresholds.low, thresholds.high],
  )

  const matrixGroups = (invertersQuery.data ?? [])
    .map((inverter, index) => ({ inverter, strings: stringQueries[index]?.data ?? [] }))
    .sort((left, right) => left.inverter.code.localeCompare(right.inverter.code))
  const matrixByString = new Map((snapshot.data?.items ?? []).map((item) => [item.string_id, item]))
  const matrixNotice = snapshotNotice(snapshot.data, timeZone)
  const loadingPower = reading.isPending && plantId !== null
  const powerValue =
    reading.error != null
      ? 'Could not load plant power'
      : reading.data
        ? reading.data.active_power_kw === null
          ? 'No plant reading'
          : formatPowerKw(reading.data.active_power_kw)
        : loadingPower
          ? 'Loading plant power'
          : '—'
  const yieldToday = reading.data
    ? reading.data.daily_yield_kwh === null
      ? 'No daily yield'
      : formatEnergyKwh(reading.data.daily_yield_kwh)
    : loadingPower
      ? 'Loading energy'
      : '—'
  const totalYield = reading.data?.total_yield_kwh == null ? '—' : formatEnergyKwh(reading.data.total_yield_kwh)
  const irradianceValue =
    environment.error != null
      ? 'Could not load environment'
      : site === undefined
        ? 'Loading irradiance'
        : site.irradiance === null
          ? 'No environment'
          : formatIrradiance(site.irradiance)

  const yesterdayReadings = usePlantReadingsYesterday(plantId)
  const environmentDay = useEnvironmentLastDay(plantId)
  const readingYesterdayAt = sameTimeYesterday(reading.data?.observed_at)
  const yesterdayPlant = (pick: (item: { active_power_kw: number | null; daily_yield_kwh: number | null; total_yield_kwh: number | null }) => number | null) =>
    readingYesterdayAt === null ? null : valueNear(yesterdayReadings.data?.items, pick, readingYesterdayAt)
  const environmentItems = environmentDay.data?.items
  const newestEnvironmentAt = environmentItems?.reduce<string | null>(
    (newest, item) => (newest === null || Date.parse(item.observed_at) > Date.parse(newest) ? item.observed_at : newest),
    null,
  )
  const environmentYesterdayAt = sameTimeYesterday(newestEnvironmentAt)
  const yesterdayEnvironment = (pick: (item: { irradiance_w_m2: number | null; module_temp_c: number | null; wind_speed_ms: number | null }) => number | null) =>
    environmentYesterdayAt === null ? null : valueNear(environmentItems, pick, environmentYesterdayAt)
  const deltas = {
    power: formatDelta(kpiDelta(reading.data?.active_power_kw, yesterdayPlant((item) => item.active_power_kw)), formatPowerKw),
    yieldToday: formatDelta(kpiDelta(reading.data?.daily_yield_kwh, yesterdayPlant((item) => item.daily_yield_kwh)), formatEnergyKwh),
    totalYield: formatDelta(kpiDelta(reading.data?.total_yield_kwh, yesterdayPlant((item) => item.total_yield_kwh)), formatEnergyKwh),
    irradiance: formatDelta(kpiDelta(site?.irradiance, yesterdayEnvironment((item) => item.irradiance_w_m2)), formatIrradiance),
    module: formatDelta(kpiDelta(site?.module, yesterdayEnvironment((item) => item.module_temp_c)), (value) => formatTemp(value)),
    wind: formatDelta(kpiDelta(site?.wind, yesterdayEnvironment((item) => item.wind_speed_ms)), (value) => `${formatNumber(value)} m/s`),
  }
  const sparks = {
    power: powerPoints.map((point) => point.power_kw),
    yieldToday: daySeries(plantReadingsToday.data?.items, (item) => item.daily_yield_kwh, dayAnchor, timeZone),
    irradiance: daySeries(environmentItems, (item) => item.irradiance_w_m2, dayAnchor, timeZone),
    module: daySeries(environmentItems, (item) => item.module_temp_c, dayAnchor, timeZone),
    wind: daySeries(environmentItems, (item) => item.wind_speed_ms, dayAnchor, timeZone),
  }

  return (
    <Stack className="aim-page-stack" gap={8}>
      <PageTitle>Overview</PageTitle>
      <PlantStatus />
      {detail.error != null ? <Text c="red">{apiErrorMessage(detail.error, 'Could not load the plant')}</Text> : null}
      {reading.error != null ? <Text c="red">{apiErrorMessage(reading.error, 'Could not load plant power')}</Text> : null}
      {environment.error != null ? (
        <Text c="red">{apiErrorMessage(environment.error, 'Could not load environment')}</Text>
      ) : null}
      <div className="aim-toolbar" style={{ alignItems: 'baseline' }}>
        {detail.data ? (
          <h2 className="aim-card-title" style={{ margin: 0 }}>{detail.data.name}</h2>
        ) : detail.isPending && plantId !== null ? (
          <SkeletonBar width={180} height={14} />
        ) : null}
        {readingsAsOf !== null ? (
          <p className="aim-meta" style={{ margin: 0 }}>Readings as of {formatInTimeZone(readingsAsOf, timeZone)}</p>
        ) : null}
        <CycleStrip plant={detail.data} timeZone={timeZone} />
      </div>
      <div className="aim-kpis" aria-label="Key figures">
        <Kpi label="Power" region="Power" value={powerValue} delta={deltas.power} spark={<Sparkline values={sparks.power} />} />
        <section aria-label="Energy" style={{ display: 'contents' }}>
          <Kpi label="Yield today" value={yieldToday} delta={deltas.yieldToday} spark={<Sparkline values={sparks.yieldToday} />} />
          <Kpi label="Total yield" value={totalYield} delta={deltas.totalYield} />
        </section>
        <Kpi
          label="Irradiance"
          value={irradianceValue}
          sub={site?.irradiance != null ? skyLabel(site.irradiance) : undefined}
          delta={deltas.irradiance}
          spark={<Sparkline values={sparks.irradiance} />}
        />
        <Kpi
          label="Module temp"
          value={formatTemp(site?.module ?? null)}
          sub={`Ambient ${formatTemp(site?.ambient ?? null)}`}
          delta={deltas.module}
          spark={<Sparkline values={sparks.module} />}
        />
        <Kpi
          label="Wind"
          value={site?.wind == null ? '—' : `${formatNumber(site.wind)} m/s`}
          delta={deltas.wind}
          spark={<Sparkline values={sparks.wind} />}
        />
        <Kpi
          label="Strings in range"
          region="Strings"
          value={latest.isSuccess ? String(inRange) : '—'}
          sub={`Monitored ${detail.data?.monitored_count ?? '—'} / ${detail.data?.string_count ?? '—'}`}
          delta="—"
          deltaTitle="No string-range history is stored for yesterday"
          to="/inverters"
        />
        <div className="aim-kpi">
          <p className="aim-kpi-label">
            Open alarms {openAlertTotal === null ? '' : `(${openAlertTotal})`}
          </p>
          <div className="aim-kpi-alarms" aria-label="Open alarms by priority">
            <StatusMark kind="p1" title="High">{`High: ${severity?.high ?? '–'}`}</StatusMark>
            <StatusMark kind="p2" title="Medium">{`Medium: ${severity?.medium ?? '–'}`}</StatusMark>
            <StatusMark kind="p3" title="Low">{`Low: ${severity?.low ?? '–'}`}</StatusMark>
          </div>
          <section aria-label="Flags" className="aim-kpi-sub">
            <StatusMark kind="diag" size={10}>{`Flags ${flags.data?.total ?? '–'}`}</StatusMark>
            {severity?.other ? ` · Other: ${severity.other}` : null}
          </section>
          <KpiDelta value="—" title="No alarm-count history is stored for yesterday" />
          {severityIncomplete ? <p className="aim-kpi-sub">Severity counts are incomplete.</p> : null}
          {flags.error != null ? <p className="aim-kpi-sub">{apiErrorMessage(flags.error, 'Could not load flags')}</p> : null}
        </div>
      </div>
      <div className="aim-split">
        <EnergyTrendChart
          points={powerPoints}
          pending={plantReadingsToday.isPending && plantId !== null}
          error={plantReadingsToday.error}
        />
        <section className="aim-card" aria-label="Active alarms">
          <div className="aim-card-head">
            <h2 className="aim-card-title">Active alarms</h2>
            <div className="aim-tabs" role="tablist" aria-label="Alarm list">
              <button
                type="button"
                className={alarmView === 'active' ? 'aim-tab is-active' : 'aim-tab'}
                role="tab"
                aria-selected={alarmView === 'active'}
                onClick={() => setAlarmView('active')}
              >
                {`Active${openAlertTotal === null ? '' : ` (${String(openAlertTotal)})`}`}
              </button>
              <button
                type="button"
                className={alarmView === 'recent' ? 'aim-tab is-active' : 'aim-tab'}
                role="tab"
                aria-selected={alarmView === 'recent'}
                onClick={() => setAlarmView('recent')}
              >
                {`Last 24 h${timeline.data === undefined ? '' : ` (${String(timeline.data.alerts.length)})`}`}
              </button>
            </div>
            <Link className="aim-panel-link" to="/alerts">All alerts</Link>
          </div>
          {alarmView === 'active' ? (
            <>
              <p className="aim-card-note">Unacknowledged and acknowledged, not yet resolved. Same set as Open alarms.</p>
              {openAlerts.error != null || acknowledgedAlerts.error != null ? (
                <Text c="red">{apiErrorMessage(openAlerts.error ?? acknowledgedAlerts.error, 'Could not load alerts')}</Text>
              ) : null}
              {active === null ? (
                plantId !== null && (openAlerts.isPending || acknowledgedAlerts.isPending) ? (
                  <TableSkeleton label="Loading alerts" rows={4} columns={4} />
                ) : null
              ) : (
                <AlertTimeline
                  alerts={active}
                  truncated={severityIncomplete}
                  truncatedText="Only the first 200 open and 200 acknowledged alarms are listed."
                  empty="No active alarms"
                  timeZone={timeZone}
                  stringLabels={stringLabels}
                />
              )}
            </>
          ) : (
            <section aria-label="Alert timeline">
              <p className="aim-card-note">Confirmed in the last 24 hours, any status</p>
              {timeline.error != null ? <Text c="red">{apiErrorMessage(timeline.error, 'Could not load alerts')}</Text> : null}
              {timeline.data === undefined ? (
                timeline.isPending && plantId !== null ? <TableSkeleton label="Loading alerts" rows={4} columns={4} /> : null
              ) : (
                <AlertTimeline
                  alerts={timeline.data.alerts}
                  truncated={timeline.data.truncated}
                  truncatedText="The timeline is truncated. More alerts were confirmed in this window than this page shows."
                  empty="No alerts in the last 24 hours"
                  timeZone={timeZone}
                  stringLabels={stringLabels}
                />
              )}
            </section>
          )}
        </section>
      </div>
      <div className="aim-row3">
        <YieldChart view={yieldView} period={yieldPeriod} onPeriod={setYieldPeriod} />
        <section className="aim-card" aria-label="String ranking">
          <div className="aim-card-head">
            <h2 className="aim-card-title">Lowest strings</h2>
            <span className="aim-meta" style={{ margin: 0 }}>Actual ÷ expected, latest cycle</span>
          </div>
          {latest.error != null ? (
            <Text c="red">{apiErrorMessage(latest.error, 'Could not load latest readings')}</Text>
          ) : latest.data === undefined ? null : (
            <RankingBody ranking={ranking} lowRatio={thresholds.low} />
          )}
        </section>
        <section className="aim-card" aria-label="String matrix">
          <div className="aim-card-head">
            <h2 className="aim-card-title">String matrix</h2>
            <Link className="aim-panel-link" to="/inverters">Open heatmap</Link>
          </div>
          {matrixNotice === null ? null : (
            <p className="aim-notice" role="status" data-testid="matrix-notice">
              {matrixNotice}
            </p>
          )}
          <div className="aim-matrix" style={{ gridTemplateColumns: `72px repeat(${Math.max(1, ...matrixGroups.map((group) => group.strings.length))}, minmax(4px, 10px))` }}>
            {matrixGroups.map((group) => (
              <div key={group.inverter.id} style={{ display: 'contents' }}>
                <span className="aim-matrix-rowhead" style={{ fontSize: 11 }} title={group.inverter.name}>{group.inverter.code}</span>
                {[...group.strings]
                  .sort((left, right) => left.input_index - right.input_index || left.code.localeCompare(right.code))
                  .map((string) => {
                    const item = matrixByString.get(string.id)
                    const ratio = item?.deviation_ratio ?? null
                    const tone = heatmapStyle(
                      string.monitored,
                      ratio,
                      thresholds.low,
                      thresholds.high,
                      snapshot.data === undefined || item !== undefined,
                    ).tone
                    return <span key={string.id} className="aim-cell" data-tone={tone} style={{ height: 10, cursor: 'default' }} title={string.code} />
                  })}
              </div>
            ))}
          </div>
          <p className="aim-meta" style={{ marginTop: 6 }}>Grey in range · orange low · blue high · hatched no baseline · outlined no data</p>
        </section>
      </div>
      <PerformanceCard plantId={plantId} timeZone={timeZone} />
    </Stack>
  )
}

function Kpi({
  label,
  value,
  sub,
  spark,
  delta,
  deltaTitle,
  region,
  to,
}: {
  readonly label: string
  readonly value: string
  readonly sub?: string
  readonly spark?: ReactNode
  readonly delta?: string
  readonly deltaTitle?: string
  readonly region?: string
  readonly to?: string
}) {
  const numeric = /^[-\d.,]+\s?\S*$/.test(value) || value === '—'
  const body = (
    <>
      <p className="aim-kpi-label">{label}</p>
      {value.startsWith('Loading') ? (
        <p className="aim-kpi-value" aria-busy="true">
          <span className="aim-sr-only">{value}</span>
          <SkeletonBar width="70%" height={16} />
        </p>
      ) : (
        <p className={numeric ? 'aim-kpi-value' : 'aim-kpi-value is-text'}>{value}</p>
      )}
      {sub === undefined ? null : <p className="aim-kpi-sub">{sub}</p>}
      {delta === undefined ? null : <KpiDelta value={delta} title={deltaTitle} />}
      {spark}
    </>
  )
  if (to !== undefined) {
    return (
      <Link className="aim-kpi" to={to} aria-label={region} role={region === undefined ? undefined : 'region'}>
        {body}
      </Link>
    )
  }
  return region === undefined ? (
    <div className="aim-kpi">{body}</div>
  ) : (
    <section className="aim-kpi" aria-label={region}>
      {body}
    </section>
  )
}

function KpiDelta({ value, title }: { readonly value: string; readonly title?: string }) {
  const direction = value.startsWith('▲') ? 'up' : value.startsWith('▼') ? 'down' : 'flat'
  return (
    <p
      className="aim-kpi-delta"
      data-direction={direction}
      title={title ?? (value === '—' ? 'No stored reading near the same time yesterday' : 'Change vs the same time yesterday')}
    >
      <span className="aim-kpi-delta-value">{value}</span> vs yest.
    </p>
  )
}

/** Today's stored values as a tiny line; hidden with fewer than two points. */
function Sparkline({ values }: { readonly values: readonly (number | null)[] }) {
  const palette = useChartPalette()
  const data = values.filter((value): value is number => value !== null).map((value) => ({ value }))
  if (data.length < 2) {
    return null
  }
  return (
    <div className="aim-kpi-spark" aria-hidden>
      <LineChart width={48} height={18} data={data} margin={{ top: 2, right: 0, bottom: 2, left: 0 }}>
        <Line type="linear" dataKey="value" stroke={palette.line} strokeWidth={1} dot={false} isAnimationActive={false} />
      </LineChart>
    </div>
  )
}

function RankingBody({ ranking, lowRatio }: { readonly ranking: StringRanking; readonly lowRatio: number }) {
  if (ranking.kind === 'no-readings') {
    return <Text>No string readings yet</Text>
  }
  if (ranking.kind === 'no-environment') {
    return <Text>No irradiance reading for the latest cycle, so strings are not ranked</Text>
  }
  if (ranking.kind === 'low-irradiance') {
    return (
      <Text>
        Irradiance is {formatIrradiance(ranking.irradiance)}. Strings are ranked in daylight only, as detection does.
      </Text>
    )
  }
  if (ranking.kind === 'none-eligible') {
    return <Text>No ranked strings</Text>
  }
  return (
    <div>
      {ranking.items.map((item) => (
        <RankBar key={item.code} code={item.code} label={item.label} ratio={item.ratio} lowRatio={lowRatio} />
      ))}
    </div>
  )
}

function RankBar({
  code,
  label,
  ratio,
  lowRatio,
}: {
  readonly code: string
  readonly label: string
  readonly ratio: number
  readonly lowRatio: number
}) {
  const scale = 1.5
  const width = (Math.max(0, Math.min(ratio, scale)) / scale) * 100
  return (
    <div className="aim-kv">
      <span title={code}>{label}</span>
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
        <span className="aim-ratio-bar" aria-hidden>
          <span className={ratio < lowRatio ? 'is-low' : ''} style={{ width: `${width}%` }} />
          <i style={{ left: `${(lowRatio / scale) * 100}%` }} />
        </span>
        <span className="aim-mono">{ratio.toFixed(2)}</span>
      </span>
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


type YieldPeriod = 'day' | 'month' | 'year'

interface YieldView {
  readonly title: string
  readonly bars: readonly PeriodYieldBar[]
  readonly axisInterval: number | 'preserveStartEnd'
  readonly pending: boolean
  readonly error: string | null
  readonly empty: string
  readonly note: string | null
}

const YIELD_PERIODS: readonly { readonly value: YieldPeriod; readonly label: string }[] = [
  { value: 'day', label: 'Day' },
  { value: 'month', label: 'Month' },
  { value: 'year', label: 'Year' },
]

function YieldChart({
  view,
  period,
  onPeriod,
}: {
  readonly view: YieldView
  readonly period: YieldPeriod
  readonly onPeriod: (period: YieldPeriod) => void
}) {
  const palette = useChartPalette()
  const yieldBarFill = palette.bar
  return (
    <section className="aim-card" aria-label="Yield today">
      <div className="aim-card-head">
        <h2 className="aim-card-title">{view.title}</h2>
        <div className="aim-tabs" role="tablist" aria-label="Yield period">
          {YIELD_PERIODS.map((option) => (
            <button
              key={option.value}
              type="button"
              className={option.value === period ? 'aim-tab is-active' : 'aim-tab'}
              role="tab"
              aria-selected={option.value === period}
              onClick={() => onPeriod(option.value)}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>
      <p className="aim-chart-key">
        <span className="aim-chart-swatch" style={{ background: yieldBarFill }} />
        Yield (kWh)
      </p>
      {view.error !== null ? <Text c="red">{view.error}</Text> : null}
      {view.pending ? <ChartSkeleton label="Loading yield history" /> : null}
      {!view.pending && view.error === null ? (
        hasYieldChartData(view.bars) ? (
          <>
            <div className="aim-chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={[...view.bars]} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                  <CartesianGrid stroke={palette.grid} vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: palette.axis }} stroke={palette.grid} tickLine={false} interval={view.axisInterval} />
                  <YAxis tick={{ fontSize: 11, fill: palette.axis }} stroke={palette.grid} tickLine={false} width={56} />
                  <Tooltip
                    cursor={{ fill: palette.grid }}
                    isAnimationActive={false}
                    content={({ active, payload }) => {
                      const bar = active ? firstPayload<PeriodYieldBar>(payload) : null
                      return bar === null ? null : (
                        <ChartTooltipCard
                          title={bar.label}
                          rows={[{ name: 'Yield', value: formatEnergyKwh(bar.yield_kwh), colour: yieldBarFill }]}
                        />
                      )
                    }}
                  />
                  <Bar dataKey="yield_kwh" fill={yieldBarFill} radius={[2, 2, 0, 0]} isAnimationActive={false} name="Yield" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            {view.note === null ? null : <p className="aim-card-note">{view.note}</p>}
          </>
        ) : (
          <Text>{view.empty}</Text>
        )
      ) : null}
    </section>
  )
}

const DAY_MINUTES = 24 * 60
const DAY_TICKS = [0, 180, 360, 540, 720, 900, 1080, 1260, 1440]

function formatMinuteTick(minute: number): string {
  return `${String(Math.floor(minute / 60)).padStart(2, '0')}:00`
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
  const palette = useChartPalette()
  return (
    <section className="aim-card" aria-label="Energy trend">
      <div className="aim-card-head">
        <h2 className="aim-card-title">Power today</h2>
        <p className="aim-chart-key" style={{ margin: 0 }}>
          <span className="aim-chart-swatch" style={{ background: palette.line }} />
          Active power (kW)
        </p>
      </div>
      {error != null ? <Text c="red">{plantHistoryErrorMessage(error, 'Could not load power history')}</Text> : null}
      {pending ? <ChartSkeleton label="Loading power history" /> : null}
      {!pending && error == null && points.length > 0 ? (
        <div className="aim-chart">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <defs>
                <linearGradient id="aim-power-fill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={palette.areaTop} />
                  <stop offset="100%" stopColor={palette.areaBottom} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke={palette.grid} vertical={false} />
              <XAxis
                dataKey="minute"
                type="number"
                domain={[0, DAY_MINUTES]}
                ticks={DAY_TICKS}
                tickFormatter={formatMinuteTick}
                tick={{ fontSize: 11, fill: palette.axis }} stroke={palette.grid} tickLine={false}
              />
              <YAxis tick={{ fontSize: 11, fill: palette.axis }} stroke={palette.grid} tickLine={false} width={48} />
              <Tooltip
                cursor={{ stroke: palette.cursor, strokeWidth: 1, strokeDasharray: '3 3' }}
                isAnimationActive={false}
                content={({ active, payload }) => {
                  const point = active ? firstPayload<ReturnType<typeof powerTrendPoints>[number]>(payload) : null
                  return point === null ? null : (
                    <ChartTooltipCard
                      title={point.label}
                      rows={[{ name: 'Active power', value: formatPowerKw(point.power_kw), colour: palette.line }]}
                    />
                  )
                }}
              />
              <Area
                type="monotone"
                dataKey="power_kw"
                stroke={palette.line}
                fill="url(#aim-power-fill)"
                strokeWidth={1.5}
                activeDot={{ r: 3.5, stroke: palette.tooltipBg, strokeWidth: 1.5, fill: palette.line }}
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

function CycleStrip({ plant, timeZone }: { readonly plant: PlantDetail | undefined; readonly timeZone: string }) {
  const cycle = plant?.last_cycle ?? null
  return (
    <section className="aim-meta" aria-label="Last cycle" style={{ margin: 0 }}>
      {plant === undefined ? null : cycle === null ? (
        <StatusMark kind="off" size={11}>Last cycle: none</StatusMark>
      ) : (
        <StatusMark kind={cycleMark(cycle.status)} size={11}>
          Last cycle {cycle.status} · {formatInTimeZone(cycle.window_start, timeZone)} – {formatInTimeZone(cycle.window_end, timeZone)}
        </StatusMark>
      )}
    </section>
  )
}

function AlertTimeline({
  alerts,
  truncated,
  truncatedText,
  empty,
  timeZone,
  stringLabels,
}: {
  readonly alerts: readonly AlertItem[]
  readonly truncated: boolean
  readonly truncatedText: string
  readonly empty: string
  readonly timeZone: string
  readonly stringLabels: ReadonlyMap<string, string>
}) {
  if (alerts.length === 0) {
    return <Text>{empty}</Text>
  }
  return (
    <div>
      {truncated ? (
        <Text>{truncatedText}</Text>
      ) : null}
      <div className="aim-table-wrap">
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Priority</Table.Th>
              <Table.Th>Alarm</Table.Th>
              <Table.Th>String</Table.Th>
              <Table.Th>Status</Table.Th>
              <Table.Th>Confirmed</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {alerts.map((alert) => (
              <Table.Tr
                key={alert.id}
                className={
                  alert.status === 'open'
                    ? 'aim-row-unack'
                    : alert.status === 'resolved' || alert.recovered_at !== null
                      ? 'aim-row-muted'
                      : undefined
                }
              >
                <Table.Td>
                  <AlertMark severity={alert.severity} status={alert.status} recoveredAt={alert.recovered_at} />
                </Table.Td>
                <Table.Td>
                  <Link className="aim-id" to={`/alerts/${alert.id}`}>{alert.fingerprint}</Link>
                </Table.Td>
                <Table.Td style={{ whiteSpace: 'nowrap' }}>{stringLabels.get(alert.string_id) ?? 'String'}</Table.Td>
                <Table.Td>{sentence(alert.status)}</Table.Td>
                <Table.Td className="aim-time" title={formatInTimeZone(alert.confirmed_at, timeZone)}>
                  {formatShortInTimeZone(alert.confirmed_at, timeZone)}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </div>
    </div>
  )
}
