import { Anchor, Badge, Group, NativeSelect, Stack, Table, Text } from '@mantine/core'
import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { formatInTimeZone } from '../../lib/time.ts'
import { countBySeverity } from '../overview/overviewStats.ts'
import { alertBadgeText, alertSeverityColor } from '../strings/heatmap.ts'
import {
  useAlertList,
  useStringCodes,
  type AlertItem,
  type AlertSeverityFilter,
  type AlertStatusFilter,
} from './queries.ts'
import { PageTitle } from '../../components/PageTitle.tsx'

const statusOptions: readonly { value: AlertStatusFilter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'open', label: 'Open' },
  { value: 'acknowledged', label: 'Acknowledged' },
  { value: 'resolved', label: 'Resolved' },
]

const severityOptions: readonly { value: AlertSeverityFilter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'high', label: 'High' },
  { value: 'medium', label: 'Medium' },
  { value: 'low', label: 'Low' },
]

function isStatusFilter(value: string): value is AlertStatusFilter {
  return statusOptions.some((option) => option.value === value)
}

function isSeverityFilter(value: string): value is AlertSeverityFilter {
  return severityOptions.some((option) => option.value === value)
}

export function AlertsPage() {
  const { plantId, plant } = useSelectedPlant()
  const timeZone = plant?.timezone ?? 'UTC'
  const [status, setStatus] = useState<AlertStatusFilter>('all')
  const [severity, setSeverity] = useState<AlertSeverityFilter>('all')
  const alerts = useAlertList(plantId, status, severity)
  const counted = useAlertList(plantId, status, 'all')
  const severityCounts = countBySeverity(counted.data?.items ?? [])
  const stringIds = useMemo(() => {
    const ids = new Set<string>()
    for (const alert of alerts.data?.items ?? []) {
      ids.add(alert.string_id)
    }
    return [...ids].sort()
  }, [alerts.data])
  const codes = useStringCodes(stringIds)

  return (
    <Stack className="aim-page-stack" gap="lg">
      <PageTitle>Alerts</PageTitle>
      <PlantStatus />
      {counted.data ? (
        <Group aria-label="Severity counts" gap="xs">
          <SeverityCount
            label="High"
            value="high"
            count={severityCounts.high}
            color="red"
            selected={severity === 'high'}
            onSelect={setSeverity}
          />
          <SeverityCount
            label="Medium"
            value="medium"
            count={severityCounts.medium}
            color="orange"
            selected={severity === 'medium'}
            onSelect={setSeverity}
          />
          <SeverityCount
            label="Low"
            value="low"
            count={severityCounts.low}
            color="yellow"
            selected={severity === 'low'}
            onSelect={setSeverity}
          />
        </Group>
      ) : null}
      <Group align="end">
        <NativeSelect
          label="Status"
          value={status}
          data={[...statusOptions]}
          onChange={(event) => {
            const value = event.currentTarget.value
            if (isStatusFilter(value)) {
              setStatus(value)
            }
          }}
        />
        <NativeSelect
          label="Severity"
          value={severity}
          data={[...severityOptions]}
          onChange={(event) => {
            const value = event.currentTarget.value
            if (isSeverityFilter(value)) {
              setSeverity(value)
            }
          }}
        />
      </Group>
      {alerts.error != null ? (
        <Text c="red">{apiErrorMessage(alerts.error, 'Could not load alerts')}</Text>
      ) : null}
      {alerts.data === undefined ? (
        alerts.isPending && plantId !== null ? <Text>Loading alerts</Text> : null
      ) : (
        <section className="aim-card" aria-label="Alert list">
          {alerts.data.total > alerts.data.items.length ? (
            <Text mb="sm">The alert list is truncated.</Text>
          ) : null}
          <AlertTable items={alerts.data.items} timeZone={timeZone} codes={codes} />
        </section>
      )}
    </Stack>
  )
}

function dotColor(color: string): string {
  if (color === 'red') {
    return 'var(--aim-severity-high)'
  }
  if (color === 'orange') {
    return 'var(--aim-severity-medium)'
  }
  if (color === 'yellow') {
    return 'var(--aim-severity-low)'
  }
  return 'var(--aim-severity-info)'
}

function SeverityCount({
  label,
  value,
  count,
  color,
  selected,
  onSelect,
}: {
  readonly label: string
  readonly value: AlertSeverityFilter
  readonly count: number
  readonly color: string
  readonly selected: boolean
  readonly onSelect: (value: AlertSeverityFilter) => void
}) {
  return (
    <button
      type="button"
      className={selected ? `aim-sev-count is-selected aim-sev-${value}` : `aim-sev-count aim-sev-${value}`}
      aria-pressed={selected}
      onClick={() => {
        onSelect(value)
      }}
    >
      <span className="aim-dot" style={{ background: dotColor(color) }} />
      {label}: {count}
    </button>
  )
}

function AlertTable({
  items,
  timeZone,
  codes,
}: {
  readonly items: readonly AlertItem[]
  readonly timeZone: string
  readonly codes: ReadonlyMap<string, string>
}) {
  if (items.length === 0) {
    return <Text>No alerts</Text>
  }
  return (
    <Table>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>String</Table.Th>
          <Table.Th>Fingerprint</Table.Th>
          <Table.Th>Severity</Table.Th>
          <Table.Th>Status</Table.Th>
          <Table.Th>Confirmed</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {items.map((alert) => (
          <Table.Tr key={alert.id}>
            <Table.Td>
              <Anchor component={Link} to={`/strings/${alert.string_id}`}>
                {codes.get(alert.string_id) ?? alert.string_id}
              </Anchor>
            </Table.Td>
            <Table.Td>
              <Badge variant="filled" color={alertSeverityColor(alert.severity)}>
                {alertBadgeText(alert.recovered_at)}
              </Badge>{' '}
              <Anchor component={Link} to={`/alerts/${alert.id}`}>
                {alert.fingerprint}
              </Anchor>
            </Table.Td>
            <Table.Td>{alert.severity}</Table.Td>
            <Table.Td>{alert.status}</Table.Td>
            <Table.Td>{formatInTimeZone(alert.confirmed_at, timeZone)}</Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  )
}
