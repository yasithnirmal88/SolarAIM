import { ChartSkeleton, LinesSkeleton, TableSkeleton } from '../../components/Skeletons.tsx'
import { Anchor, SegmentedControl, Stack, Switch, Table, Text, Title } from '@mantine/core'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { getAccessToken } from '../../api/session.ts'
import { patchJson } from '../../api/json.ts'
import { OfflineWrite } from '../../components/OfflineWrite.tsx'
import { rememberInverterView, rememberStringView } from '../../lib/queryPersistence.ts'
import { tokenSubject } from '../../lib/tokenSubject.ts'
import { useCan } from '../auth/permissions.ts'
import { apiErrorMessage, showApiError } from '../../lib/apiError.ts'
import { formatInTimeZone } from '../../lib/time.ts'
import { chartPresets, isChartPreset, type ChartPreset } from './chartData.ts'
import {
  useAlertBadges,
  useInverter,
  useMaintenanceTasks,
  useString,
  useStringChart,
  type AlertItem,
  type MaintenanceItem,
  type StringItem,
} from './queries.ts'
import { StringChart } from './StringChart.tsx'
import { PageTitle } from '../../components/PageTitle.tsx'
import { AlertMark, StatusMark, sentence } from '../../components/StatusMark.tsx'

function notifyFailure(error: unknown, fallback: string): void {
  showApiError(error, fallback)
}

export function StringDetailPage() {
  const { stringId } = useParams()
  const id = stringId ?? null
  const { plantId, plant } = useSelectedPlant()
  const timeZone = plant?.timezone ?? 'UTC'
  const [preset, setPreset] = useState<ChartPreset>('24h')
  const stringQuery = useString(id)
  const inverterQuery = useInverter(stringQuery.data?.inverter_id ?? null)
  const chartQuery = useStringChart(id, plantId, preset)
  const alertsQuery = useAlertBadges(plantId)
  const tasksQuery = useMaintenanceTasks(plantId)
  const canToggle = useCan('toggle_monitored')
  const queryClient = useQueryClient()
  useEffect(() => {
    const subject = tokenSubject(getAccessToken())
    if (subject === null || id === null) {
      return
    }
    rememberStringView(subject, id)
  }, [id])
  useEffect(() => {
    const subject = tokenSubject(getAccessToken())
    const inverterId = stringQuery.data?.inverter_id
    if (subject === null || inverterId === undefined || inverterId === '') {
      return
    }
    rememberInverterView(subject, inverterId)
  }, [stringQuery.data?.inverter_id])
  const toggle = useMutation({
    mutationFn: (monitored: boolean) =>
      patchJson<StringItem>(`/api/v1/strings/${id}`, { monitored }),
    onSuccess: async (updated) => {
      queryClient.setQueryData(['strings', updated.id], updated)
      await queryClient.invalidateQueries({ queryKey: ['inverters', updated.inverter_id, 'strings'] })
    },
    onError: (error) => {
      notifyFailure(error, 'Could not update monitored')
    },
  })

  const stringAlerts =
    id === null
      ? []
      : alertsQuery.alerts.filter(
          (alert) =>
            alert.string_id === id && (alert.status === 'open' || alert.status === 'acknowledged'),
        )
  const stringTasks =
    id === null || tasksQuery.data === undefined
      ? []
      : tasksQuery.data.filter((task) => task.asset_id === id)

  return (
    <Stack className="aim-page-stack" gap={16}>
      <PageTitle>{stringQuery.data?.name ?? 'String'}</PageTitle>
      <div className="aim-breadcrumb">
        <Link
          className="aim-panel-link"
          to={stringQuery.data ? `/inverters?inverter=${stringQuery.data.inverter_id}` : '/inverters'}
        >
          ← Back to inverters &amp; heatmap
        </Link>
      </div>
      <PlantStatus />
      {id === null ? <Text>Missing string</Text> : null}
      {stringQuery.error != null ? (
        <Text c="red">{apiErrorMessage(stringQuery.error, 'Could not load the string')}</Text>
      ) : null}
      {stringQuery.isLoading ? (
        <section className="aim-card">
          <LinesSkeleton label="Loading string" />
        </section>
      ) : null}
      {stringQuery.data ? (
        <section className="aim-card aim-string-hero" aria-label="String overview">
          <div className="aim-string-hero-main">
            <p className="aim-hero-eyebrow">String telemetry &amp; configuration</p>
            <div className="aim-string-title-row">
              <h2 className="aim-hero-title">{stringQuery.data.name}</h2>
              <span className="aim-mono aim-string-code-pill">{stringQuery.data.code}</span>
              <span
                className="aim-inv-badge"
                data-badge-tone={stringQuery.data.active ? 'ok' : 'muted'}
              >
                {stringQuery.data.active ? 'Active' : 'Inactive'}
              </span>
            </div>
            <div className="aim-string-meta-row">
              <span>
                Inverter:{' '}
                <Link className="aim-panel-link" to={`/inverters?inverter=${stringQuery.data.inverter_id}`}>
                  {inverterQuery.data
                    ? `${inverterQuery.data.name} (${inverterQuery.data.code})`
                    : stringQuery.data.inverter_id}
                </Link>
              </span>
              {inverterQuery.data?.logger_code ? (
                <span>
                  Logger: <strong className="aim-mono">{inverterQuery.data.logger_code}</strong>
                </span>
              ) : null}
              <span>
                Input: <strong className="aim-mono">#{stringQuery.data.input_index}</strong>
              </span>
              {stringQuery.data.mppt_group !== null ? (
                <span>
                  MPPT: <strong className="aim-mono">{stringQuery.data.mppt_group}</strong>
                </span>
              ) : null}
            </div>
          </div>
          <div className="aim-string-hero-side">
            <div className="aim-string-status-pills">
              <span className="aim-hero-pill" data-state={stringAlerts.length > 0 ? 'alert' : 'ok'}>
                <StatusMark kind={stringAlerts.length > 0 ? 'p1' : 'ok'} size={12}>
                  {stringAlerts.length === 0
                    ? 'No open alerts'
                    : `${String(stringAlerts.length)} open alert${stringAlerts.length === 1 ? '' : 's'}`}
                </StatusMark>
              </span>
              <span className="aim-hero-pill">
                {stringTasks.length === 0
                  ? 'No maintenance tasks'
                  : `${String(stringTasks.length)} maintenance task${stringTasks.length === 1 ? '' : 's'}`}
              </span>
            </div>
            <div className="aim-string-monitor-box">
              {canToggle ? (
                <OfflineWrite>
                  <Switch
                    label="Monitored"
                    checked={stringQuery.data.monitored}
                    disabled={toggle.isPending}
                    onChange={(event) => {
                      toggle.mutate(event.currentTarget.checked)
                    }}
                  />
                </OfflineWrite>
              ) : (
                <Text size="sm" fw={500}>
                  Monitored: {stringQuery.data.monitored ? 'yes' : 'no'}
                </Text>
              )}
              {!stringQuery.data.monitored ? (
                <p className="aim-card-note" style={{ margin: '4px 0 0' }}>
                  Monitoring is paused; fault evaluation and alerts are suppressed for this string.
                </p>
              ) : null}
            </div>
          </div>
        </section>
      ) : null}

      <section className="aim-card" aria-label="History">
        <div className="aim-card-head">
          <div className="aim-card-head-main">
            <Title order={2} className="aim-card-title">
              Current and expected
            </Title>
            <p className="aim-card-note" style={{ margin: '2px 0 0' }}>
              Measured string current compared with baseline expected current and site irradiance.
            </p>
          </div>
          <div className="aim-card-head-actions">
            {chartQuery.data?.asOf != null ? (
              <span className="aim-env-chip">Readings as of {formatInTimeZone(chartQuery.data.asOf, timeZone)}</span>
            ) : null}
            <SegmentedControl
              aria-label="Chart range"
              value={preset}
              onChange={(value) => {
                if (isChartPreset(value)) {
                  setPreset(value)
                }
              }}
              data={chartPresets.map((item) => ({ label: item, value: item }))}
            />
          </div>
        </div>
        {chartQuery.error != null ? (
          <Text c="red">{apiErrorMessage(chartQuery.error, 'Could not load the chart')}</Text>
        ) : null}
        {plantId !== null && chartQuery.isPending && chartQuery.data === undefined ? (
          <ChartSkeleton label="Loading chart" height={320} />
        ) : null}
        {chartQuery.data ? (
          <StringChart
            readings={chartQuery.data.readings.items}
            environment={chartQuery.data.environment.items}
            evaluations={chartQuery.data.evaluations.items}
            timeZone={timeZone}
          />
        ) : null}
      </section>

      <div className="aim-string-bottom-grid">
        <section className="aim-card aim-panel-flush" aria-label="Open alerts">
          <div className="aim-panel-head">
            <div>
              <Title order={2} className="aim-card-title">
                Open alerts
              </Title>
              <p className="aim-card-note" style={{ margin: '2px 0 0' }}>
                Confirmed open or acknowledged faults on this string.
              </p>
            </div>
            <span className="aim-meta" style={{ margin: 0 }}>
              {stringAlerts.length}
            </span>
          </div>
          {alertsQuery.error != null ? (
            <Text c="red" m={12}>
              {apiErrorMessage(alertsQuery.error, 'Could not load alerts')}
            </Text>
          ) : null}
          {alertsQuery.isLoading ? <TableSkeleton label="Loading alerts" rows={3} /> : null}
          {alertsQuery.isSuccess ? <AlertTable alerts={stringAlerts} timeZone={timeZone} /> : null}
        </section>

        <section className="aim-card aim-panel-flush" aria-label="Maintenance">
          <div className="aim-panel-head">
            <div>
              <Title order={2} className="aim-card-title">
                Maintenance
              </Title>
              <p className="aim-card-note" style={{ margin: '2px 0 0' }}>
                Inspection or repair tasks linked to this string.
              </p>
            </div>
            <span className="aim-meta" style={{ margin: 0 }}>
              {stringTasks.length}
            </span>
          </div>
          {tasksQuery.error != null ? (
            <Text c="red" m={12}>
              {apiErrorMessage(tasksQuery.error, 'Could not load maintenance')}
            </Text>
          ) : null}
          {tasksQuery.isLoading ? <TableSkeleton label="Loading maintenance" rows={3} /> : null}
          {tasksQuery.isSuccess ? <TaskTable tasks={stringTasks} /> : null}
        </section>
      </div>
    </Stack>
  )
}

function AlertTable({
  alerts,
  timeZone,
}: {
  readonly alerts: readonly AlertItem[]
  readonly timeZone: string
}) {
  if (alerts.length === 0) {
    return (
      <div className="aim-empty-panel">
        <Text size="sm" c="dimmed">
          No open alerts
        </Text>
      </div>
    )
  }
  return (
    <div className="aim-table-wrap">
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Fingerprint</Table.Th>
            <Table.Th>Severity</Table.Th>
            <Table.Th>Status</Table.Th>
            <Table.Th>Confirmed</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {alerts.map((alert) => (
            <Table.Tr key={alert.id} className={alert.status === 'open' ? 'aim-row-unack' : undefined}>
              <Table.Td>
                <Anchor className="aim-id" component={Link} to={`/alerts/${alert.id}`}>
                  {alert.fingerprint}
                </Anchor>
              </Table.Td>
              <Table.Td>
                <AlertMark severity={alert.severity} status={alert.status} recoveredAt={alert.recovered_at} />
              </Table.Td>
              <Table.Td>{alert.recovered_at === null ? sentence(alert.status) : `${sentence(alert.status)} · Recovered`}</Table.Td>
              <Table.Td className="aim-time">{formatInTimeZone(alert.confirmed_at, timeZone)}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </div>
  )
}

function TaskTable({ tasks }: { readonly tasks: readonly MaintenanceItem[] }) {
  if (tasks.length === 0) {
    return (
      <div className="aim-empty-panel">
        <Text size="sm" c="dimmed">
          No maintenance tasks
        </Text>
      </div>
    )
  }
  return (
    <div className="aim-table-wrap">
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Title</Table.Th>
            <Table.Th>Status</Table.Th>
            <Table.Th>Assignee</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {tasks.map((task) => (
            <Table.Tr key={task.id}>
              <Table.Td>{task.title}</Table.Td>
              <Table.Td>
                <span className="aim-inv-badge" data-badge-tone={task.status === 'completed' ? 'ok' : 'muted'}>
                  {sentence(task.status)}
                </span>
              </Table.Td>
              <Table.Td>{task.assignee ?? '—'}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </div>
  )
}
