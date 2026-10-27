import { TableSkeleton } from '../../components/Skeletons.tsx'
import { Anchor, Button, Stack, Table, Text, Title } from '@mantine/core'
import { OfflineWrite } from '../../components/OfflineWrite.tsx'
import { Link } from 'react-router'
import { apiErrorMessage } from '../../lib/apiError.ts'
import { formatInTimeZone } from '../../lib/time.ts'
import { useCan } from '../auth/permissions.ts'
import {
  useAssetMappings,
  useConfirmAssetMapping,
  type AssetMappingProposal,
  type AssetMappingResponse,
} from './queries.ts'
import { PageTitle } from '../../components/PageTitle.tsx'

function proposalKey(proposal: AssetMappingProposal): string {
  return `${proposal.asset_type}:${proposal.asset_id}:${proposal.source_key}:${proposal.source_asset_id}`
}

function AssetIdCell({ mapping }: { readonly mapping: AssetMappingResponse | AssetMappingProposal }) {
  const label = `${mapping.asset_type} ${mapping.asset_id}`
  if (mapping.asset_type === 'string') {
    return (
      <Anchor component={Link} to={`/strings/${mapping.asset_id}`}>
        {label}
      </Anchor>
    )
  }
  return label
}

function ConfirmProposalButton({ proposal }: { readonly proposal: AssetMappingProposal }) {
  const confirm = useConfirmAssetMapping()
  const label = `Confirm ${proposal.code}`

  return (
    <OfflineWrite>
      <Button
        type="button"
        aria-label={label}
        loading={confirm.isPending}
        onClick={() => {
          confirm.mutate({
            asset_type: proposal.asset_type,
            asset_id: proposal.asset_id,
            source_key: proposal.source_key,
            source_asset_id: proposal.source_asset_id,
          })
        }}
      >
        Confirm
      </Button>
    </OfflineWrite>
  )
}

export function AssetMappingsPage() {
  const mappings = useAssetMappings()
  const canRun = useCan('run_operations')

  return (
    <Stack className="aim-page-stack" gap={8}>
      <PageTitle>Asset mappings</PageTitle>
      {mappings.error != null ? (
        <Text c="red">{apiErrorMessage(mappings.error, 'Could not load asset mappings')}</Text>
      ) : null}
      {mappings.data === undefined ? (
        mappings.isPending ? <TableSkeleton label="Loading asset mappings" /> : null
      ) : (
        <>
          <section className="aim-card" aria-label="Confirmed mappings">
            <Title order={2}>Confirmed</Title>
            <ConfirmedTable rows={mappings.data.confirmed} />
          </section>
          <section className="aim-card" aria-label="Proposed mappings">
            <Title order={2}>Proposed</Title>
            <ProposedTable rows={mappings.data.proposed} canConfirm={canRun} />
          </section>
        </>
      )}
    </Stack>
  )
}

function ConfirmedTable({ rows }: { readonly rows: readonly AssetMappingResponse[] }) {
  if (rows.length === 0) {
    return <Text>No confirmed mappings</Text>
  }
  return (
    <Table striped>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>Asset</Table.Th>
          <Table.Th>Source</Table.Th>
          <Table.Th>Source asset id</Table.Th>
          <Table.Th>Confirmed at (UTC)</Table.Th>
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {rows.map((row) => (
          <Table.Tr key={row.id}>
            <Table.Td>
              <AssetIdCell mapping={row} />
            </Table.Td>
            <Table.Td>{row.source_key}</Table.Td>
            <Table.Td>{row.source_asset_id}</Table.Td>
            <Table.Td>{formatInTimeZone(row.confirmed_at, 'UTC')}</Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  )
}

function ProposedTable({
  rows,
  canConfirm,
}: {
  readonly rows: readonly AssetMappingProposal[]
  readonly canConfirm: boolean
}) {
  if (rows.length === 0) {
    return <Text>No proposed mappings</Text>
  }
  return (
    <Table striped>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>Asset</Table.Th>
          <Table.Th>Code</Table.Th>
          <Table.Th>Source</Table.Th>
          <Table.Th>Source asset id</Table.Th>
          {canConfirm ? <Table.Th>Actions</Table.Th> : null}
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {rows.map((row) => (
          <Table.Tr key={proposalKey(row)}>
            <Table.Td>
              <AssetIdCell mapping={row} />
            </Table.Td>
            <Table.Td>{row.code}</Table.Td>
            <Table.Td>{row.source_key}</Table.Td>
            <Table.Td>{row.source_asset_id}</Table.Td>
            {canConfirm ? (
              <Table.Td>
                <ConfirmProposalButton proposal={row} />
              </Table.Td>
            ) : null}
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  )
}
