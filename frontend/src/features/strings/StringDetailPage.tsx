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
import { AlertMark } from '../../components/StatusMark.tsx'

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
    <Stack className="aim-page-stack" gap={8}>
      <PageTitle>{stringQuery.data?.name ?? 'String'}</PageTitle>
      <PlantStatus />
      {id === null ? <Text>Missing string</Text> : null}
      {stringQuery.error != null ? (
        <Text c="red">{apiErrorMessage(stringQuery.error, 'Could not load the string')}</Text>
      ) : null}
      {stringQuery.isLoading ? <LinesSkeleton label="Loading string" /> : null}
      {stringQuery.data ? (
        <Stack gap={4}>
          <Text>{stringQuery.data.code}</Text>
          <Text>
            Inverter:{' '}
            {inverterQuery.data
              ? `${inverterQuery.data.name} (${inverterQuery.data.code})`
              : stringQuery.data.inverter_id}
          </Text>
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
            <Text>Monitored: {stringQuery.data.monitored ? 'yes' : 'no'}</Text>
          )}
        </Stack>
      ) : null}
      <section className="aim-card" aria-label="History">
        <Title order={2}>Current and expected</Title>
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
        {chartQuery.error != null ? (
          <Text c="red">{apiErrorMessage(chartQuery.error, 'Could not load the chart')}</Text>
        ) : null}
        {plantId !== null && chartQuery.isPending && chartQuery.data === undefined ? (
          <ChartSkeleton label="Loading chart" height={320} />
        ) : null}
        {chartQuery.data?.asOf != null ? (
          <Text>Readings as of {formatInTimeZone(chartQuery.data.asOf, timeZone)}</Text>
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
      <section className="aim-card" aria-label="Open alerts">
        <Title order={2}>Open alerts</Title>
        {alertsQuery.error != null ? (
          <Text c="red">{apiErrorMessage(alertsQuery.error, 'Could not load alerts')}</Text>
        ) : null}
        {alertsQuery.isLoading ? <TableSkeleton label="Loading alerts" rows={3} /> : null}
        {alertsQuery.isSuccess ? (
          <AlertTable alerts={stringAlerts} timeZone={timeZone} />
        ) : null}
      </section>
      <section className="aim-card" aria-label="Maintenance">
        <Title order={2}>Maintenance</Title>
        {tasksQuery.error != null ? (
          <Text c="red">{apiErrorMessage(tasksQuery.error, 'Could not load maintenance')}</Text>
        ) : null}
        {tasksQuery.isLoading ? <TableSkeleton label="Loading maintenance" rows={3} /> : null}
        {tasksQuery.isSuccess ? <TaskTable tasks={stringTasks} /> : null}
      </section>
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
    return <Text>No open alerts</Text>
  }
  return (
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
          <Table.Tr key={alert.id}>
            <Table.Td>
              <Anchor component={Link} to={`/alerts/${alert.id}`}>
                {alert.fingerprint}
              </Anchor>
            </Table.Td>
            <Table.Td>
              <AlertMark severity={alert.severity} status={alert.status} recoveredAt={alert.recovered_at} />
            </Table.Td>
            <Table.Td>{alert.recovered_at === null ? alert.status : `${alert.status} Recovered`}</Table.Td>
            <Table.Td>{formatInTimeZone(alert.confirmed_at, timeZone)}</Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  )
}

function TaskTable({ tasks }: { readonly tasks: readonly MaintenanceItem[] }) {
  if (tasks.length === 0) {
    return <Text>No maintenance tasks</Text>
  }
  return (
    <Table>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>Title</Table.Th>
          <Table.Th>Status</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {tasks.map((task) => (
          <Table.Tr key={task.id}>
            <Table.Td>{task.title}</Table.Td>
            <Table.Td>{task.status}</Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  )
}
