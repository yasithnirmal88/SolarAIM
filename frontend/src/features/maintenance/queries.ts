import { notifications } from '@mantine/notifications'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiPath, getJson, postJson } from '../../api/json.ts'
import type { components } from '../../api/schema.d.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'
import type { MaintenanceCreateBody } from './bodies.ts'

export type MaintenanceTask = components['schemas']['MaintenanceTaskResponse']
export type MaintenancePageResponse = components['schemas']['Page_MaintenanceTaskResponse_']
export type MaintenanceStatusFilter = 'all' | 'open' | 'in_progress' | 'completed'

const MAINTENANCE_LIMIT = 200

function notifyFailure(error: unknown, fallback: string): void {
  notifications.show({ color: 'red', message: apiErrorMessage(error, fallback) })
}

async function invalidateMaintenance(
  queryClient: ReturnType<typeof useQueryClient>,
  plantId: string | null,
): Promise<void> {
  if (plantId === null) {
    return
  }
  await queryClient.invalidateQueries({ queryKey: ['plants', plantId, 'maintenance'] })
}

export function useMaintenanceList(plantId: string | null, status: MaintenanceStatusFilter) {
  return useQuery({
    queryKey: ['plants', plantId, 'maintenance', { status, limit: MAINTENANCE_LIMIT }],
    enabled: plantId !== null,
    queryFn: () =>
      getJson<MaintenancePageResponse>(
        apiPath(`/api/v1/plants/${plantId}/maintenance`, {
          limit: MAINTENANCE_LIMIT,
          status: status === 'all' ? undefined : status,
        }),
      ),
  })
}

export function useCreateMaintenance(plantId: string | null) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: MaintenanceCreateBody) => postJson<MaintenanceTask>('/api/v1/maintenance', body),
    onSuccess: async () => {
      await invalidateMaintenance(queryClient, plantId)
    },
    onError: (error) => {
      notifyFailure(error, 'Could not create the maintenance task')
    },
  })
}

export function useStartMaintenance(plantId: string | null) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (taskId: string) => postJson<MaintenanceTask>(`/api/v1/maintenance/${taskId}/start`),
    onSuccess: async () => {
      await invalidateMaintenance(queryClient, plantId)
    },
    onError: (error) => {
      notifyFailure(error, 'Could not start the maintenance task')
    },
  })
}

export function useCompleteMaintenance(plantId: string | null) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ taskId, note }: { taskId: string; note: string }) =>
      postJson<MaintenanceTask>(`/api/v1/maintenance/${taskId}/complete`, { note }),
    onSuccess: async () => {
      await invalidateMaintenance(queryClient, plantId)
    },
    onError: (error) => {
      notifyFailure(error, 'Could not complete the maintenance task')
    },
  })
}
