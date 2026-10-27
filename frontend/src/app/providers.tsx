import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { persistQueryClient } from '@tanstack/react-query-persist-client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useEffect, useState, useSyncExternalStore, type ReactNode } from 'react'
import { getAccessToken, subscribeSession } from '../api/session.ts'
import { ConnectivityProvider } from './connectivityState.tsx'
import { InstallPromptProvider } from './InstallButton.tsx'
import { PlantProvider } from './PlantProvider.tsx'
import { theme } from './theme.ts'
import { setForbiddenHandler } from '../api/client.ts'
import { isOffline } from '../lib/connectivity.ts'
import { shouldRetryQuery } from '../lib/liveQuery.ts'
import { shouldPersistQuery } from '../lib/persistenceBudget.ts'
import { setQueryClientCleaner } from '../lib/queryClientCleaner.ts'
import {
  QUERY_MAX_AGE_MS,
  createUserPersister,
  loadRecentViews,
  recentInverterIds,
  recentStringIds,
} from '../lib/queryPersistence.ts'
import { tokenSubject } from '../lib/tokenSubject.ts'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      gcTime: QUERY_MAX_AGE_MS,
      networkMode: 'offlineFirst',
      refetchOnReconnect: true,
      retry: (failureCount, error) => shouldRetryQuery(failureCount, error, isOffline()),
    },
    mutations: {
      networkMode: 'always',
      retry: false,
    },
  },
})

interface AppProvidersProps {
  readonly children: ReactNode
}

function sessionSubject(): string | null {
  return tokenSubject(getAccessToken())
}

function useSessionSubject(): string | null {
  return useSyncExternalStore(subscribeSession, sessionSubject, sessionSubject)
}

function SessionPersistence({ children }: { readonly children: ReactNode }) {
  const subject = useSessionSubject()
  const [restoring, setRestoring] = useState(() => tokenSubject(getAccessToken()) !== null)

  useEffect(() => {
    setQueryClientCleaner(() => {
      queryClient.clear()
    })
    return () => {
      setQueryClientCleaner(() => undefined)
    }
  }, [])

  // A 403 can mean the account itself changed (deactivated, or a token with
  // no usable role). Re-read /auth/me once; the API client ends the session
  // when that answers 403 too.
  useEffect(
    () =>
      setForbiddenHandler(() => {
        if (queryClient.isFetching({ queryKey: ['auth', 'me'] }) > 0) {
          return
        }
        void queryClient.invalidateQueries({ queryKey: ['auth', 'me'] })
      }),
    [],
  )

  useEffect(() => {
    if (subject === null) {
      setRestoring(false)
      return
    }
    const handle: { cancel: boolean; unsubscribe: () => void } = {
      cancel: false,
      unsubscribe: () => undefined,
    }
    setRestoring(true)
    void (async () => {
      try {
        await loadRecentViews(subject)
        if (handle.cancel) {
          return
        }
        const [unsubscribe, restore] = persistQueryClient({
          queryClient,
          persister: createUserPersister(subject),
          maxAge: QUERY_MAX_AGE_MS,
          dehydrateOptions: {
            shouldDehydrateQuery: (query) =>
              query.state.status === 'success' &&
              shouldPersistQuery(query.queryKey, recentStringIds(subject), recentInverterIds(subject)),
            shouldDehydrateMutation: () => false,
          },
        })
        handle.unsubscribe = unsubscribe
        await restore
      } catch {
        // The screens still load from the network when persistence fails.
      } finally {
        if (!handle.cancel) {
          setRestoring(false)
        }
      }
    })()
    return () => {
      handle.cancel = true
      handle.unsubscribe()
    }
  }, [subject])

  if (restoring) {
    return null
  }
  return children
}

export function AppProviders({ children }: AppProvidersProps) {
  return (
    <QueryClientProvider client={queryClient}>
      <SessionPersistence>
        <ConnectivityProvider>
          <PlantProvider>
            <MantineProvider theme={theme} defaultColorScheme="light">
              <Notifications />
              <InstallPromptProvider>{children}</InstallPromptProvider>
            </MantineProvider>
          </PlantProvider>
        </ConnectivityProvider>
      </SessionPersistence>
    </QueryClientProvider>
  )
}
