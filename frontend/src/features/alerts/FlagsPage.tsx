import { TableSkeleton } from '../../components/Skeletons.tsx'
import { Anchor, Stack, Table, Text } from '@mantine/core'
import { useMemo } from 'react'
import { Link } from 'react-router'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { formatInTimeZone } from '../../lib/time.ts'
import { FLAG_BADGE_LABEL, FLAG_EXPLANATION } from '../strings/heatmap.ts'
import { useFlagList, useStringCodes, type FlagItem } from './queries.ts'
import { PageTitle } from '../../components/PageTitle.tsx'
import { StatusMark } from '../../components/StatusMark.tsx'

function formatCycleWindow(start: string | null, end: string | null, timeZone: string): string {
  const startText = start === null ? null : formatInTimeZone(start, timeZone)
  const endText = end === null ? null : formatInTimeZone(end, timeZone)
  if (startText !== null && endText !== null) {
    return `${startText} – ${endText}`
  }
  return startText ?? endText ?? 'No cycle window'
}

export function FlagsPage() {
  const { plantId, plant } = useSelectedPlant()
  const timeZone = plant?.timezone ?? 'UTC'
  const flags = useFlagList(plantId)
  const stringIds = useMemo(() => {
    const ids = new Set<string>()
    for (const flag of flags.data?.items ?? []) {
      ids.add(flag.string_id)
    }
    return [...ids].sort()
  }, [flags.data])
  const codes = useStringCodes(stringIds)

  return (
    <Stack className="aim-page-stack" gap={16}>
      <PageTitle>Flags</PageTitle>
      <PlantStatus />
      <section className="aim-card aim-flags-banner" aria-label="Flag confirmation rule">
        <div className="aim-flags-banner-head">
          <StatusMark kind="diag" size={14}>
            <strong>Preliminary flags (unconfirmed)</strong>
          </StatusMark>
        </div>
        <p className="aim-meta" style={{ margin: '6px 0 0' }}>
          {FLAG_EXPLANATION}
        </p>
      </section>
      {flags.error != null ? (
        <Text c="red">{apiErrorMessage(flags.error, 'Could not load flags')}</Text>
      ) : null}
      {flags.data === undefined ? (
        flags.isPending && plantId !== null ? <TableSkeleton label="Loading flags" /> : null
      ) : (
        <section className="aim-card aim-panel-flush" aria-label="Flag list">
          <div className="aim-panel-head">
            <div>
              <h2 className="aim-card-title">Active preliminary flags</h2>
              <p className="aim-card-note" style={{ margin: '2px 0 0' }}>
                Strings currently showing an abnormal reading on a single cycle.
              </p>
            </div>
            <span className="aim-meta" style={{ margin: 0 }}>
              {flags.data.items.length}
            </span>
          </div>
          {flags.data.total > flags.data.items.length ? (
            <Text m={12}>The flag list is truncated.</Text>
          ) : null}
          <FlagTable items={flags.data.items} timeZone={timeZone} codes={codes} />
        </section>
      )}
    </Stack>
  )
}

function FlagTable({
  items,
  timeZone,
  codes,
}: {
  readonly items: readonly FlagItem[]
  readonly timeZone: string
  readonly codes: ReadonlyMap<string, string>
}) {
  if (items.length === 0) {
    return (
      <div className="aim-empty-panel">
        <Text size="sm" c="dimmed">
          No flags
        </Text>
      </div>
    )
  }
  return (
    <div className="aim-table-wrap">
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>String</Table.Th>
            <Table.Th>Fingerprint</Table.Th>
            <Table.Th>Cycle window</Table.Th>
            <Table.Th className="aim-num">Consecutive count</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {items.map((flag) => (
            <Table.Tr key={`${flag.string_id}-${flag.fingerprint}`}>
              <Table.Td>
                <Anchor className="aim-id" component={Link} to={`/strings/${flag.string_id}`}>
                  {codes.get(flag.string_id) ?? flag.string_id}
                </Anchor>
              </Table.Td>
              <Table.Td>
                <StatusMark kind="diag" title={FLAG_EXPLANATION}>
                  {FLAG_BADGE_LABEL}
                </StatusMark>{' '}
                <span className="aim-id">{flag.fingerprint}</span>
              </Table.Td>
              <Table.Td className="aim-time">{formatCycleWindow(flag.window_start, flag.window_end, timeZone)}</Table.Td>
              <Table.Td className="aim-num">{flag.consecutive_count}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </div>
  )
}
