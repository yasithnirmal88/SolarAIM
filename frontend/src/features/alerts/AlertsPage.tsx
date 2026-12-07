import { TableSkeleton } from '../../components/Skeletons.tsx'
import { Anchor, Button, Checkbox, Drawer, Group, NativeSelect, SegmentedControl, Stack, Table, Text } from '@mantine/core'
import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { AlertDetail } from './AlertDetailPage.tsx'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { formatInTimeZone, formatShortInTimeZone } from '../../lib/time.ts'
import { countBySeverity } from '../overview/overviewStats.ts'
import { alertBadgeText } from '../strings/heatmap.ts'
import { useCan } from '../auth/permissions.ts'
import { AlertMark, MarkShape, sentence, severityMark } from '../../components/StatusMark.tsx'
import { shelvedText } from './shelf.ts'
import {
  useAlertGroups,
  useAlertList,
  useBulkAcknowledge,
  useStringCodes,
  type AlertGroup,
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
  const [showShelved, setShowShelved] = useState(false)
  const [params, setParams] = useSearchParams()
  const grouped = params.get('view') === 'grouped'
  const alerts = useAlertList(plantId, status, severity, showShelved)
  const counted = useAlertList(plantId, status, 'all', showShelved)
  const groups = useAlertGroups(plantId, status, severity, grouped)
  const severityCounts = countBySeverity(counted.data?.items ?? [])
  const stringIds = useMemo(() => {
    const ids = new Set<string>()
    for (const alert of alerts.data?.items ?? []) {
      ids.add(alert.string_id)
    }
    for (const group of groups.data?.items ?? []) {
      ids.add(group.string_id)
    }
    return [...ids].sort()
  }, [alerts.data, groups.data])
  const codes = useStringCodes(stringIds)

  const canAcknowledge = useCan('acknowledge_alerts')
  const setView = (value: string) => {
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        if (value === 'grouped') {
          next.set('view', 'grouped')
        } else {
          next.delete('view')
        }
        return next
      },
      { replace: true },
    )
  }
  const drawerAlertId = params.get('alert')
  const closeDrawer = () => {
    setParams(
      (current) => {
        const next = new URLSearchParams(current)
        next.delete('alert')
        return next
      },
      { replace: false },
    )
  }
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set())
  const bulk = useBulkAcknowledge(plantId)
  const openSelected = (alerts.data?.items ?? []).filter(
    (alert) => selected.has(alert.id) && alert.status === 'open',
  )

  return (
    <Stack className="aim-page-stack" gap={16}>
      <PageTitle>Alerts</PageTitle>
      <PlantStatus />
      <section className="aim-card aim-page-controls" aria-label="Alert filters">
        <div className="aim-toolbar">
          {counted.data ? (
            <div className="aim-marker-counts" role="group" aria-label="Severity counts" style={{ alignSelf: 'flex-end' }}>
              <SeverityCount label="High" value="high" count={severityCounts.high} selected={severity === 'high'} onSelect={setSeverity} />
              <SeverityCount label="Medium" value="medium" count={severityCounts.medium} selected={severity === 'medium'} onSelect={setSeverity} />
              <SeverityCount label="Low" value="low" count={severityCounts.low} selected={severity === 'low'} onSelect={setSeverity} />
            </div>
          ) : null}
          <NativeSelect
            label="Status"
            value={status}
            data={[...statusOptions]}
            w={140}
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
            w={120}
            onChange={(event) => {
              const value = event.currentTarget.value
              if (isSeverityFilter(value)) {
                setSeverity(value)
              }
            }}
          />
          <SegmentedControl
            aria-label="View"
            size="xs"
            value={grouped ? 'grouped' : 'list'}
            onChange={setView}
            data={[
              { value: 'list', label: 'List' },
              { value: 'grouped', label: 'Grouped by string + type' },
            ]}
            style={{ alignSelf: 'flex-end' }}
          />
          {grouped ? null : (
            <Checkbox
              label="Show shelved"
              checked={showShelved}
              onChange={(event) => {
                setShowShelved(event.currentTarget.checked)
              }}
              style={{ alignSelf: 'flex-end', marginBottom: 6 }}
            />
          )}
          {canAcknowledge && !grouped ? (
            <Button
              className="aim-toolbar-end"
              variant="default"
              disabled={openSelected.length === 0}
              loading={bulk.isPending}
              onClick={() => {
                bulk.mutate(
                  openSelected.map((alert) => alert.id),
                  { onSettled: () => setSelected(new Set()) },
                )
              }}
            >
              Acknowledge selected ({openSelected.length})
            </Button>
          ) : null}
        </div>
      </section>
      {grouped ? (
        <GroupedAlerts query={groups} timeZone={timeZone} codes={codes} openId={drawerAlertId} plantReady={plantId !== null} />
      ) : null}
      {!grouped && alerts.error != null ? (
        <Text c="red">{apiErrorMessage(alerts.error, 'Could not load alerts')}</Text>
      ) : null}
      {grouped ? null : alerts.data === undefined ? (
        alerts.isPending && plantId !== null ? <TableSkeleton label="Loading alerts" rows={6} columns={6} /> : null
      ) : (
        <section className="aim-card aim-panel-flush" aria-label="Alert list">
          <div className="aim-panel-head">
            <div>
              <h2 className="aim-card-title">Confirmed alerts</h2>
              <p className="aim-card-note" style={{ margin: '2px 0 0' }}>
                Alerts confirmed after two consecutive abnormal cycles. Click an alarm fingerprint to inspect or act.
              </p>
            </div>
            <span className="aim-meta" style={{ margin: 0 }}>
              {alerts.data.items.length} shown
            </span>
          </div>
          {alerts.data.total > alerts.data.items.length ? (
            <Text m={12}>The alert list is truncated.</Text>
          ) : null}
          <AlertTable
            items={alerts.data.items}
            timeZone={timeZone}
            codes={codes}
            selectable={canAcknowledge}
            selected={selected}
            onSelected={setSelected}
            openId={drawerAlertId}
          />
        </section>
      )}
      <Drawer
        opened={drawerAlertId !== null}
        onClose={closeDrawer}
        position="right"
        size={640}
        title={
          <Group gap={12}>
            <span className="aim-card-title">Alert detail</span>
            {drawerAlertId === null ? null : (
              <Anchor component={Link} to={`/alerts/${drawerAlertId}`} size="xs">
                Open full page
              </Anchor>
            )}
          </Group>
        }
      >
        {drawerAlertId === null ? null : <AlertDetail key={drawerAlertId} id={drawerAlertId} />}
      </Drawer>
    </Stack>
  )
}

const severityRank: Record<string, number> = { high: 0, medium: 1, low: 2 }

function SeverityCount({
  label,
  value,
  count,
  selected,
  onSelect,
}: {
  readonly label: string
  readonly value: AlertSeverityFilter
  readonly count: number
  readonly selected: boolean
  readonly onSelect: (value: AlertSeverityFilter) => void
}) {
  return (
    <button
      type="button"
      className="aim-marker-count"
      aria-pressed={selected}
      onClick={() => {
        onSelect(selected ? 'all' : value)
      }}
    >
      <MarkShape kind={severityMark(value)} />
      {label}: {count}
    </button>
  )
}

type SortKey = 'severity' | 'string' | 'fingerprint' | 'status' | 'confirmed'

function SortHeader({
  label,
  column,
  sort,
  onSort,
}: {
  readonly label: string
  readonly column: SortKey
  readonly sort: { key: SortKey; dir: 1 | -1 }
  readonly onSort: (key: SortKey) => void
}) {
  const active = sort.key === column
  return (
    <Table.Th aria-sort={active ? (sort.dir === 1 ? 'ascending' : 'descending') : 'none'}>
      <button type="button" className="aim-sort" onClick={() => onSort(column)}>
        {label}
        <span className="aim-sort-caret" aria-hidden>
          {active ? (sort.dir === 1 ? '▲' : '▼') : '↕'}
        </span>
      </button>
    </Table.Th>
  )
}

function AlertTable({
  items,
  timeZone,
  codes,
  selectable,
  selected,
  onSelected,
  openId,
}: {
  readonly openId: string | null
  readonly items: readonly AlertItem[]
  readonly timeZone: string
  readonly codes: ReadonlyMap<string, string>
  readonly selectable: boolean
  readonly selected: ReadonlySet<string>
  readonly onSelected: (next: ReadonlySet<string>) => void
}) {
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: 'confirmed', dir: -1 })
  if (items.length === 0) {
    return <Text m={8}>No alerts</Text>
  }
  const value = (alert: AlertItem, key: SortKey): string | number => {
    if (key === 'severity') {
      return severityRank[alert.severity] ?? 3
    }
    if (key === 'string') {
      return codes.get(alert.string_id) ?? alert.string_id
    }
    if (key === 'fingerprint') {
      return alert.fingerprint
    }
    if (key === 'status') {
      return alert.status
    }
    return Date.parse(alert.confirmed_at)
  }
  const rows = [...items].sort((left, right) => {
    const a = value(left, sort.key)
    const b = value(right, sort.key)
    const order = typeof a === 'number' && typeof b === 'number' ? a - b : String(a).localeCompare(String(b))
    return order * sort.dir
  })
  const onSort = (key: SortKey) => {
    setSort((current) => (current.key === key ? { key, dir: current.dir === 1 ? -1 : 1 } : { key, dir: 1 }))
  }
  const openIds = items.filter((alert) => alert.status === 'open').map((alert) => alert.id)
  const allChecked = openIds.length > 0 && openIds.every((id) => selected.has(id))
  return (
    <div className="aim-table-wrap">
      <Table>
        <Table.Thead>
          <Table.Tr>
            {selectable ? (
              <Table.Th w={32}>
                <Checkbox
                  aria-label="Select all open alerts"
                  checked={allChecked}
                  indeterminate={!allChecked && openIds.some((id) => selected.has(id))}
                  disabled={openIds.length === 0}
                  onChange={() => onSelected(allChecked ? new Set() : new Set(openIds))}
                />
              </Table.Th>
            ) : null}
            <SortHeader label="Priority" column="severity" sort={sort} onSort={onSort} />
            <SortHeader label="Alarm" column="fingerprint" sort={sort} onSort={onSort} />
            <SortHeader label="String" column="string" sort={sort} onSort={onSort} />
            <SortHeader label="Status" column="status" sort={sort} onSort={onSort} />
            <SortHeader label="Confirmed" column="confirmed" sort={sort} onSort={onSort} />
            <Table.Th>Recovered</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((alert) => {
            const finished = alert.status === 'resolved' || alert.recovered_at !== null
            return (
              <Table.Tr
                key={alert.id}
                aria-current={openId === alert.id ? 'true' : undefined}
                className={
                  selected.has(alert.id) || openId === alert.id
                    ? 'aim-row-selected'
                    : alert.status === 'open'
                      ? 'aim-row-unack'
                      : finished
                        ? 'aim-row-muted'
                        : undefined
                }
              >
                {selectable ? (
                  <Table.Td>
                    <Checkbox
                      aria-label={`Select ${alert.fingerprint} on ${codes.get(alert.string_id) ?? alert.string_id}`}
                      checked={selected.has(alert.id)}
                      disabled={alert.status !== 'open'}
                      onChange={() => {
                        const next = new Set(selected)
                        if (next.has(alert.id)) {
                          next.delete(alert.id)
                        } else {
                          next.add(alert.id)
                        }
                        onSelected(next)
                      }}
                    />
                  </Table.Td>
                ) : null}
                <Table.Td>
                  <AlertMark severity={alert.severity} status={alert.status} recoveredAt={alert.recovered_at} />
                </Table.Td>
                <Table.Td>
                  <span className="aim-meta" style={{ margin: '0 6px 0 0' }}>
                    {alertBadgeText(alert.recovered_at)}
                  </span>
                  <Link className="aim-id" to={`/alerts?alert=${alert.id}`}>
                    {alert.fingerprint}
                  </Link>
                </Table.Td>
                <Table.Td>
                  <Link className="aim-id" to={`/strings/${alert.string_id}`}>
                    {codes.get(alert.string_id) ?? alert.string_id}
                  </Link>
                </Table.Td>
                <Table.Td>
                  {sentence(alert.status)}
                  {shelvedText(alert, timeZone) === null ? null : (
                    <span className="aim-meta" style={{ display: 'block' }}>
                      {shelvedText(alert, timeZone)}
                    </span>
                  )}
                </Table.Td>
                <Table.Td className="aim-time">{formatInTimeZone(alert.confirmed_at, timeZone)}</Table.Td>
                <Table.Td className="aim-time">
                  {alert.recovered_at === null ? '—' : formatInTimeZone(alert.recovered_at, timeZone)}
                </Table.Td>
              </Table.Tr>
            )
          })}
        </Table.Tbody>
      </Table>
    </div>
  )
}

function GroupedAlerts({
  query,
  timeZone,
  codes,
  openId,
  plantReady,
}: {
  readonly query: ReturnType<typeof useAlertGroups>
  readonly timeZone: string
  readonly codes: ReadonlyMap<string, string>
  readonly openId: string | null
  readonly plantReady: boolean
}) {
  if (query.error != null) {
    return <Text c="red">{apiErrorMessage(query.error, 'Could not load alert groups')}</Text>
  }
  if (query.data === undefined) {
    return query.isPending && plantReady ? <TableSkeleton label="Loading alert groups" rows={6} columns={7} /> : null
  }
  const page = query.data
  return (
    <section className="aim-card aim-panel-flush" aria-label="Alert groups">
      <div className="aim-panel-head">
        <h2 className="aim-card-title">Grouped by string and type</h2>
        <span className="aim-meta">
          {page.total} {page.total === 1 ? 'group' : 'groups'}. Open a group for its newest alert.
        </span>
      </div>
      {page.total > page.items.length ? <Text m={8}>The group list is truncated.</Text> : null}
      {page.items.length === 0 ? (
        <Text m={8}>No alerts</Text>
      ) : (
        <div className="aim-table-wrap">
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Priority</Table.Th>
                <Table.Th>Alarm</Table.Th>
                <Table.Th>String</Table.Th>
                <Table.Th className="aim-num">Count</Table.Th>
                <Table.Th className="aim-num">Active</Table.Th>
                <Table.Th>First detected</Table.Th>
                <Table.Th>Last seen</Table.Th>
                <Table.Th>Newest</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {page.items.map((group) => (
                <GroupRow
                  key={`${group.string_id}:${group.fingerprint}`}
                  group={group}
                  timeZone={timeZone}
                  code={codes.get(group.string_id) ?? group.string_id}
                  open={openId === group.latest.id}
                />
              ))}
            </Table.Tbody>
          </Table>
        </div>
      )}
    </section>
  )
}

function GroupRow({
  group,
  timeZone,
  code,
  open,
}: {
  readonly group: AlertGroup
  readonly timeZone: string
  readonly code: string
  readonly open: boolean
}) {
  const latest = group.latest
  const shelved = shelvedText(latest, timeZone)
  return (
    <Table.Tr
      aria-current={open ? 'true' : undefined}
      className={open ? 'aim-row-selected' : group.active_count === 0 ? 'aim-row-muted' : undefined}
    >
      <Table.Td>
        <AlertMark severity={group.severity} status={latest.status} recoveredAt={latest.recovered_at} />
      </Table.Td>
      <Table.Td>
        <Link className="aim-id" to={`/alerts?view=grouped&alert=${latest.id}`}>
          {group.fingerprint}
        </Link>
      </Table.Td>
      <Table.Td>
        <Link className="aim-id" to={`/strings/${group.string_id}`}>
          {code}
        </Link>
      </Table.Td>
      <Table.Td className="aim-num" aria-label={`${group.count} alerts`}>
        {group.count}
      </Table.Td>
      <Table.Td className="aim-num">{group.active_count}</Table.Td>
      <Table.Td className="aim-time" title={formatInTimeZone(group.first_detected_at, timeZone)}>
        {formatShortInTimeZone(group.first_detected_at, timeZone)}
      </Table.Td>
      <Table.Td className="aim-time" title={formatInTimeZone(group.last_seen_at, timeZone)}>
        {formatShortInTimeZone(group.last_seen_at, timeZone)}
      </Table.Td>
      <Table.Td>
        {sentence(latest.status)}
        {shelved === null ? null : (
          <span className="aim-meta" style={{ display: 'block' }}>
            {shelved}
          </span>
        )}
      </Table.Td>
    </Table.Tr>
  )
}
