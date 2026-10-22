import { useQuery } from '@tanstack/react-query'
import { api } from '../../api/client.ts'
import type { components } from '../../api/schema.d.ts'

export type CurrentUser = components['schemas']['MeResponse']

export function useCurrentUser() {
  return useQuery({
    queryKey: ['auth', 'me'],
    queryFn: () => api.get<CurrentUser>('/api/v1/auth/me'),
    retry: false,
  })
}
