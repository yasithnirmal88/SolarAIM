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
  formatElectrical,
  hasReading,
  heatmapStyle,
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

  return (
    <Stack className="aim-page-stack" gap={8}>
      <PageTitle>Heatmap</PageTitle>
      <PlantStatus />
      <div className="aim-toolbar">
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
        <SegmentedControl
          aria-label="Colour mode"
          value={mode}
          onChange={(value) => setMode(value === 'ratio' ? 'ratio' : 'category')}
          data={[
            { value: 'category', label: 'Status' },
            { value: 'ratio', label: 'Ratio' },
          ]}
        />
        <Checkbox
          label="Deviations only"
          checked={deviationsOnly}
          onChange={(event) => setDeviationsOnly(event.currentTarget.checked)}
          style={{ alignSelf: 'center' }}
        />
        <span className="aim-toolbar-end aim-meta" style={{ alignSelf: 'center', margin: 0 }}>
          Low below <span className="aim-mono">{thresholds.low.toFixed(2)}</span>, high above{' '}
          <span className="aim-mono">{thresholds.high.toFixed(2)}</span> · Irradiance{' '}
          <span className="aim-mono">{irradiance === null ? '—' : formatIrradiance(irradiance)}</span> · Ambient{' '}
          <span className="aim-mono">
            {latestPoint?.ambient_temp_c == null ? '—' : `${formatNumber(latestPoint.ambient_temp_c)} °C`}
          </span>{' '}
          · Wind{' '}
          <span className="aim-mono">
            {latestPoint?.wind_speed_ms == null ? '—' : `${formatNumber(latestPoint.wind_speed_ms)} m/s`}
          </span>
        </span>
      </div>
      <HeatmapLegend mode={mode} />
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
        <div className="aim-heatmap-body" style={{ gridTemplateColumns: 'minmax(0, 1fr) 320px' }}>
          <section className="aim-card" aria-label="String matrix panel">
            <div className="aim-card-head">
              <h2 className="aim-card-title">Strings by inverter</h2>
              <span className="aim-meta" style={{ margin: 0 }}>
                {visibleGroups.reduce((total, group) => total + group.strings.length, 0)} strings
              </span>
            </div>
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
              <h2 className="aim-card-title">Selection</h2>
              {inspected === null ? null : (
                <Link className="aim-panel-link" to={`/strings/${inspected.id}`}>
                  Open string
                </Link>
              )}
            </div>
            {inspected === null || inspectedStyle === null ? (
              <p className="aim-card-note">Click a cell to select a string. Ctrl-click opens it.</p>
            ) : (
              <>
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
                {inspectedFlags.map((flag) => (
                  <div key={flag.fingerprint} className="aim-reading-line">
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
                  <Group justify="flex-end" mt={8}>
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
