import { TableSkeleton } from '../../components/Skeletons.tsx'
import { Button, Checkbox, Group, NativeSelect, SegmentedControl, Stack, Text } from '@mantine/core'
import { Link, useSearchParams } from 'react-router'
import { PageTitle } from '../../components/PageTitle.tsx'
import { useCan } from '../auth/permissions.ts'
import { AlertMark, StatusMark, sentence } from '../../components/StatusMark.tsx'
import { formatInTimeZone } from '../../lib/time.ts'
import { useState } from 'react'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { formatIrradiance } from '../../lib/format.ts'
import { latestIrradiance } from '../overview/overviewStats.ts'
import { useRecentEnvironment } from '../overview/queries.ts'
import { HeatmapGrid, HeatmapLegend, type HeatmapMode } from './HeatmapGrid.tsx'
import {
  FLAG_EXPLANATION,
  formatElectrical,
  hasReading,
  heatmapStyle,
  heatmapTally,
  median,
  snapshotNotice,
  type HeatmapGroupModel,
  type HeatmapStringModel,
} from './heatmap.ts'
import {
  useAlertBadges,
  useDetectionThresholds,
  useFlags,
  useInverters,
  useInverterStringLists,
  useStringSnapshot,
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
  const latest = useStringSnapshot(plantId)
  const flags = useFlags(plantId)
  const alerts = useAlertBadges(plantId)
  const thresholds = useDetectionThresholds()
  const environment = useRecentEnvironment(plantId)
  const [inspected, setInspected] = useState<HeatmapStringModel | null>(null)
  const [searchParams, setSearchParams] = useSearchParams()
  // The inverter filter lives in the URL so the command palette (and a shared link) can open one inverter.
  const inverterFilter = searchParams.get('inverter') ?? 'all'
  function setInverterFilter(value: string) {
    setSearchParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (value === 'all') {
          next.delete('inverter')
        } else {
          next.set('inverter', value)
        }
        return next
      },
      { replace: true },
    )
  }
  const [deviationsOnly, setDeviationsOnly] = useState(false)
  const [mode, setMode] = useState<HeatmapMode>('category')
  const canMaintain = useCan('manage_maintenance')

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
      : heatmapStyle(inspected.monitored, inspected.deviationRatio, thresholds.low, thresholds.high, hasReading(inspected))

  const notice = snapshotNotice(latest.data, timeZone)
  const visibleGroups = inverterFilter === 'all' ? groups : groups.filter((group) => group.id === inverterFilter)
  const flagModels = (flags.data ?? []).map((flag) => ({ stringId: flag.string_id, fingerprint: flag.fingerprint }))
  const alertModels = alerts.alerts.map((alert) => ({
    id: alert.id,
    stringId: alert.string_id,
    status: alert.status,
    severity: alert.severity,
    recoveredAt: alert.recovered_at,
  }))
  const inspectedFlags = inspected === null ? [] : flagModels.filter((flag) => flag.stringId === inspected.id)
  const inspectedAlerts =
    inspected === null
      ? []
      : alertModels.filter(
        (alert) =>
          alert.stringId === inspected.id && (alert.status === 'open' || alert.status === 'acknowledged'),
      )
  const inspectedGroup = inspected === null ? undefined : groups.find((group) => group.strings.some((s) => s.id === inspected.id))
  const inverterSummaries = groups.map((group) => {
    const meta = inverters.find((inv) => inv.id === group.id)
    const tally = heatmapTally(group.strings, thresholds.low, thresholds.high)
    const ratios = group.strings
      .filter((string) => string.monitored && string.deviationRatio !== null)
      .map((string) => string.deviationRatio ?? 0)
    const groupMedian = median(ratios)
    const stringIds = new Set(group.strings.map((string) => string.id))
    const openAlertsCount = alertModels.filter(
      (alert) => stringIds.has(alert.stringId) && (alert.status === 'open' || alert.status === 'acknowledged'),
    ).length
    const flagsCount = flagModels.filter((flag) => stringIds.has(flag.stringId)).length
    return {
      group,
      meta,
      tally,
      groupMedian,
      openAlertsCount,
      flagsCount,
      needsAttention: tally.low > 0 || tally.high > 0 || openAlertsCount > 0,
      hasUnavailable: tally.noData > 0 || tally.noBaseline > 0 || tally.notMonitored > 0 || flagsCount > 0,
    }
  })
  const activeInverterSummary =
    inverterFilter === 'all' ? null : inverterSummaries.find((entry) => entry.group.id === inverterFilter) ?? null

  return (
    <Stack className="aim-page-stack aim-heatmap-stack" gap={12}>
      <PageTitle>Heatmap</PageTitle>
      <PlantStatus />
      <section className="aim-card aim-heatmap-controls" aria-label="Heatmap controls">
        <div className="aim-toolbar aim-heatmap-toolbar">
          <NativeSelect
            label="Inverter"
            value={inverterFilter}
            onChange={(event) => setInverterFilter(event.currentTarget.value)}
            data={[
              { value: 'all', label: 'All inverters' },
              ...inverters.map((inverter) => ({ value: inverter.id, label: inverter.code })),
            ]}
            w={160}
          />
          <div className="aim-control-group">
            <span className="aim-control-label">View mode</span>
            <SegmentedControl
              aria-label="Colour mode"
              value={mode}
              onChange={(value) => setMode(value === 'ratio' ? 'ratio' : 'category')}
              data={[
                { value: 'category', label: 'Status' },
                { value: 'ratio', label: 'Ratio' },
              ]}
            />
          </div>
          <Checkbox
            label="Deviations only"
            checked={deviationsOnly}
            onChange={(event) => setDeviationsOnly(event.currentTarget.checked)}
            className="aim-heatmap-check"
          />
          <div className="aim-toolbar-end aim-heatmap-env">
            <span className="aim-env-chip">
              Low &lt; <span className="aim-mono">{thresholds.low.toFixed(2)}</span> · High &gt;{' '}
              <span className="aim-mono">{thresholds.high.toFixed(2)}</span>
            </span>
            <span className="aim-env-chip">
              Irradiance <span className="aim-mono">{irradiance === null ? '—' : formatIrradiance(irradiance)}</span>
            </span>
            <span className="aim-env-chip">
              Ambient{' '}
              <span className="aim-mono">
                {latestPoint?.ambient_temp_c == null ? '—' : `${formatNumber(latestPoint.ambient_temp_c)} °C`}
              </span>
            </span>
            <span className="aim-env-chip">
              Wind{' '}
              <span className="aim-mono">
                {latestPoint?.wind_speed_ms == null ? '—' : `${formatNumber(latestPoint.wind_speed_ms)} m/s`}
              </span>
            </span>
          </div>
        </div>
        <HeatmapLegend mode={mode} />
      </section>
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
      {flags.error != null ? <Text c="red">Flags did not load, so flag marks are missing.</Text> : null}
      {alerts.error != null ? (
        <Text c="red">Some alerts did not load, so alarm marks may be missing.</Text>
      ) : null}
      {loading ? <TableSkeleton label="Loading heatmap" rows={3} columns={12} /> : null}
      {notice !== null && !loading ? (
        <p className="aim-notice" role="status" data-testid="snapshot-notice">
          {notice}
        </p>
      ) : null}
      {!loading && invertersQuery.isSuccess && inverters.length === 0 ? <Text>No inverters</Text> : null}
      {gridReady ? (
        <div className="aim-heatmap-body">
          <section className="aim-card aim-heatmap-grid-card" aria-label="String matrix panel">
            <div className="aim-card-head">
              <div className="aim-card-head-main">
                <h2 className="aim-card-title">
                  {activeInverterSummary
                    ? `${activeInverterSummary.group.name} (${activeInverterSummary.group.code})`
                    : 'Strings by inverter'}
                </h2>
              </div>
              <div className="aim-card-head-actions">
                {activeInverterSummary ? (
                  <button
                    type="button"
                    className="aim-panel-link aim-inline-btn"
                    onClick={() => setInverterFilter('all')}
                  >
                    All inverters
                  </button>
                ) : null}
                <span className="aim-meta" style={{ margin: 0 }}>
                  {visibleGroups.reduce((total, group) => total + group.strings.length, 0)} strings
                </span>
              </div>
            </div>
            {activeInverterSummary ? (
              <div className="aim-inv-focus-strip" aria-label="Selected inverter summary">
                <span>
                  Status:{' '}
                  <strong>{activeInverterSummary.meta?.active === false ? 'Inactive' : 'Active'}</strong>
                </span>
                {activeInverterSummary.meta?.logger_code ? (
                  <span>
                    Logger: <strong className="aim-mono">{activeInverterSummary.meta.logger_code}</strong>
                  </span>
                ) : null}
                <span>
                  Median ratio:{' '}
                  <strong className="aim-mono">
                    {activeInverterSummary.groupMedian === null ? '—' : activeInverterSummary.groupMedian.toFixed(2)}
                  </strong>
                </span>
                <span>
                  In range: <strong>{activeInverterSummary.tally.inRange}</strong>
                </span>
                {activeInverterSummary.tally.low > 0 ? (
                  <span className="aim-inv-chip-low">Low: {activeInverterSummary.tally.low}</span>
                ) : null}
                {activeInverterSummary.tally.high > 0 ? (
                  <span className="aim-inv-chip-high">High: {activeInverterSummary.tally.high}</span>
                ) : null}
                {activeInverterSummary.tally.noData > 0 ? (
                  <span>No data: {activeInverterSummary.tally.noData}</span>
                ) : null}
                {activeInverterSummary.tally.noBaseline > 0 ? (
                  <span>No baseline: {activeInverterSummary.tally.noBaseline}</span>
                ) : null}
                {activeInverterSummary.openAlertsCount > 0 ? (
                  <span className="aim-inv-chip-low">Alerts: {activeInverterSummary.openAlertsCount}</span>
                ) : null}
                {activeInverterSummary.flagsCount > 0 ? (
                  <span>Flags: {activeInverterSummary.flagsCount}</span>
                ) : null}
              </div>
            ) : null}
            <HeatmapGrid
              groups={visibleGroups}
              flags={flagModels}
              alerts={alertModels}
              lowRatio={thresholds.low}
              highRatio={thresholds.high}
              timeZone={timeZone}
              inspectedId={inspected?.id ?? null}
              onInspect={setInspected}
              mode={mode}
              deviationsOnly={deviationsOnly}
            />
          </section>
          <aside className="aim-card aim-reading" aria-label="Latest reading">
            <div className="aim-card-head">
              <h2 className="aim-card-title">{inspected === null ? 'Inverters & selection' : 'Selection'}</h2>
              {inspected === null ? (
                <span className="aim-meta" style={{ margin: 0 }}>
                  {inverterSummaries.length} inverters
                </span>
              ) : (
                <div className="aim-card-head-actions">
                  <button
                    type="button"
                    className="aim-panel-link aim-inline-btn"
                    onClick={() => setInspected(null)}
                  >
                    Inverters
                  </button>
                  <Link className="aim-panel-link" to={`/strings/${inspected.id}`}>
                    Open string
                  </Link>
                </div>
              )}
            </div>
            {inspected === null || inspectedStyle === null ? (
              <div className="aim-inv-aside">
                <p className="aim-selection-hint">
                  Click a cell (or Space) to inspect a string. Click an inverter to filter.
                </p>
                <div className="aim-inv-list" role="region" aria-label="Inverter comparison">
                  {inverterSummaries.map((item) => {
                    const selectedInv = inverterFilter === item.group.id
                    const stateKind = item.needsAttention
                      ? 'attention'
                      : item.hasUnavailable
                        ? 'unavailable'
                        : 'normal'
                    return (
                      <button
                        key={item.group.id}
                        type="button"
                        className={selectedInv ? 'aim-inv-row is-active' : 'aim-inv-row'}
                        data-inv-state={stateKind}
                        title={`${item.group.name} (${item.group.code}) · ${item.group.strings.length} strings`}
                        onClick={() => setInverterFilter(selectedInv ? 'all' : item.group.id)}
                      >
                        <span className="aim-inv-row-name">
                          <strong>{item.group.code}</strong>
                          <span className="aim-inv-row-count">{item.group.strings.length}</span>
                          {item.meta?.active === false ? (
                            <span className="aim-inv-badge is-muted">Inactive</span>
                          ) : null}
                        </span>
                        <span className="aim-inv-row-badges">
                          {item.tally.low > 0 ? (
                            <span className="aim-inv-badge is-low">{item.tally.low}L</span>
                          ) : null}
                          {item.tally.high > 0 ? (
                            <span className="aim-inv-badge is-high">{item.tally.high}H</span>
                          ) : null}
                          {item.openAlertsCount > 0 ? (
                            <span className="aim-inv-badge is-alert">{item.openAlertsCount}A</span>
                          ) : null}
                          {item.tally.noData > 0 ? (
                            <span className="aim-inv-badge is-muted">{item.tally.noData}ND</span>
                          ) : null}
                          {item.tally.noBaseline > 0 ? (
                            <span className="aim-inv-badge is-muted">{item.tally.noBaseline}NB</span>
                          ) : null}
                          {!item.needsAttention && item.tally.noData === 0 && item.tally.noBaseline === 0 ? (
                            <span className="aim-inv-badge is-ok">OK</span>
                          ) : null}
                        </span>
                        <span className="aim-mono aim-inv-row-median">
                          {item.groupMedian === null ? '—' : item.groupMedian.toFixed(2)}
                        </span>
                      </button>
                    )
                  })}
                </div>
              </div>
            ) : (
              <>
                <div className="aim-selection-summary">
                  <div>
                    <p className="aim-selection-code">{inspected.code}</p>
                    <p className="aim-meta" style={{ margin: 0 }}>
                      Inverter {inspectedGroup?.code ?? '—'}
                    </p>
                  </div>
                  <span className="aim-outcome-pill" data-tone={inspectedStyle.tone}>
                    {inspectedStyle.label}
                  </span>
                </div>
                <ReadingLine label="Selected string" value={inspected.code} />
                <ReadingLine label="Inverter" value={inspectedGroup?.code ?? '—'} />
                <ReadingLine label="Outcome" value={inspectedStyle.label} tone={inspectedStyle.tone} />
                <ReadingLine
                  label="Ratio"
                  value={inspected.deviationRatio == null ? '—' : inspected.deviationRatio.toFixed(2)}
                />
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
                <ReadingLine
                  label="Irradiance"
                  value={
                    latest.data?.state === 'last_daylight'
                      ? 'See string page'
                      : irradiance === null
                        ? '—'
                        : formatIrradiance(irradiance)
                  }
                />
                <ReadingLine
                  label="Observed"
                  value={inspected.observedAt == null ? '—' : formatInTimeZone(inspected.observedAt, timeZone)}
                />
                <ReadingLine label="Quality" value={inspected.quality ?? '—'} />
                <p className="aim-meta" style={{ marginTop: 8, marginBottom: 4 }}>
                  Ratio = actual ÷ expected current. Low below {thresholds.low.toFixed(2)}, high above{' '}
                  {thresholds.high.toFixed(2)}.
                </p>
                {inspectedFlags.map((flag) => (
                  <div key={flag.fingerprint} className="aim-reading-line" title={FLAG_EXPLANATION}>
                    <StatusMark kind="diag">Flag</StatusMark>
                    <strong>{flag.fingerprint}</strong>
                  </div>
                ))}
                {inspectedAlerts.map((alert) => (
                  <div key={alert.id} className="aim-reading-line">
                    <AlertMark severity={alert.severity} status={alert.status} recoveredAt={alert.recoveredAt} />
                    <Link className="aim-panel-link" to={`/alerts/${alert.id}`}>
                      Alert {sentence(alert.status)}
                    </Link>
                  </div>
                ))}
                {canMaintain ? (
                  <Group justify="flex-end" mt={10}>
                    <Button
                      component={Link}
                      to={`/maintenance?asset_type=string&asset_id=${inspected.id}`}
                      variant="default"
                    >
                      Create maintenance task
                    </Button>
                  </Group>
                ) : null}
              </>
            )}
          </aside>
        </div>
      ) : null}
    </Stack>
  )
}

function ReadingLine({
  label,
  value,
  tone,
}: {
  readonly label: string
  readonly value: string
  readonly tone?: string
}) {
  const toneClass =
    tone === 'low'
      ? 'aim-outcome-low'
      : tone === 'high'
        ? 'aim-outcome-high'
        : tone === 'normal'
          ? 'aim-outcome-normal'
          : tone === undefined
            ? ''
            : 'aim-outcome-muted'
  return (
    <div className="aim-reading-line">
      <span>{label}</span>
      <strong className={toneClass}>{value}</strong>
    </div>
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
