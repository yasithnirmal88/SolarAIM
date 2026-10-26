import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import {
  getLastFetchAt,
  isOffline,
  noteBrowserOffline,
  noteBrowserOnline,
  subscribeConnectivity,
} from '../lib/connectivity.ts'

interface ConnectivityValue {
  offline: boolean
  lastFetchAt: string | null
}

const ConnectivityContext = createContext<ConnectivityValue>({
  offline: false,
  lastFetchAt: null,
})

export function useIsOffline(): boolean {
  return useContext(ConnectivityContext).offline
}

export function useLastFetchAt(): string | null {
  return useContext(ConnectivityContext).lastFetchAt
}

export function ConnectivityProvider({ children }: { readonly children: ReactNode }) {
  const queryClient = useQueryClient()
  const [state, setState] = useState<ConnectivityValue>(() => ({
    offline: isOffline(),
    lastFetchAt: getLastFetchAt(),
  }))

  useEffect(
    () =>
      subscribeConnectivity(() => {
        setState({ offline: isOffline(), lastFetchAt: getLastFetchAt() })
      }),
    [],
  )

  useEffect(() => {
    function onOffline() {
      noteBrowserOffline()
    }
    function onOnline() {
      noteBrowserOnline()
      void queryClient.refetchQueries({ type: 'active' })
    }
    window.addEventListener('offline', onOffline)
    window.addEventListener('online', onOnline)
    return () => {
      window.removeEventListener('offline', onOffline)
      window.removeEventListener('online', onOnline)
    }
  }, [queryClient])

  return <ConnectivityContext.Provider value={state}>{children}</ConnectivityContext.Provider>
}
