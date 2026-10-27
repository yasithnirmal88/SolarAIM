import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearSession, setSession } from '../api/session.ts'
import { signedInAccount } from '../features/auth/fixtures.ts'
import { clearStoredPlantId } from './plantStorage.ts'
import { AppProviders } from './providers.tsx'
import { AppRouter } from './router.tsx'

const primaryLabels = ['Overview', 'Heatmap', 'Alerts', 'Flags', 'Maintenance'] as const
const systemLabels = ['Settings', 'Ingestion', 'Asset mappings', 'Users'] as const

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

    for (const label of primaryLabels) {
      expect(await screen.findByRole('link', { name: label })).toBeInTheDocument()
    }
    expect(await screen.findByText('master')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /^System$/ }))
    for (const label of systemLabels) {
      expect(screen.getByRole('link', { name: label })).toBeInTheDocument()
    }
    fireEvent.click(screen.getByRole('button', { name: /Account menu/ }))
    expect(screen.getByRole('button', { name: 'Log out' })).toBeInTheDocument()
  })

  it('toggles dark mode from the account menu and remembers it', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    mockFetch()
    window.localStorage.removeItem('mantine-color-scheme-value')

    renderApp()

    fireEvent.click(await screen.findByRole('button', { name: /Account menu/ }))
    const toggle = screen.getByRole('menuitemcheckbox', { name: 'Dark mode' })
    expect(toggle).toHaveAttribute('aria-checked', 'false')
    fireEvent.click(toggle)
    await waitFor(() => {
      expect(document.documentElement).toHaveAttribute('data-mantine-color-scheme', 'dark')
    })
    expect(window.localStorage.getItem('mantine-color-scheme-value')).toBe('dark')
    expect(screen.getByRole('menuitemcheckbox', { name: 'Dark mode' })).toHaveAttribute('aria-checked', 'true')
    fireEvent.click(screen.getByRole('menuitemcheckbox', { name: 'Dark mode' }))
    await waitFor(() => {
      expect(document.documentElement).toHaveAttribute('data-mantine-color-scheme', 'light')
    })
    expect(window.localStorage.getItem('mantine-color-scheme-value')).toBe('light')
    window.localStorage.removeItem('mantine-color-scheme-value')
  })

  it('opens the command palette with Ctrl+K or the search button and goes to a page', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    mockFetch()

    renderApp()

    await screen.findByRole('link', { name: 'Overview' })
    fireEvent.keyDown(document, { key: 'k', ctrlKey: true })
    const input = await screen.findByRole('combobox', { name: /Search pages/ })
    expect(screen.getByRole('option', { name: 'Overview' })).toBeInTheDocument()
    fireEvent.change(input, { target: { value: 'mainten' } })
    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual(['Maintenance'])
    fireEvent.keyDown(input, { key: 'Enter' })
    await waitFor(() => {
      expect(window.location.pathname).toBe('/maintenance')
    })
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Command palette' })).not.toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(await screen.findByRole('dialog', { name: 'Command palette' })).toBeInTheDocument()
    fireEvent.keyDown(screen.getByRole('combobox', { name: /Search pages/ }), { key: 'Escape' })
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Command palette' })).not.toBeInTheDocument()
    })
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
