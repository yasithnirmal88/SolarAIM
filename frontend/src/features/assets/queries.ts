import { notifications } from '@mantine/notifications'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getJson, postJson } from '../../api/json.ts'
import type { components } from '../../api/schema.d.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'

export type AssetMappingsResponse = components['schemas']['AssetMappingsResponse']
export type AssetMappingResponse = components['schemas']['AssetMappingResponse']
export type AssetMappingProposal = components['schemas']['AssetMappingProposalResponse']
export type ConfirmAssetMappingRequest = components['schemas']['ConfirmAssetMappingRequest']

const ASSET_MAPPINGS_KEY = ['operations', 'asset-mappings'] as const

function notifyFailure(error: unknown, fallback: string): void {
  notifications.show({ color: 'red', message: apiErrorMessage(error, fallback) })
}

export function useAssetMappings() {
  return useQuery({
    queryKey: ASSET_MAPPINGS_KEY,
    queryFn: () => getJson<AssetMappingsResponse>('/api/v1/operations/asset-mappings'),
  })
}

export function useConfirmAssetMapping() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: ConfirmAssetMappingRequest) =>
      postJson<AssetMappingResponse>('/api/v1/operations/asset-mappings', body),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ASSET_MAPPINGS_KEY })
    },
    onError: (error) => {
      notifyFailure(error, 'Could not confirm the mapping')
    },
  })
}
