import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearSession, setSession } from '../api/session.ts'
import { signedInAccount } from '../features/auth/fixtures.ts'
import { clearStoredPlantId } from './plantStorage.ts'
import { AppProviders } from './providers.tsx'
import { AppRouter } from './router.tsx'

const navLabels = [
  'Overview',
  'Heatmap',
  'Flags',
  'Alerts',
  'Maintenance',
  'Settings',
  'Ingestion',
  'Asset mappings',
  'Users',
] as const

const currentUser = signedInAccount('Administrator', 'master')

function requestUrl(input: RequestInfo | URL): string {
  if (typeof input === 'string') {
    return input
  }
  if (input instanceof URL) {
    return input.toString()
  }
  return input.url
}

function mockFetch() {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      const url = requestUrl(input)
      if (url.includes('/api/v1/plants')) {
        return Response.json([])
      }
      return Response.json(currentUser, { status: 200 })
    }),
  )
}

function renderApp() {
  render(
    <AppProviders>
      <AppRouter />
    </AppProviders>,
  )
}

describe('app shell', () => {
  beforeEach(() => {
    clearSession()
    clearStoredPlantId()
    window.history.pushState({}, '', '/')
  })

  afterEach(() => {
    clearSession()
    clearStoredPlantId()
    vi.unstubAllGlobals()
  })

  it('renders the navigation labels when a session is stored', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    mockFetch()

    renderApp()

    for (const label of navLabels) {
      expect(await screen.findByRole('link', { name: label })).toBeInTheDocument()
    }
    expect(await screen.findByRole('button', { name: 'Log out' })).toBeInTheDocument()
    expect(await screen.findByText('master')).toBeInTheDocument()
  })

  it('sends a stored token from the login page to the overview', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    mockFetch()
    window.history.pushState({}, '', '/login')

    renderApp()

    expect(await screen.findByRole('heading', { name: 'Overview' })).toBeInTheDocument()
  })

  it('redirects to the login page when no token is stored', () => {
    renderApp()

    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Overview' })).not.toBeInTheDocument()
  })
})
