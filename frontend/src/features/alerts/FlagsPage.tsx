import { Anchor, Badge, Stack, Table, Text, Tooltip } from '@mantine/core'
import { useMemo } from 'react'
import { Link } from 'react-router'
import { PlantStatus } from '../../app/PlantProvider.tsx'
import { useSelectedPlant } from '../../app/selectedPlant.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { formatInTimeZone } from '../../lib/time.ts'
import { FLAG_BADGE_LABEL, FLAG_EXPLANATION } from '../strings/heatmap.ts'
import { useFlagList, useStringCodes, type FlagItem } from './queries.ts'
import { PageTitle } from '../../components/PageTitle.tsx'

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
    <Stack className="aim-page-stack" gap="lg">
      <PageTitle>Flags</PageTitle>
      <PlantStatus />
      <Text>{FLAG_EXPLANATION}</Text>
      {flags.error != null ? (
        <Text c="red">{apiErrorMessage(flags.error, 'Could not load flags')}</Text>
      ) : null}
      {flags.data === undefined ? (
        flags.isPending && plantId !== null ? <Text>Loading flags</Text> : null
      ) : (
        <section className="aim-card" aria-label="Flag list">
          {flags.data.total > flags.data.items.length ? (
            <Text mb="sm">The flag list is truncated.</Text>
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
    return <Text>No flags</Text>
  }
  return (
    <Table>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>String</Table.Th>
          <Table.Th>Fingerprint</Table.Th>
          <Table.Th>Cycle window</Table.Th>
          <Table.Th>Consecutive count</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {items.map((flag) => (
          <Table.Tr key={`${flag.string_id}-${flag.fingerprint}`}>
            <Table.Td>
              <Anchor component={Link} to={`/strings/${flag.string_id}`}>
                {codes.get(flag.string_id) ?? flag.string_id}
              </Anchor>
            </Table.Td>
            <Table.Td>
              <Tooltip label={FLAG_EXPLANATION} multiline w={280}>
                <Badge component="span" variant="outline" color="gray">
                  {FLAG_BADGE_LABEL}
                </Badge>
              </Tooltip>{' '}
              {flag.fingerprint}
            </Table.Td>
            <Table.Td>{formatCycleWindow(flag.window_start, flag.window_end, timeZone)}</Table.Td>
            <Table.Td>{flag.consecutive_count}</Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  )
}
