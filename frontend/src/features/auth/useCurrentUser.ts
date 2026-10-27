import { useQuery } from '@tanstack/react-query'
import { api } from '../../api/client.ts'
import type { components } from '../../api/schema.d.ts'
import { getCachedCurrentUser, setCachedCurrentUser } from '../../api/session.ts'

export type CurrentUser = components['schemas']['MeResponse']

/**
 * `/auth/me` is never persisted by the query cache or the service worker. The
 * last body is kept with the session instead, so an offline reload still knows
 * which actions the user may take. The server stays the authority online.
 */
export function useCurrentUser() {
  return useQuery({
    queryKey: ['auth', 'me'],
    queryFn: async () => {
      const user = await api.get<CurrentUser>('/api/v1/auth/me')
      if (user !== null) {
        setCachedCurrentUser(user)
      }
      return user
    },
    initialData: () => getCachedCurrentUser<CurrentUser>(),
    initialDataUpdatedAt: 0,
    retry: false,
  })
}
