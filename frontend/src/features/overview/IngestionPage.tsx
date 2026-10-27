import { LinesSkeleton, TableSkeleton } from '../../components/Skeletons.tsx'
import { Button, Progress, Stack, Table, Text, TextInput, Title } from '@mantine/core'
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

  return (
    <Stack className="aim-page-stack" gap={8}>
      <PageTitle>Ingestion health</PageTitle>
      <PlantStatus />
      <section className="aim-card" aria-label="Source health">
        <Title order={2}>Source health</Title>
        {sourceHealth.error != null ? (
          <Text c="red">{apiErrorMessage(sourceHealth.error, 'Could not load source health')}</Text>
        ) : null}
        {sourceHealth.data ? (
          <Stack gap={4}>
            <Text>{sourceHealth.data.ok ? 'Reachable' : 'Unreachable'}</Text>
            <Text size="sm">
              {sourceHealth.data.source_time === null
                ? 'No source time'
                : formatInTimeZone(sourceHealth.data.source_time, timeZone ?? 'UTC')}
            </Text>
          </Stack>
        ) : sourceHealth.isPending ? (
          <LinesSkeleton label="Loading source health" />
        ) : null}
      </section>
      <section className="aim-card" aria-label="Recent cycles">
        <Title order={2}>Recent cycles</Title>
        {cycles.error != null ? (
          <Text c="red">{apiErrorMessage(cycles.error, 'Could not load cycles')}</Text>
        ) : null}
        {cycles.data ? (
          <CycleTable
            cycles={cycles.data.items}
            truncated={cycles.data.total > cycles.data.items.length}
            timeZone={timeZone ?? 'UTC'}
          />
        ) : cycles.isPending && plantId !== null ? (
          <TableSkeleton label="Loading cycles" columns={7} />
        ) : null}
      </section>
      {canRun ? (
        <section className="aim-card" aria-label="Operations">
          <Title order={2}>Operations</Title>
          <form aria-label="Run cycle" onSubmit={handleRun}>
            <Stack gap="sm" maw={420}>
              <TextInput
                type="datetime-local"
                label="Window start"
                description={
                  timeZone === null
                    ? 'Waiting for the plant timezone.'
                    : `Read in ${timeZone} and sent with that offset.`
                }
                value={windowStart}
                onChange={(event) => {
                  setWindowStart(event.currentTarget.value)
                }}
                required
                disabled={timeZone === null}
              />
              <OfflineWrite>
                <Button type="submit" loading={runCycle.isPending} disabled={timeZone === null}>
                  Run cycle
                </Button>
              </OfflineWrite>
            </Stack>
          </form>
          {runCycle.data ? <RunReport result={runCycle.data} timeZone={timeZone ?? 'UTC'} /> : null}
          <OfflineWrite>
            <Button mt="md" loading={rebuild.isPending} onClick={() => rebuild.mutate()}>
              Rebuild baselines
            </Button>
          </OfflineWrite>
          {rebuild.data ? <RebuildReport result={rebuild.data} /> : null}
        </section>
      ) : null}
    </Stack>
  )
}

function CycleTable({
  cycles,
  truncated,
  timeZone,
}: {
  readonly cycles: readonly CycleItem[]
  readonly truncated: boolean
  readonly timeZone: string
}) {
  if (cycles.length === 0) {
    return <Text>No cycles</Text>
  }
  return (
    <Stack gap="sm">
      {truncated ? <Text>Showing the latest {cycles.length} cycles.</Text> : null}
      <Table striped>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Status</Table.Th>
            <Table.Th>Window start</Table.Th>
            <Table.Th>Window end</Table.Th>
            <Table.Th>Received</Table.Th>
            <Table.Th>Stored</Table.Th>
            <Table.Th>Rejected</Table.Th>
            <Table.Th>Stored of received</Table.Th>
            <Table.Th>Error</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {cycles.map((cycle) => (
            <Table.Tr key={cycle.id}>
              <Table.Td>
                <StatusMark kind={cycleMark(cycle.status)}>{cycle.status}</StatusMark>
              </Table.Td>
              <Table.Td>{formatInTimeZone(cycle.window_start, timeZone)}</Table.Td>
              <Table.Td>{formatInTimeZone(cycle.window_end, timeZone)}</Table.Td>
              <Table.Td>{cycle.readings_received}</Table.Td>
              <Table.Td>{cycle.readings_stored}</Table.Td>
              <Table.Td>{cycle.readings_rejected}</Table.Td>
              <Table.Td style={{ minWidth: '6rem' }}>
                <Progress
                  value={storedPercent(cycle.readings_stored, cycle.readings_received)}
                  color={statusColor(cycle.status) ?? 'gray'}
                  aria-label={`Stored ${cycle.readings_stored} of ${cycle.readings_received}`}
                />
              </Table.Td>
              <Table.Td>{cycle.error_summary ?? '—'}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Stack>
  )
}

function RunReport({ result, timeZone }: { readonly result: RunCycleResponse; readonly timeZone: string }) {
  return (
    <section className="aim-card" aria-label="Last run" aria-live="polite">
      <Title order={3}>Last run</Title>
      <Text>Status: {result.status}</Text>
      <Text>Received: {result.readings_received}</Text>
      <Text>Stored: {result.readings_stored}</Text>
      <Text>Rejected: {result.readings_rejected}</Text>
      <Text>
        Window: {formatInTimeZone(result.window_start, timeZone)} – {formatInTimeZone(result.window_end, timeZone)}
      </Text>
      {result.error_summary !== null ? <Text>Error: {result.error_summary}</Text> : null}
      {result.evaluation?.status === 'skipped' ? (
        <Text>Evaluation skipped: {result.evaluation.skip_reason}</Text>
      ) : result.evaluation != null ? (
        <Text>
          Evaluation normal {result.evaluation.normal}, abnormal {result.evaluation.abnormal}, flags{' '}
          {result.evaluation.flags}, confirmations {result.evaluation.confirmations}
        </Text>
      ) : null}
    </section>
  )
}

function RebuildReport({ result }: { readonly result: RebuildBaselinesResponse }) {
  return (
    <section className="aim-card" aria-label="Rebuild result">
      <Title order={3}>Rebuild result</Title>
      {result.reports.length === 0 ? (
        <Text>No baseline reports</Text>
      ) : (
        result.reports.map((report) => (
          <Text key={report.plant_id}>
            Samples used {report.samples_used}. Cells written {report.cells_written}.
          </Text>
        ))
      )}
    </section>
  )
}
