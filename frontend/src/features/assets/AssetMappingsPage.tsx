import { TableSkeleton } from '../../components/Skeletons.tsx'
import { Anchor, Button, Stack, Table, Text } from '@mantine/core'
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
  return (
    <span className="aim-asset-ref">
      <span className="aim-asset-type" data-kind={mapping.asset_type}>
        {mapping.asset_type}
      </span>
      {mapping.asset_type === 'string' ? (
        <Anchor component={Link} to={`/strings/${mapping.asset_id}`} className="aim-asset-id">
          {mapping.asset_id}
        </Anchor>
      ) : (
        <span className="aim-asset-id">{mapping.asset_id}</span>
      )}
    </span>
  )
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
      <div className="aim-page-intro">
        <p className="aim-page-subtitle">
          Connect console assets to the identifiers used by each source system. Confirmed links are used by ingestion;
          proposed links await review.
        </p>
      </div>
      {mappings.error != null ? (
        <Text c="red" className="aim-inline-error">
          {apiErrorMessage(mappings.error, 'Could not load asset mappings')}
        </Text>
      ) : null}
      {mappings.data === undefined ? (
        mappings.isPending ? <TableSkeleton label="Loading asset mappings" /> : null
      ) : (
        <>
          <div className="aim-mapping-summary" aria-label="Mapping summary">
            <div className="aim-mapping-stat">
              <span className="aim-mapping-stat-label">Confirmed</span>
              <strong className="aim-mapping-stat-value">{mappings.data.confirmed.length}</strong>
            </div>
            <div className="aim-mapping-stat">
              <span className="aim-mapping-stat-label">Proposed</span>
              <strong className="aim-mapping-stat-value">{mappings.data.proposed.length}</strong>
            </div>
            <p className="aim-mapping-note">
              {canRun
                ? 'Confirming a proposal links the source identifier to the console asset immediately.'
                : 'Your role can review mappings but cannot confirm proposals.'}
            </p>
          </div>
          <section className="aim-card aim-panel-flush aim-mapping-panel" aria-label="Confirmed mappings">
            <div className="aim-panel-head">
              <div className="aim-panel-head-main">
                <h2 className="aim-card-title">Confirmed</h2>
                <p className="aim-panel-desc">Active links used when source readings are imported.</p>
              </div>
              <span className="aim-count-pill">{mappings.data.confirmed.length}</span>
            </div>
            <ConfirmedTable rows={mappings.data.confirmed} />
          </section>
          <section className="aim-card aim-panel-flush aim-mapping-panel" aria-label="Proposed mappings">
            <div className="aim-panel-head">
              <div className="aim-panel-head-main">
                <h2 className="aim-card-title">Proposed</h2>
                <p className="aim-panel-desc">Source identifiers waiting for an operator decision.</p>
              </div>
              <span className="aim-count-pill">{mappings.data.proposed.length}</span>
            </div>
            <ProposedTable rows={mappings.data.proposed} canConfirm={canRun} />
          </section>
        </>
      )}
    </Stack>
  )
}

function ConfirmedTable({ rows }: { readonly rows: readonly AssetMappingResponse[] }) {
  if (rows.length === 0) {
    return (
      <Text className="aim-empty-state" m={16}>
        No confirmed mappings
      </Text>
    )
  }
  return (
    <div className="aim-table-wrap">
      <Table striped className="aim-mapping-table">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Console asset</Table.Th>
            <Table.Th>Source system</Table.Th>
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
              <Table.Td>
                <code className="aim-code-pill">{row.source_asset_id}</code>
              </Table.Td>
              <Table.Td className="aim-time">{formatInTimeZone(row.confirmed_at, 'UTC')}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </div>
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
    return (
      <Text className="aim-empty-state" m={16}>
        No proposed mappings
      </Text>
    )
  }
  return (
    <div className="aim-table-wrap">
      <Table striped className="aim-mapping-table">
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Console asset</Table.Th>
            <Table.Th>Proposed code</Table.Th>
            <Table.Th>Source system</Table.Th>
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
              <Table.Td>
                <code className="aim-code-pill">{row.code}</code>
              </Table.Td>
              <Table.Td>{row.source_key}</Table.Td>
              <Table.Td>
                <code className="aim-code-pill">{row.source_asset_id}</code>
              </Table.Td>
              {canConfirm ? (
                <Table.Td>
                  <ConfirmProposalButton proposal={row} />
                </Table.Td>
              ) : null}
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </div>
  )
}
