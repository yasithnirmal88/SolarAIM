import { Button, MantineProvider } from '@mantine/core'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { clearSession, getAccessToken, setSession } from '../api/session.ts'
import { ConnectivityProvider } from './connectivityState.tsx'
import { OfflineBanner } from './OfflineBanner.tsx'
import { PlantProvider } from './PlantProvider.tsx'
import { theme } from './theme.ts'
import { OfflineWrite } from '../components/OfflineWrite.tsx'
import {
  noteBrowserOffline,
  noteNetworkSuccess,
  resetConnectivityState,
} from '../lib/connectivity.ts'

function renderOfflineShell() {
  if (getAccessToken() === null) {
    // PlantProvider asks for plants only with a session.
    setSession('token', '2099-01-01T00:00:00Z')
  }
  const client = new QueryClient()
  render(
    <QueryClientProvider client={client}>
      <ConnectivityProvider>
        <MantineProvider theme={theme}>
          <PlantProvider>
            <OfflineBanner />
            <OfflineWrite>
              <Button type="button">Acknowledge</Button>
            </OfflineWrite>
          </PlantProvider>
        </MantineProvider>
      </ConnectivityProvider>
    </QueryClientProvider>,
  )
  return client
}

describe('offline banner', () => {
  afterEach(() => {
    Object.defineProperty(window.navigator, 'onLine', { configurable: true, get: () => true })
    resetConnectivityState()
    clearSession()
    vi.unstubAllGlobals()
  })

  it('hides the banner and leaves writes enabled while online', () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Response.json([])),
    )
    renderOfflineShell()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Acknowledge' })).toBeEnabled()
  })

  it('shows the plant-timezone clock and disables writes while offline', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        Response.json([
          {
            id: '11111111-1111-4111-8111-111111111111',
            code: 'CMB',
            name: 'Colombo Rooftop',
            timezone: 'Asia/Colombo',
            active: true,
            source_key: 'mock',
          },
        ]),
      ),
    )
    noteNetworkSuccess(new Date('2026-10-22T18:43:00Z'))
    Object.defineProperty(window.navigator, 'onLine', { configurable: true, get: () => false })
    noteBrowserOffline()
    renderOfflineShell()
    expect(await screen.findByText('Offline - showing data from 00:13')).toBeInTheDocument()
    const button = screen.getByRole('button', { name: 'Acknowledge' })
    expect(button).toBeDisabled()
    expect(button.parentElement).toHaveAttribute('title', 'Unavailable while offline')
  })

  it('clears the banner and refetches when the browser comes back online', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Response.json([])),
    )
    noteBrowserOffline()
    const client = renderOfflineShell()
    const refetch = vi.spyOn(client, 'refetchQueries')
    expect(screen.getByRole('status')).toBeInTheDocument()
    window.dispatchEvent(new Event('online'))
    await waitFor(() => {
      expect(screen.queryByRole('status')).not.toBeInTheDocument()
    })
    expect(refetch).toHaveBeenCalled()
  })
})
