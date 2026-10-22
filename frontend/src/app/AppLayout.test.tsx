import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearSession, setSession } from '../api/session.ts'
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
] as const

const currentUser = {
  id: '00000000-0000-0000-0000-000000000001',
  username: 'master',
  email: null,
  active: true,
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
    window.history.pushState({}, '', '/')
  })

  afterEach(() => {
    clearSession()
    vi.unstubAllGlobals()
  })

  it('renders the navigation labels when a session is stored', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        Response.json(currentUser, {
          status: 200,
        }),
      ),
    )

    renderApp()

    for (const label of navLabels) {
      expect(screen.getByRole('link', { name: label })).toBeInTheDocument()
    }
    expect(await screen.findByRole('button', { name: 'Log out' })).toBeInTheDocument()
    expect(await screen.findByText('master')).toBeInTheDocument()
  })

  it('sends a stored token from the login page to the overview', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        Response.json(currentUser, {
          status: 200,
        }),
      ),
    )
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
