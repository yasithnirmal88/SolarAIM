import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { type ReactNode } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'
import { clearSession, setSession } from '../../api/session.ts'
import { AppLayout } from '../../app/AppLayout.tsx'
import { InstallPromptProvider } from '../../app/InstallButton.tsx'
import { PlantProvider } from '../../app/PlantProvider.tsx'
import { clearStoredPlantId } from '../../app/plantStorage.ts'
import { theme } from '../../app/theme.ts'
import { AlertDetailPage } from '../alerts/AlertDetailPage.tsx'
import { MaintenancePage } from '../maintenance/MaintenancePage.tsx'
import { IngestionPage } from '../overview/IngestionPage.tsx'
import { SettingsPage } from '../settings/SettingsPage.tsx'
import { signedInAccount } from './fixtures.ts'
import type { RoleName } from './matrix.ts'

const origin = 'http://127.0.0.1:8000'
const plantId = '11111111-1111-4111-8111-111111111111'
const stringId = '55555555-5555-4555-8555-555555555551'
const alertId = '44444444-4444-4444-8444-444444444441'

let role: RoleName = 'Viewer'
let mustChangePassword = false

const plants = [
  {
    id: plantId,
    code: 'CMB',
    name: 'Colombo Rooftop',
    timezone: 'Asia/Colombo',
    active: true,
    source_key: 'mock',
  },
]

const server = setupServer(
  http.get(`${origin}/api/v1/auth/me`, () =>
    HttpResponse.json({ ...signedInAccount(role, 'master'), must_change_password: mustChangePassword }),
  ),
  http.get(`${origin}/api/v1/plants`, () => {
    if (mustChangePassword) {
      return HttpResponse.json(
        { error: { code: 'forbidden', message: 'password_change_required' } },
        { status: 403 },
      )
    }
    return HttpResponse.json(plants)
  }),
  http.get(`${origin}/api/v1/configuration/:category`, ({ params }) =>
    HttpResponse.json({
      category: params.category,
      items:
        params.category === 'detection' ? [{ key: 'low_current_ratio', value: 0.6 }] : [],
    }),
  ),
  http.get(`${origin}/api/v1/operations/source-health`, () =>
    HttpResponse.json({ ok: true, source_time: null }),
  ),
  http.get(`${origin}/api/v1/plants/:plantId/cycles`, () =>
    HttpResponse.json({ items: [], total: 0, limit: 50, offset: 0 }),
  ),
  http.get(`${origin}/api/v1/plants/:plantId/maintenance`, () =>
    HttpResponse.json({ items: [], total: 0, limit: 200, offset: 0 }),
  ),
  http.get(`${origin}/api/v1/alerts/:alertId`, () =>
    HttpResponse.json({
      id: alertId,
      string_id: stringId,
      fingerprint: 'low_current',
      status: 'open',
      severity: 'high',
      first_detected_at: '2026-10-22T06:20:00Z',
      confirmed_at: '2026-10-22T06:30:00Z',
      last_seen_at: '2026-10-22T06:30:00Z',
      recovered_at: null,
      acknowledged_by: null,
      acknowledged_at: null,
      resolved_by: null,
      resolved_at: null,
      resolution_note: null,
      timeline: [],
    }),
  ),
  http.get(`${origin}/api/v1/alerts/:alertId/notifications`, () => HttpResponse.json({ items: [] })),
  http.get(`${origin}/api/v1/strings/:stringId`, () =>
    HttpResponse.json({
      id: stringId,
      inverter_id: '33333333-3333-4333-8333-333333333333',
      code: 'PV01',
      name: 'PV01',
      input_index: 1,
      mppt_group: 1,
      monitored: true,
      active: true,
    }),
  ),
)

function renderPage(ui: ReactNode, path = '/') {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, refetchOnWindowFocus: false },
      mutations: { retry: false },
    },
  })
  return render(
    <QueryClientProvider client={client}>
      <PlantProvider>
        <MantineProvider theme={theme}>
          <Notifications />
          <MemoryRouter initialEntries={[path]}>
            <Routes>
              <Route path="/alerts/:alertId" element={<AlertDetailPage />} />
              <Route path="*" element={ui} />
            </Routes>
          </MemoryRouter>
        </MantineProvider>
      </PlantProvider>
    </QueryClientProvider>,
  )
}

function renderShell() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
  })
  return render(
    <QueryClientProvider client={client}>
      <PlantProvider>
        <MantineProvider theme={theme}>
          <Notifications />
          <InstallPromptProvider>
            <MemoryRouter initialEntries={['/']}>
              <Routes>
                <Route element={<AppLayout />}>
                  <Route path="/" element={<h1>Overview</h1>} />
                </Route>
              </Routes>
            </MemoryRouter>
          </InstallPromptProvider>
        </MantineProvider>
      </PlantProvider>
    </QueryClientProvider>,
  )
}

describe('role visibility', () => {
  beforeAll(() => {
    server.listen({ onUnhandledRequest: 'error' })
  })

  afterEach(() => {
    role = 'Viewer'
    mustChangePassword = false
    server.resetHandlers()
    clearSession()
    clearStoredPlantId()
  })

  afterAll(() => {
    server.close()
  })

  it('shows every navigation entry to an administrator', async () => {
    role = 'Administrator'
    setSession('token', '2026-10-23T00:00:00Z')
    renderShell()

    expect(await screen.findByText('master')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /^System$/ }))
    expect(screen.getByRole('link', { name: 'Users' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Asset mappings' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Settings' })).toBeInTheDocument()
  })

  it('hides user administration and asset mappings from an operator', async () => {
    role = 'Operator'
    setSession('token', '2026-10-23T00:00:00Z')
    renderShell()

    expect(await screen.findByText('master')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /^System$/ }))
    expect(screen.getByRole('link', { name: 'Settings' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Users' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Asset mappings' })).not.toBeInTheDocument()
  })

  it('hides user administration and asset mappings from a viewer', async () => {
    role = 'Viewer'
    setSession('token', '2026-10-23T00:00:00Z')
    renderShell()

    expect(await screen.findByText('master')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /^System$/ }))
    expect(screen.getByRole('link', { name: 'Ingestion' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Users' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Asset mappings' })).not.toBeInTheDocument()
  })

  it('lets an administrator save settings and run a cycle', async () => {
    role = 'Administrator'
    setSession('token', '2026-10-23T00:00:00Z')
    renderPage(<SettingsPage />)
    expect(await screen.findByRole('button', { name: 'Save' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Send test notification' })).toBeInTheDocument()
  })

  it('hides settings edits from an operator', async () => {
    role = 'Operator'
    setSession('token', '2026-10-23T00:00:00Z')
    renderPage(<SettingsPage />)
    expect(await screen.findByRole('group', { name: 'low_current_ratio' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Send test notification' })).not.toBeInTheDocument()
  })

  it('shows alert and maintenance actions to an operator on those screens', async () => {
    role = 'Operator'
    setSession('token', '2026-10-23T00:00:00Z')
    const { unmount } = renderPage(<AlertDetailPage />, `/alerts/${alertId}`)
    expect(await screen.findByRole('button', { name: 'Acknowledge' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Create maintenance task' })).toBeInTheDocument()
    unmount()

    const maintenance = renderPage(<MaintenancePage />)
    expect(await screen.findByRole('button', { name: 'New task' })).toBeInTheDocument()
    maintenance.unmount()

    renderPage(<IngestionPage />)
    expect(await screen.findByText('Reachable')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Run cycle' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Rebuild baselines' })).not.toBeInTheDocument()
  })

  it('shows a viewer the readings and hides every write action', async () => {
    role = 'Viewer'
    setSession('token', '2026-10-23T00:00:00Z')
    const settings = renderPage(<SettingsPage />)
    expect(await screen.findByRole('group', { name: 'low_current_ratio' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Send test notification' })).not.toBeInTheDocument()
    settings.unmount()

    const alert = renderPage(<AlertDetailPage />, `/alerts/${alertId}`)
    expect(await screen.findByText('Fingerprint: low_current')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Acknowledge' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Resolve' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Create maintenance task' })).not.toBeInTheDocument()
    alert.unmount()

    const maintenance = renderPage(<MaintenancePage />)
    expect(await screen.findByRole('heading', { name: 'Maintenance' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'New task' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Create task' })).not.toBeInTheDocument()
    maintenance.unmount()

    renderPage(<IngestionPage />)
    expect(await screen.findByText('Reachable')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Run cycle' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Rebuild baselines' })).not.toBeInTheDocument()
  })

  it('asks for a new password and does not toast the forced-change denial', async () => {
    role = 'Viewer'
    mustChangePassword = true
    setSession('token', '2026-10-23T00:00:00Z')
    renderShell()

    expect(await screen.findByRole('heading', { name: 'Change password' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Overview' })).not.toBeInTheDocument()
    expect(screen.queryByText('password_change_required')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Account menu/ }))
    expect(screen.getByRole('button', { name: 'Log out' })).toBeInTheDocument()
  })
})
