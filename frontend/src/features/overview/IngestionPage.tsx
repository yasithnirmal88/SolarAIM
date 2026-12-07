import { LinesSkeleton, TableSkeleton } from '../../components/Skeletons.tsx'
import { Button, Drawer, Progress, Stack, Table, Text, TextInput } from '@mantine/core'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { postJson } from '../../api/json.ts'
import type { components } from '../../api/schema.d.ts'
import { OfflineWrite } from '../../components/OfflineWrite.tsx'
import { useCan } from '../auth/permissions.ts'
import { apiErrorMessage, showApiError } from '../../lib/apiError.ts'
import { formatInTimeZone, plantLocalToOffsetIso } from '../../lib/time.ts'
import {
  plantQueryPrefix,
  useRecentCycles,
  useSourceHealth,
  type CycleItem,
  type RebuildBaselinesResponse,
  type RunCycleResponse,
} from './queries.ts'
import { PageTitle } from '../../components/PageTitle.tsx'
import { StatusMark, cycleMark } from '../../components/StatusMark.tsx'

type RunCycleRequest = components['schemas']['RunCycleRequest']
type RebuildBaselinesRequest = components['schemas']['RebuildBaselinesRequest']

function notifyFailure(error: unknown, fallback: string): void {
  showApiError(error, fallback)
}

function storedPercent(stored: number, received: number): number {
  if (received <= 0) {
    return 0
  }
  return Math.min(100, Math.max(0, (stored / received) * 100))
}

function statusColor(status: string): string | undefined {
  if (status === 'failed') {
    return 'red'
  }
  if (status === 'partial') {
    return 'yellow'
  }
  if (status === 'succeeded') {
    return 'green'
  }
  return undefined
}

export function IngestionPage() {
  const { plantId, plant } = useSelectedPlant()
  const timeZone = plant?.timezone ?? null
  const canRun = useCan('run_operations')
  const cycles = useRecentCycles(plantId)
  const sourceHealth = useSourceHealth()
  const queryClient = useQueryClient()
  const [windowStart, setWindowStart] = useState('')

  const runCycle = useMutation({
    mutationFn: (window_start: string) => {
      const body: RunCycleRequest = { window_start }
      return postJson<RunCycleResponse>('/api/v1/operations/run-cycle', body)
    },
    onSuccess: async () => {
      if (plantId === null) {
        return
      }
      await queryClient.invalidateQueries({ queryKey: plantQueryPrefix(plantId) })
      await queryClient.invalidateQueries({ queryKey: ['operations', 'source-health'] })
    },
    onError: (error) => {
      notifyFailure(error, 'Run cycle failed')
    },
  })

  const rebuild = useMutation({
    mutationFn: () => {
      const body: RebuildBaselinesRequest = {}
      return postJson<RebuildBaselinesResponse>('/api/v1/operations/rebuild-baselines', body)
    },
    onSuccess: async () => {
      if (plantId === null) {
        return
      }
      await queryClient.invalidateQueries({ queryKey: plantQueryPrefix(plantId) })
    },
    onError: (error) => {
      notifyFailure(error, 'Rebuild baselines failed')
    },
  })

  function handleRun(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    if (timeZone === null) {
      return
    }
    try {
      runCycle.mutate(plantLocalToOffsetIso(windowStart, timeZone))
    } catch (error) {
      notifyFailure(error, 'Enter a date and time')
    }
  }

  const items = cycles.data?.items ?? []
  const latest = items[0]
  const succeeded = items.filter((cycle) => cycle.status === 'succeeded').length
  const rejected = items.reduce((total, cycle) => total + cycle.readings_rejected, 0)
  const zone = timeZone ?? 'UTC'

  const sourceState = sourceHealth.error != null ? 'error' : sourceHealth.data?.ok === false ? 'alarm' : 'normal'
  const cycleState = latest === undefined ? 'idle' : latest.status
  return (
    <Stack className="aim-page-stack" gap={8}>
      <PageTitle>Ingestion health</PageTitle>
      <div className="aim-page-intro">
        <p className="aim-page-subtitle">
          Track source reachability, recent ingestion cycles, rejected readings, and evaluation runs.
        </p>
      </div>
      <PlantStatus />
      <div className="aim-kpis aim-kpis-4 aim-ingestion-kpis">
        <section className="aim-kpi" aria-label="Source health" data-state={sourceState}>
          <p className="aim-kpi-label">Source</p>
          {sourceHealth.error != null ? (
            <p className="aim-kpi-sub">{apiErrorMessage(sourceHealth.error, 'Could not load source health')}</p>
          ) : sourceHealth.data ? (
            <>
              <p className={sourceHealth.data.ok ? 'aim-kpi-value is-text' : 'aim-kpi-value is-text aim-text-alarm'}>
                {sourceHealth.data.ok ? 'Reachable' : 'Unreachable'}
              </p>
              <p className="aim-kpi-sub">
                {sourceHealth.data.source_time === null
                  ? 'No source time'
                  : `Source time ${formatInTimeZone(sourceHealth.data.source_time, zone)}`}
              </p>
            </>
          ) : sourceHealth.isPending ? (
            <LinesSkeleton label="Loading source health" lines={1} />
          ) : null}
        </section>
        <div className="aim-kpi" data-status={cycleState}>
          <p className="aim-kpi-label">Last cycle</p>
          <p className="aim-kpi-value is-text">{latest === undefined ? '—' : latest.status}</p>
          <p className="aim-kpi-sub">
            {latest === undefined ? 'No cycles yet' : `Window ${formatInTimeZone(latest.window_start, zone)}`}
          </p>
        </div>
        <div className="aim-kpi" data-state={items.length > 0 && succeeded < items.length ? 'warning' : 'normal'}>
          <p className="aim-kpi-label">Succeeded</p>
          <p className="aim-kpi-value">
            {items.length === 0 ? '—' : `${succeeded}/${items.length}`}
          </p>
          <p className="aim-kpi-sub">Of the cycles listed below</p>
        </div>
        <div className="aim-kpi" data-state={rejected > 0 ? 'warning' : 'normal'}>
          <p className="aim-kpi-label">Rejected readings</p>
          <p className="aim-kpi-value">{items.length === 0 ? '—' : rejected}</p>
          <p className="aim-kpi-sub">Of the cycles listed below</p>
        </div>
      </div>
      {canRun ? (
        <section className="aim-card aim-ops-panel" aria-label="Operations">
          <div className="aim-panel-head">
            <div className="aim-panel-head-main">
              <h2 className="aim-card-title">Operations</h2>
              <p className="aim-panel-desc">Process a specific window immediately or rebuild the stored baselines.</p>
            </div>
          </div>
          <div className="aim-ops-bar">
            <form className="aim-ops-form" aria-label="Run cycle" onSubmit={handleRun}>
              <TextInput
                type="datetime-local"
                label="Window start"
                description={
                  timeZone === null ? 'Waiting for the plant timezone.' : `Read in ${timeZone} and sent with that offset.`
                }
                value={windowStart}
                onChange={(event) => {
                  setWindowStart(event.currentTarget.value)
                }}
                required
                disabled={timeZone === null}
                w={240}
              />
              <OfflineWrite>
                <Button type="submit" loading={runCycle.isPending} disabled={timeZone === null}>
                  Run cycle
                </Button>
              </OfflineWrite>
            </form>
            <OfflineWrite>
              <Button variant="default" loading={rebuild.isPending} onClick={() => rebuild.mutate()}>
                Rebuild baselines
              </Button>
            </OfflineWrite>
          </div>
        </section>
      ) : null}
      {runCycle.data ? <RunReport result={runCycle.data} timeZone={zone} /> : null}
      {rebuild.data ? <RebuildReport result={rebuild.data} /> : null}
      <section className="aim-card aim-panel-flush aim-ingestion-log" aria-label="Recent cycles">
        <div className="aim-panel-head">
          <div className="aim-panel-head-main">
            <h2 className="aim-card-title">Recent cycles</h2>
            <p className="aim-panel-desc">Cycle logs with stored counts, duration, and any source error.</p>
          </div>
          {cycles.data && cycles.data.total > items.length ? (
            <span className="aim-meta">Showing the latest {items.length} cycles.</span>
          ) : null}
        </div>
        {cycles.error != null ? (
          <Text c="red" m={8} className="aim-inline-error">
            {apiErrorMessage(cycles.error, 'Could not load cycles')}
          </Text>
        ) : null}
        {cycles.data ? (
          <CycleTable cycles={items} timeZone={zone} />
        ) : cycles.isPending && plantId !== null ? (
          <TableSkeleton label="Loading cycles" columns={7} />
        ) : null}
      </section>
    </Stack>
  )
}

function durationText(cycle: CycleItem): string {
  if (cycle.finished_at === null) {
    return 'running'
  }
  const seconds = Math.max(0, (Date.parse(cycle.finished_at) - Date.parse(cycle.started_at)) / 1000)
  return seconds < 60 ? `${seconds.toFixed(1)} s` : `${Math.round(seconds / 60)} min`
}

function CycleTable({ cycles, timeZone }: { readonly cycles: readonly CycleItem[]; readonly timeZone: string }) {
  const [openId, setOpenId] = useState<string | null>(null)
  if (cycles.length === 0) {
    return (
      <Text m={8} className="aim-empty-state">
        No cycles
      </Text>
    )
  }
  const open = cycles.find((cycle) => cycle.id === openId)
  const failedCount = cycles.filter((cycle) => cycle.status === 'failed').length
  const partialCount = cycles.filter((cycle) => cycle.status === 'partial').length
  const succeededCount = cycles.filter((cycle) => cycle.status === 'succeeded').length
  return (
    <div>
      <div className="aim-cycle-summary" aria-label="Cycle summary">
        <span className="aim-summary-chip is-ok">Succeeded {succeededCount}</span>
        {partialCount > 0 ? <span className="aim-summary-chip is-warning">Partial {partialCount}</span> : null}
        {failedCount > 0 ? <span className="aim-summary-chip is-failed">Failed {failedCount}</span> : null}
        <span className="aim-summary-chip is-muted">{cycles.length} listed</span>
      </div>
      <div className="aim-table-wrap">
        <Table className="aim-ingestion-table">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Status</Table.Th>
              <Table.Th>Window</Table.Th>
              <Table.Th className="aim-num">Received</Table.Th>
              <Table.Th className="aim-num">Stored</Table.Th>
              <Table.Th className="aim-num">Rejected</Table.Th>
              <Table.Th>Stored of received</Table.Th>
              <Table.Th>Duration</Table.Th>
              <Table.Th>Error</Table.Th>
              <Table.Th w={64}>
                <span className="aim-sr-only">Details</span>
              </Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
          {cycles.map((cycle) => (
            <Table.Tr
              key={cycle.id}
              className={
                cycle.id === openId ? 'aim-row-selected' : cycle.status === 'failed' ? 'aim-row-failed' : undefined
              }
            >
              <Table.Td>
                <StatusMark kind={cycleMark(cycle.status)}>{cycle.status}</StatusMark>
              </Table.Td>
              <Table.Td className="aim-time">
                {formatInTimeZone(cycle.window_start, timeZone)} – {formatInTimeZone(cycle.window_end, timeZone)}
              </Table.Td>
              <Table.Td className="aim-num">{cycle.readings_received}</Table.Td>
              <Table.Td className="aim-num">{cycle.readings_stored}</Table.Td>
              <Table.Td className="aim-num">{cycle.readings_rejected}</Table.Td>
              <Table.Td style={{ minWidth: '6rem' }}>
                <Progress
                  size="sm"
                  value={storedPercent(cycle.readings_stored, cycle.readings_received)}
                  color={statusColor(cycle.status) ?? 'gray'}
                  aria-label={`Stored ${cycle.readings_stored} of ${cycle.readings_received}`}
                />
              </Table.Td>
              <Table.Td className="aim-time">{durationText(cycle)}</Table.Td>
              <Table.Td className="aim-cell-clip" title={cycle.error_summary ?? undefined}>
                {cycle.error_summary ?? '—'}
              </Table.Td>
              <Table.Td>
                <Button
                  size="compact-xs"
                  variant="default"
                  aria-label={`Details for cycle ${formatInTimeZone(cycle.window_start, timeZone)}`}
                  onClick={() => setOpenId(cycle.id)}
                >
                  Details
                </Button>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
        </Table>
      </div>
      <Drawer opened={open !== undefined} onClose={() => setOpenId(null)} position="right" title="Cycle detail">
        {open ? <CycleDetail cycle={open} timeZone={timeZone} /> : null}
      </Drawer>
    </div>
  )
}

function CycleDetail({ cycle, timeZone }: { readonly cycle: CycleItem; readonly timeZone: string }) {
  const rows: [string, string][] = [
    ['Status', cycle.status],
    ['Window start', formatInTimeZone(cycle.window_start, timeZone)],
    ['Window end', formatInTimeZone(cycle.window_end, timeZone)],
    ['Started', formatInTimeZone(cycle.started_at, timeZone)],
    ['Finished', cycle.finished_at === null ? 'not finished' : formatInTimeZone(cycle.finished_at, timeZone)],
    ['Duration', durationText(cycle)],
    ['Source', cycle.source_key],
    ['Received', String(cycle.readings_received)],
    ['Stored', String(cycle.readings_stored)],
    ['Rejected', String(cycle.readings_rejected)],
    ['Stored of received', `${storedPercent(cycle.readings_stored, cycle.readings_received).toFixed(0)} %`],
  ]
  return (
    <Stack gap={6} aria-label="Cycle detail" role="region">
      <p className="aim-form-section">Cycle</p>
      {rows.map(([label, value]) => (
        <div className="aim-kv" key={label}>
          <span>{label}</span>
          <strong>{value}</strong>
        </div>
      ))}
      <p className="aim-form-section">Error</p>
      <Text size="sm" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
        {cycle.error_summary ?? 'No error'}
      </Text>
      <p className="aim-form-section">Id</p>
      <Text size="xs" className="aim-mono">
        {cycle.id}
      </Text>
    </Stack>
  )
}

function RunReport({ result, timeZone }: { readonly result: RunCycleResponse; readonly timeZone: string }) {
  return (
    <section className="aim-card aim-report-card" aria-label="Last run" aria-live="polite">
      <div className="aim-report-head">
        <div>
          <h2 className="aim-card-title">Last run</h2>
          <p className="aim-panel-desc">Result of the most recently requested cycle.</p>
        </div>
        <StatusMark kind={cycleMark(result.status)}>{result.status}</StatusMark>
      </div>
      <div className="aim-report-grid">
        <Text>Status: {result.status}</Text>
        <Text>Received: {result.readings_received}</Text>
        <Text>Stored: {result.readings_stored}</Text>
        <Text>Rejected: {result.readings_rejected}</Text>
        <Text>
          Window: {formatInTimeZone(result.window_start, timeZone)} – {formatInTimeZone(result.window_end, timeZone)}
        </Text>
        {result.error_summary !== null ? <Text className="aim-inline-error">Error: {result.error_summary}</Text> : null}
        {result.evaluation?.status === 'skipped' ? (
          <Text>Evaluation skipped: {result.evaluation.skip_reason}</Text>
        ) : result.evaluation != null ? (
          <Text>
            Evaluation normal {result.evaluation.normal}, abnormal {result.evaluation.abnormal}, flags{' '}
            {result.evaluation.flags}, confirmations {result.evaluation.confirmations}
          </Text>
        ) : null}
      </div>
    </section>
  )
}

function RebuildReport({ result }: { readonly result: RebuildBaselinesResponse }) {
  return (
    <section className="aim-card aim-report-card" aria-label="Rebuild result">
      <div className="aim-report-head">
        <div>
          <h2 className="aim-card-title">Rebuild result</h2>
          <p className="aim-panel-desc">Baseline samples used and cells written during the rebuild.</p>
        </div>
      </div>
      <div className="aim-report-grid">
        {result.reports.length === 0 ? (
          <Text>No baseline reports</Text>
        ) : (
          result.reports.map((report) => (
            <Text key={report.plant_id}>
              Samples used {report.samples_used}. Cells written {report.cells_written}.
            </Text>
          ))
        )}
      </div>
    </section>
  )
}
