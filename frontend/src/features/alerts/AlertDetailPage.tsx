import { LinesSkeleton } from '../../components/Skeletons.tsx'
import { Anchor, Button, Group, Stack, Table, Text, Textarea } from '@mantine/core'
import { useId, useMemo, useState, type FormEvent, type ReactNode } from 'react'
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
  useShelveAlert,
  useStringCodes,
  type NotificationHistory,
} from './queries.ts'
import { PageTitle } from '../../components/PageTitle.tsx'
import { AlertMark } from '../../components/StatusMark.tsx'
import { SHELVE_HOURS, isShelved } from './shelf.ts'

type EvaluationItem = components['schemas']['EvaluationResponse']
type DeliveryItem = NotificationHistory['items'][number]

export function AlertDetailPage() {
  const { alertId } = useParams()
  const id = alertId ?? null
  return (
    <Stack className="aim-page-stack" gap={16}>
      <PageTitle>Alert</PageTitle>
      <div className="aim-breadcrumb">
        <Link className="aim-panel-link" to="/alerts">
          ← Back to alerts
        </Link>
      </div>
      <PlantStatus />
      {id === null ? <Text>Missing alert</Text> : <AlertDetail id={id} />}
    </Stack>
  )
}

function Kv({ label, children, valueLabel }: { readonly label: string; readonly children: ReactNode; readonly valueLabel?: string }) {
  const labelId = useId()
  return (
    <div className="aim-kv">
      <span id={labelId}>{label}</span>
      {valueLabel === undefined ? (
        <span aria-labelledby={labelId}>{children}</span>
      ) : (
        <span aria-label={valueLabel}>{children}</span>
      )}
    </div>
  )
}

/** The alert's summary, actions, evaluation timeline and deliveries; used by the page and the Alerts drawer. */
export function AlertDetail({ id }: { readonly id: string }) {
  const { plantId, plant } = useSelectedPlant()
  const timeZone = plant?.timezone ?? 'UTC'
  const alertQuery = useAlertDetail(id)
  const deliveries = useAlertNotifications(id, alertQuery.isSuccess)
  const canAcknowledge = useCan('acknowledge_alerts')
  const canResolve = useCan('resolve_alerts')
  const canManageMaintenance = useCan('manage_maintenance')
  const acknowledge = useAcknowledgeAlert(id, plantId)
  const resolve = useResolveAlert(id, plantId)
  const shelf = useShelveAlert(id, plantId)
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

  if (alertQuery.error != null && alert === undefined) {
    return (
      <section className="aim-card" role="alert" aria-label="Alert unavailable">
        <Text c="red">{alertLoadErrorMessage(alertQuery.error)}</Text>
        <Anchor component={Link} to="/alerts">
          Back to alerts
        </Anchor>
      </section>
    )
  }
  if (alert === undefined) {
    return alertQuery.isPending ? <LinesSkeleton label="Loading alert" lines={5} /> : null
  }
  const canAck = canAcknowledge && alert.status === 'open'
  const active = alert.status === 'open' || alert.status === 'acknowledged'
  const canRes = canResolve && active
  const shelved = isShelved(alert)
  const canShelve = canAcknowledge && active
  return (
    <Stack gap={14}>
      <section className="aim-card" aria-label="Alert summary">
        <div className="aim-alert-head">
          <AlertMark severity={alert.severity} status={alert.status} recoveredAt={alert.recovered_at} withLabel={false} />
          <span className="aim-id aim-alert-fingerprint">{alert.fingerprint}</span>
          <span className="aim-inv-badge" data-badge-tone={alert.recovered_at === null ? 'muted' : 'ok'}>
            {alertBadgeText(alert.recovered_at)}
          </span>
        </div>
        <p className="aim-card-note" style={{ marginBottom: 10 }}>
          Confirmed after two consecutive abnormal cycles. Acknowledge to assign review, or resolve once the underlying issue is cleared.
        </p>
        <div className="aim-kv-grid">
          <Kv label="String">
            <Anchor component={Link} to={`/strings/${alert.string_id}`} className="aim-id">
              {codes.get(alert.string_id) ?? alert.string_id}
            </Anchor>
          </Kv>
          <Kv label="Severity">{alert.severity}</Kv>
          <Kv label="Status" valueLabel="Alert status">
            {alert.status}
          </Kv>
          <Kv label="First detected">{formatInTimeZone(alert.first_detected_at, timeZone)}</Kv>
          <Kv label="Confirmed">{formatInTimeZone(alert.confirmed_at, timeZone)}</Kv>
          <Kv label="Last seen">{formatInTimeZone(alert.last_seen_at, timeZone)}</Kv>
          <Kv label="Recovered">
            {alert.recovered_at === null ? 'Not recovered' : formatInTimeZone(alert.recovered_at, timeZone)}
          </Kv>
          {shelved && alert.shelved_until != null ? (
            <Kv label="Shelved until">{formatInTimeZone(alert.shelved_until, timeZone)}</Kv>
          ) : null}
          {alert.resolution_note !== null && alert.resolution_note !== '' ? (
            <Kv label="Resolution">{alert.resolution_note}</Kv>
          ) : null}
        </div>
      </section>
      {canAck || canRes || canShelve || canManageMaintenance ? (
        <section className="aim-card" aria-label="Alert actions">
          <Stack gap="sm">
            <Group gap={8}>
              {canAck ? (
                <OfflineWrite>
                  <Button type="button" onClick={() => acknowledge.mutate()} disabled={acknowledge.isPending}>
                    Acknowledge
                  </Button>
                </OfflineWrite>
              ) : null}
              {canShelve ? (
                <OfflineWrite>
                  <Button
                    type="button"
                    variant="default"
                    onClick={() => shelf.mutate(shelved ? 'unshelve' : 'shelve')}
                    loading={shelf.isPending}
                    title={shelved ? undefined : `Hide this alert for ${SHELVE_HOURS} hours. It comes back by itself.`}
                  >
                    {shelved ? 'Unshelve' : `Shelve for ${SHELVE_HOURS} h`}
                  </Button>
                </OfflineWrite>
              ) : null}
              {canManageMaintenance ? (
                <OfflineWrite>
                  <Button component={Link} to={`/maintenance?alert_id=${alert.id}`} variant="default">
                    Create maintenance task
                  </Button>
                </OfflineWrite>
              ) : null}
            </Group>
            {canRes ? (
              <form aria-label="Resolve alert" onSubmit={submitResolve}>
                <Stack gap={6}>
                  <Textarea
                    label="Resolution note"
                    required
                    autosize
                    minRows={2}
                    value={note}
                    onChange={(event) => {
                      setNote(event.currentTarget.value)
                    }}
                  />
                  <div className="aim-form-actions">
                    <OfflineWrite>
                      <Button type="submit" variant="default" disabled={note.trim() === '' || resolve.isPending}>
                        Resolve
                      </Button>
                    </OfflineWrite>
                  </div>
                </Stack>
              </form>
            ) : null}
          </Stack>
        </section>
      ) : null}
      <section className="aim-card aim-panel-flush" aria-label="Evaluation timeline">
        <div className="aim-panel-head">
          <h2 className="aim-card-title">Evaluation timeline</h2>
        </div>
        <Text className="aim-meta" px={10} pt={6}>
          One abnormal cycle is a flag. The next consecutive cycle confirms the alert.
        </Text>
        <div className="aim-table-wrap">
          <TimelineTable items={alert.timeline ?? []} timeZone={timeZone} />
        </div>
      </section>
      <section className="aim-card aim-panel-flush" aria-label="Delivery status">
        <div className="aim-panel-head">
          <h2 className="aim-card-title">Delivery status</h2>
        </div>
        {deliveries.error != null ? (
          <Text c="red" px={10}>
            {apiErrorMessage(deliveries.error, 'Could not load deliveries')}
          </Text>
        ) : null}
        {deliveries.isPending ? <LinesSkeleton label="Loading deliveries" /> : null}
        {deliveries.data ? <DeliveryTable items={deliveries.data.items} /> : null}
      </section>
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
    return <Text px={10} py={6}>No deliveries</Text>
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
    return <Text px={10} py={6}>No evaluations</Text>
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
            <Table.Td className="aim-time">{formatInTimeZone(item.evaluated_at, timeZone)}</Table.Td>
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
