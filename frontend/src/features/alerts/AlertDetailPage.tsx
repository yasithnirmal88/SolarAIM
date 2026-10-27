import { LinesSkeleton } from '../../components/Skeletons.tsx'
import { Anchor, Button, Stack, Table, Text, Textarea, Title } from '@mantine/core'
import { useMemo, useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router'
import type { components } from '../../api/schema.d.ts'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { OfflineWrite } from '../../components/OfflineWrite.tsx'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { alertLoadErrorMessage } from './alertErrors.ts'
import { formatInTimeZone } from '../../lib/time.ts'
import { useCan } from '../auth/permissions.ts'
import { alertBadgeText } from '../strings/heatmap.ts'
import {
  useAcknowledgeAlert,
  useAlertDetail,
  useAlertNotifications,
  useResolveAlert,
  useStringCodes,
  type NotificationHistory,
} from './queries.ts'
import { PageTitle } from '../../components/PageTitle.tsx'
import { AlertMark } from '../../components/StatusMark.tsx'

type EvaluationItem = components['schemas']['EvaluationResponse']
type DeliveryItem = NotificationHistory['items'][number]

export function AlertDetailPage() {
  const { alertId } = useParams()
  const id = alertId ?? null
  const { plantId, plant } = useSelectedPlant()
  const timeZone = plant?.timezone ?? 'UTC'
  const alertQuery = useAlertDetail(id)
  const deliveries = useAlertNotifications(id, alertQuery.isSuccess)
  const canAcknowledge = useCan('acknowledge_alerts')
  const canResolve = useCan('resolve_alerts')
  const canManageMaintenance = useCan('manage_maintenance')
  const acknowledge = useAcknowledgeAlert(id, plantId)
  const resolve = useResolveAlert(id, plantId)
  const [note, setNote] = useState('')
  const stringIds = useMemo(
    () => (alertQuery.data === undefined ? [] : [alertQuery.data.string_id]),
    [alertQuery.data],
  )
  const codes = useStringCodes(stringIds)
  const alert = alertQuery.data

  function submitResolve(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    const trimmed = note.trim()
    if (trimmed === '') {
      return
    }
    resolve.mutate(trimmed)
  }

  return (
    <Stack className="aim-page-stack" gap={8}>
      <PageTitle>Alert</PageTitle>
      <PlantStatus />
      {id === null ? <Text>Missing alert</Text> : null}
      {alertQuery.error != null && alert === undefined ? (
        <section className="aim-card" role="alert" aria-label="Alert unavailable">
          <Text c="red">{alertLoadErrorMessage(alertQuery.error)}</Text>
          <Anchor component={Link} to="/alerts">
            Back to alerts
          </Anchor>
        </section>
      ) : null}
      {alert === undefined ? (
        alertQuery.isPending && alertQuery.error == null && id !== null ? <LinesSkeleton label="Loading alert" lines={5} /> : null
      ) : (
        <>
          <Stack gap={4}>
            <Text>
              String:{' '}
              <Anchor component={Link} to={`/strings/${alert.string_id}`}>
                {codes.get(alert.string_id) ?? alert.string_id}
              </Anchor>
            </Text>
            <Text>Fingerprint: {alert.fingerprint}</Text>
            <AlertMark severity={alert.severity} status={alert.status} recoveredAt={alert.recovered_at} withLabel={false} />
            <Text component="span">{alertBadgeText(alert.recovered_at)}</Text>
            <Text>Severity: {alert.severity}</Text>
            <Text aria-label="Alert status">{alert.status}</Text>
            <Text>First detected: {formatInTimeZone(alert.first_detected_at, timeZone)}</Text>
            <Text>Confirmed: {formatInTimeZone(alert.confirmed_at, timeZone)}</Text>
            <Text>Last seen: {formatInTimeZone(alert.last_seen_at, timeZone)}</Text>
            <Text>
              Recovered:{' '}
              {alert.recovered_at === null ? 'Not recovered' : formatInTimeZone(alert.recovered_at, timeZone)}
            </Text>
            {alert.resolution_note !== null && alert.resolution_note !== '' ? (
              <Text>Resolution note: {alert.resolution_note}</Text>
            ) : null}
          </Stack>
          <section className="aim-card" aria-label="Evaluation timeline">
            <Title order={2}>Evaluation timeline</Title>
            <Text>One abnormal cycle is a flag. The next consecutive cycle confirms the alert.</Text>
            <TimelineTable items={alert.timeline ?? []} timeZone={timeZone} />
          </section>
          <section className="aim-card" aria-label="Delivery status">
            <Title order={2}>Delivery status</Title>
            {deliveries.error != null ? (
              <Text c="red">{apiErrorMessage(deliveries.error, 'Could not load deliveries')}</Text>
            ) : null}
            {deliveries.isPending ? <LinesSkeleton label="Loading deliveries" /> : null}
            {deliveries.data ? <DeliveryTable items={deliveries.data.items} /> : null}
          </section>
          <section className="aim-card" aria-label="Alert actions">
            <Stack gap="sm">
              {canAcknowledge && alert.status === 'open' ? (
                <OfflineWrite>
                  <Button type="button" onClick={() => acknowledge.mutate()} disabled={acknowledge.isPending}>
                    Acknowledge
                  </Button>
                </OfflineWrite>
              ) : null}
              {canResolve && (alert.status === 'open' || alert.status === 'acknowledged') ? (
                <form aria-label="Resolve alert" onSubmit={submitResolve}>
                  <Stack gap="sm">
                    <Textarea
                      label="Resolution note"
                      required
                      value={note}
                      onChange={(event) => {
                        setNote(event.currentTarget.value)
                      }}
                    />
                    <OfflineWrite>
                      <Button type="submit" disabled={note.trim() === '' || resolve.isPending}>
                        Resolve
                      </Button>
                    </OfflineWrite>
                  </Stack>
                </form>
              ) : null}
              {canManageMaintenance ? (
                <OfflineWrite>
                  <Button component={Link} to={`/maintenance?alert_id=${alert.id}`} variant="default">
                    Create maintenance task
                  </Button>
                </OfflineWrite>
              ) : null}
            </Stack>
          </section>
        </>
      )}
    </Stack>
  )
}

function formatMaybe(value: number | null, suffix: string): string {
  if (value === null) {
    return '—'
  }
  return `${new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 }).format(value)}${suffix}`
}

function DeliveryTable({ items }: { readonly items: readonly DeliveryItem[] }) {
  if (items.length === 0) {
    return <Text>No deliveries</Text>
  }
  return (
    <Table>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>Recipient</Table.Th>
          <Table.Th>Status</Table.Th>
          <Table.Th>Attempts</Table.Th>
          <Table.Th>Last error</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {items.map((item) => (
          <Table.Tr key={item.id}>
            <Table.Td>{item.recipient}</Table.Td>
            <Table.Td>{item.status}</Table.Td>
            <Table.Td>{item.attempts}</Table.Td>
            <Table.Td>{item.last_error ?? 'none'}</Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  )
}

function TimelineTable({
  items,
  timeZone,
}: {
  readonly items: readonly EvaluationItem[]
  readonly timeZone: string
}) {
  if (items.length === 0) {
    return <Text>No evaluations</Text>
  }
  return (
    <Table>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>Evaluated</Table.Th>
          <Table.Th>Outcome</Table.Th>
          <Table.Th>Actual current</Table.Th>
          <Table.Th>Expected current</Table.Th>
          <Table.Th>Ratio</Table.Th>
          <Table.Th>Irradiance</Table.Th>
          <Table.Th>Fingerprint</Table.Th>
          <Table.Th>Severity</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {items.map((item) => (
          <Table.Tr key={item.id}>
            <Table.Td>{formatInTimeZone(item.evaluated_at, timeZone)}</Table.Td>
            <Table.Td>{item.outcome}</Table.Td>
            <Table.Td>{formatMaybe(item.actual_current_a, ' A')}</Table.Td>
            <Table.Td>{formatMaybe(item.expected_current_a, ' A')}</Table.Td>
            <Table.Td>{item.deviation_ratio === null ? '—' : item.deviation_ratio.toFixed(2)}</Table.Td>
            <Table.Td>{formatMaybe(item.irradiance_w_m2, ' W/m²')}</Table.Td>
            <Table.Td>{item.fingerprint ?? 'none'}</Table.Td>
            <Table.Td>{item.severity ?? 'none'}</Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  )
}
