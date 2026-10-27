import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { type ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'
import { clearSession, setSession } from '../../api/session.ts'
import { PlantProvider } from '../../app/PlantProvider.tsx'
import { clearStoredPlantId } from '../../app/plantStorage.ts'
import { theme } from '../../app/theme.ts'
import { signedInAccount } from '../auth/fixtures.ts'
import { MaintenancePage } from './MaintenancePage.tsx'

const origin = 'http://127.0.0.1:8000'
const plantId = '11111111-1111-4111-8111-111111111111'
const stringId = '55555555-5555-4555-8555-555555555551'
const alertId = '44444444-4444-4444-8444-444444444441'
const taskId = '88888888-8888-4888-8888-888888888881'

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

const user = signedInAccount('Administrator', 'master')

const openTask = {
  id: taskId,
  asset_type: 'string',
  asset_id: stringId,
  alert_id: alertId,
  title: 'Replace connector',
  description: null,
  assignee: null,
  status: 'open',
  created_at: '2026-10-22T06:40:00Z',
  updated_at: '2026-10-22T06:40:00Z',
  completion_note: null,
  due_date: null,
}

const seen: { method: string; path: string; body: unknown }[] = []

async function record(request: Request): Promise<void> {
  const text = await request.text()
  seen.push({
    method: request.method,
    path: new URL(request.url).pathname,
    body: text === '' ? null : JSON.parse(text),
  })
}

function maintenancePage(status: string | null) {
  const items = status === null || status === 'open' ? [openTask] : []
  return { items, total: items.length, limit: 200, offset: 0 }
}

const inverterId = '22222222-2222-4222-8222-222222222221'
const inverters = [
  { id: inverterId, plant_id: plantId, code: 'INV-01', name: 'Inverter 01', logger_code: null, active: true },
]
const strings = [
  {
    id: stringId,
    inverter_id: inverterId,
    code: 'PV12',
    name: 'String 12',
    input_index: 12,
    mppt_group: null,
    monitored: true,
    active: true,
  },
]

const server = setupServer(
  http.get(`${origin}/api/v1/plants/:plantId/inverters`, () => HttpResponse.json(inverters)),
  http.get(`${origin}/api/v1/inverters/:inverterId/strings`, () => HttpResponse.json(strings)),
  http.get(`${origin}/api/v1/plants`, () => HttpResponse.json(plants)),
  http.get(`${origin}/api/v1/auth/me`, () => HttpResponse.json(user)),
  http.get(`${origin}/api/v1/plants/:plantId/maintenance`, ({ request }) => {
    const status = new URL(request.url).searchParams.get('status')
    return HttpResponse.json(maintenancePage(status))
  }),
  http.post(`${origin}/api/v1/maintenance/:taskId/start`, async ({ request }) => {
    await record(request)
    return HttpResponse.json({ ...openTask, status: 'in_progress' })
  }),
  http.post(`${origin}/api/v1/maintenance/:taskId/complete`, async ({ request }) => {
    await record(request)
    return HttpResponse.json({ ...openTask, status: 'completed', completion_note: 'noted' })
  }),
  http.post(`${origin}/api/v1/maintenance`, async ({ request }) => {
    await record(request)
    return HttpResponse.json(openTask)
  }),
  http.post(`${origin}/api/v1/alerts/:alertId/resolve`, async ({ request }) => {
    await record(request)
    return HttpResponse.json({ error: { code: 'unexpected', message: 'resolve was called' } }, { status: 500 })
  }),
)

function renderMaintenance(path = '/maintenance') {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, refetchOnWindowFocus: false },
      mutations: { retry: false },
    },
  })
  function Wrapper({ children }: { readonly children: ReactNode }) {
    return (
      <QueryClientProvider client={client}>
        <PlantProvider>
          <MantineProvider theme={theme} env="test">
            <Notifications />
            <MemoryRouter initialEntries={[path]}>{children}</MemoryRouter>
          </MantineProvider>
        </PlantProvider>
      </QueryClientProvider>
    )
  }
  return render(<MaintenancePage />, { wrapper: Wrapper })
}

describe('maintenance', () => {
  beforeAll(() => {
    server.listen({ onUnhandledRequest: 'error' })
  })

  afterEach(() => {
    seen.length = 0
    server.resetHandlers()
    clearSession()
    clearStoredPlantId()
  })

  afterAll(() => {
    server.close()
  })

  it('creates a task from an alert with alert_id and title only', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    renderMaintenance(`/maintenance?alert_id=${alertId}`)

    expect(screen.queryByRole('textbox', { name: 'Asset id' })).not.toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: 'Asset type' })).not.toBeInTheDocument()
    const title = await screen.findByRole('textbox', { name: 'Title' })
    fireEvent.change(title, { target: { value: 'Inspect connector' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create task' }))

    await waitFor(() => {
      expect(seen).toContainEqual({
        method: 'POST',
        path: '/api/v1/maintenance',
        body: { alert_id: alertId, title: 'Inspect connector' },
      })
    })
    const created = seen.find((call) => call.path === '/api/v1/maintenance')
    expect(created?.body).not.toHaveProperty('asset_type')
    expect(created?.body).not.toHaveProperty('asset_id')
    expect(seen.some((call) => call.path.includes('/resolve'))).toBe(false)
  })

  it('creates a task from a picked asset with a due date', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    renderMaintenance()

    fireEvent.click(await screen.findByRole('button', { name: 'New task' }))
    const picker = await screen.findByRole('textbox', { name: 'Asset' })
    fireEvent.click(picker)
    fireEvent.change(picker, { target: { value: 'PV12' } })
    fireEvent.click(await screen.findByRole('option', { name: 'Inverter 01 · String 12 (PV12)' }))
    fireEvent.change(screen.getByRole('textbox', { name: 'Title' }), {
      target: { value: 'Inspect asset' },
    })
    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: '2026-11-03' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create task' }))

    await waitFor(() => {
      expect(seen).toContainEqual({
        method: 'POST',
        path: '/api/v1/maintenance',
        body: { asset_type: 'string', asset_id: stringId, title: 'Inspect asset', due_date: '2026-11-03' },
      })
    })
    const created = seen.find((call) => call.path === '/api/v1/maintenance')
    expect(created?.body).not.toHaveProperty('alert_id')
  })

  it('creates a panel task by id in manual mode', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    renderMaintenance()

    fireEvent.click(await screen.findByRole('button', { name: 'New task' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Panel or other asset by id' }))
    fireEvent.click(screen.getByRole('radio', { name: 'Panel' }))
    fireEvent.change(screen.getByRole('textbox', { name: 'Asset id' }), { target: { value: taskId } })
    fireEvent.change(screen.getByRole('textbox', { name: 'Title' }), { target: { value: 'Clean panel' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create task' }))

    await waitFor(() => {
      expect(seen).toContainEqual({
        method: 'POST',
        path: '/api/v1/maintenance',
        body: { asset_type: 'panel', asset_id: taskId, title: 'Clean panel' },
      })
    })
  })

  it('marks open tasks past their due date as overdue', async () => {
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/maintenance`, () =>
        HttpResponse.json({ items: [{ ...openTask, due_date: '2020-01-01' }], total: 1, limit: 200, offset: 0 }),
      ),
    )
    setSession('token', '2026-10-23T00:00:00Z')
    renderMaintenance()
    expect(await screen.findByText('2020-01-01 · overdue')).toBeInTheDocument()
  })

  it('starts a task with an empty body', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    renderMaintenance()

    fireEvent.click(await screen.findByRole('button', { name: 'Start' }))

    await waitFor(() => {
      expect(seen).toContainEqual({
        method: 'POST',
        path: `/api/v1/maintenance/${taskId}/start`,
        body: null,
      })
    })
  })

  it('completes a task with a note and does not resolve the alert', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    renderMaintenance()

    expect(await screen.findByText('Replace connector')).toBeInTheDocument()
    fireEvent.change(screen.getByRole('textbox', { name: 'Completion note' }), {
      target: { value: 'Replaced the fuse' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Complete' }))

    await waitFor(() => {
      expect(seen).toContainEqual({
        method: 'POST',
        path: `/api/v1/maintenance/${taskId}/complete`,
        body: { note: 'Replaced the fuse' },
      })
    })
    expect(seen.some((call) => call.path.includes('/resolve'))).toBe(false)
  })

  it('filters the list by status', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    let requested: string | null = null
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/maintenance`, ({ request }) => {
        requested = new URL(request.url).searchParams.get('status')
        return HttpResponse.json(maintenancePage(requested))
      }),
    )
    renderMaintenance()

    expect(await screen.findByText('Replace connector')).toBeInTheDocument()
    fireEvent.change(screen.getByRole('combobox', { name: 'Status' }), {
      target: { value: 'completed' },
    })

    await waitFor(() => {
      expect(requested).toBe('completed')
    })
    expect(screen.queryByText('Replace connector')).not.toBeInTheDocument()
    expect(screen.getByText('No maintenance tasks')).toBeInTheDocument()
  })
})
