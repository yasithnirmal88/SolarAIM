import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { type ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'
import { clearSession, setSession } from '../../api/session.ts'
import { theme } from '../../app/theme.ts'
import { signedInAccount } from '../auth/fixtures.ts'
import { SettingsPage } from './SettingsPage.tsx'

const origin = 'http://127.0.0.1:8000'

let username = 'master'

const detection = {
  category: 'detection',
  items: [
    { key: 'low_current_ratio', value: 0.6 },
    { key: 'custom_note', value: 'east roof' },
  ],
}

const baseline = {
  category: 'baseline',
  items: [{ key: 'baseline_min_samples', value: 12 }],
}

const ingestion = {
  category: 'ingestion',
  items: [
    { key: 'inverter_status_map', value: { normal: 'online' } },
    { key: 'max_string_current_a', value: 30 },
  ],
}

const notificationsCategory = {
  category: 'notifications',
  items: [
    { key: 'recipients', value: ['ops@example.com'] },
    { key: 'min_severity', value: 'low' },
    { key: 'notify_recovery', value: false },
    { key: 'delivery_mode', value: 'immediate' },
  ],
}

const economics = {
  category: 'economics',
  items: [
    { key: 'tariff_lkr_per_kwh', value: 42.5 },
    { key: 'dc_capacity_kwp', value: null },
  ],
}

const puts: { path: string; body: unknown }[] = []

function categoryBody(category: string) {
  if (category === 'baseline') {
    return baseline
  }
  if (category === 'ingestion') {
    return ingestion
  }
  if (category === 'notifications') {
    return notificationsCategory
  }
  if (category === 'economics') {
    return economics
  }
  return detection
}

const server = setupServer(
  http.get(`${origin}/api/v1/auth/me`, () =>
    HttpResponse.json(
      signedInAccount(username === 'master' ? 'Administrator' : 'Operator', username),
    ),
  ),
  http.get(`${origin}/api/v1/configuration/:category`, ({ params }) => {
    const category = typeof params.category === 'string' ? params.category : ''
    return HttpResponse.json(categoryBody(category))
  }),
  http.put(`${origin}/api/v1/configuration/:category/:key`, async ({ request }) => {
    const path = new URL(request.url).pathname
    const body = await request.json()
    puts.push({ path, body })
    const key = path.split('/').at(-1) ?? ''
    const value = typeof body === 'object' && body !== null && 'value' in body ? body.value : null
    return HttpResponse.json({ key, value })
  }),
  http.post(`${origin}/api/v1/operations/test-notification`, () =>
    HttpResponse.json({
      results: [{ recipient: 'ops@example.com', status: 'sent', error: null }],
    }),
  ),
)

function renderSettings() {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, refetchOnWindowFocus: false },
      mutations: { retry: false },
    },
  })
  function Wrapper({ children }: { readonly children: ReactNode }) {
    return (
      <QueryClientProvider client={client}>
        <MantineProvider theme={theme}>
          <Notifications />
          <MemoryRouter>{children}</MemoryRouter>
        </MantineProvider>
      </QueryClientProvider>
    )
  }
  return render(<SettingsPage />, { wrapper: Wrapper })
}

describe('settings', () => {
  beforeAll(() => {
    server.listen({ onUnhandledRequest: 'error' })
  })

  afterEach(() => {
    username = 'master'
    puts.length = 0
    server.resetHandlers()
    clearSession()
  })

  afterAll(() => {
    server.close()
  })

  it('shows live values and no save control without edit_configuration', async () => {
    username = 'operator'
    setSession('token', '2026-10-23T00:00:00Z')
    renderSettings()

    const ratio = await screen.findByRole('group', { name: 'low_current_ratio' })
    expect(within(ratio).getByText('0.6')).toBeInTheDocument()
    expect(within(ratio).getByText('Default 0.60')).toBeInTheDocument()
    const unknown = screen.getByRole('group', { name: 'custom_note' })
    expect(within(unknown).getByText('custom_note')).toBeInTheDocument()
    expect(within(unknown).getByText('east roof')).toBeInTheDocument()
    expect(within(unknown).queryByText(/default/i)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save' })).not.toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  })

  it('shows an unset economics value as Not set to a reader', async () => {
    username = 'operator'
    setSession('token', '2026-10-23T00:00:00Z')
    renderSettings()

    const capacity = await screen.findByRole('group', { name: 'dc_capacity_kwp' })
    expect(within(capacity).getByText('Not set')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Economics' })).toBeInTheDocument()
  })

  it('saves null when master clears the tariff and rejects a negative capacity', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    renderSettings()

    const tariff = await screen.findByRole('form', { name: 'tariff_lkr_per_kwh' })
    fireEvent.change(within(tariff).getByRole('textbox', { name: 'tariff_lkr_per_kwh' }), {
      target: { value: '' },
    })
    fireEvent.click(within(tariff).getByRole('button', { name: 'Save' }))
    await waitFor(() => {
      expect(puts).toContainEqual({
        path: '/api/v1/configuration/economics/tariff_lkr_per_kwh',
        body: { value: null },
      })
    })

    const capacity = screen.getByRole('form', { name: 'dc_capacity_kwp' })
    expect(within(capacity).getByRole('textbox', { name: 'dc_capacity_kwp' })).toHaveAttribute('placeholder', 'Not set')
    fireEvent.change(within(capacity).getByRole('textbox', { name: 'dc_capacity_kwp' }), {
      target: { value: '-5' },
    })
    fireEvent.click(within(capacity).getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Value must be a positive number, or empty for not set')).toBeInTheDocument()
    expect(puts.filter((entry) => entry.path.endsWith('dc_capacity_kwp'))).toEqual([])
  })

  it('puts the edited value when master saves a setting', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    renderSettings()

    const form = await screen.findByRole('form', { name: 'low_current_ratio' })
    fireEvent.change(within(form).getByRole('textbox', { name: 'low_current_ratio' }), {
      target: { value: '0.55' },
    })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    await waitFor(() => {
      expect(puts).toContainEqual({
        path: '/api/v1/configuration/detection/low_current_ratio',
        body: { value: 0.55 },
      })
    })
  })

  it('puts an object when master saves the inverter status map', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    renderSettings()

    const form = await screen.findByRole('form', { name: 'inverter_status_map' })
    fireEvent.change(within(form).getByRole('textbox', { name: 'inverter_status_map' }), {
      target: { value: '{"fault":"offline"}' },
    })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    await waitFor(() => {
      expect(puts).toContainEqual({
        path: '/api/v1/configuration/ingestion/inverter_status_map',
        body: { value: { fault: 'offline' } },
      })
    })
  })

  it('shows the envelope message and keeps the previous value when a save fails', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    server.use(
      http.put(`${origin}/api/v1/configuration/:category/:key`, async ({ request }) => {
        const path = new URL(request.url).pathname
        const body = await request.json()
        puts.push({ path, body })
        return HttpResponse.json(
          { error: { code: 'validation_error', message: 'configuration value is not valid' } },
          { status: 400 },
        )
      }),
    )
    renderSettings()

    const form = await screen.findByRole('form', { name: 'low_current_ratio' })
    const field = within(form).getByRole('textbox', { name: 'low_current_ratio' })
    fireEvent.change(field, { target: { value: '0.55' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('configuration value is not valid')).toBeInTheDocument()
    await waitFor(() => {
      expect(within(form).getByRole('textbox', { name: 'low_current_ratio' })).toHaveValue('0.6')
    })
    expect(puts[0]?.body).toEqual({ value: 0.55 })
  })

  it('puts recipients, minimum severity, and the recovery flag', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    renderSettings()

    const recipients = await screen.findByRole('form', { name: 'recipients' })
    fireEvent.change(within(recipients).getByRole('textbox', { name: 'recipients' }), {
      target: { value: '["plant@example.com","plant@example.com"]' },
    })
    fireEvent.click(within(recipients).getByRole('button', { name: 'Save' }))

    const severity = await screen.findByRole('form', { name: 'min_severity' })
    fireEvent.change(within(severity).getByRole('textbox', { name: 'min_severity' }), {
      target: { value: 'high' },
    })
    fireEvent.click(within(severity).getByRole('button', { name: 'Save' }))

    const recovery = await screen.findByRole('form', { name: 'notify_recovery' })
    fireEvent.change(within(recovery).getByRole('textbox', { name: 'notify_recovery' }), {
      target: { value: 'false' },
    })
    fireEvent.click(within(recovery).getByRole('button', { name: 'Save' }))

    const mode = await screen.findByRole('form', { name: 'delivery_mode' })
    fireEvent.change(within(mode).getByRole('textbox', { name: 'delivery_mode' }), {
      target: { value: 'hourly_digest' },
    })
    fireEvent.click(within(mode).getByRole('button', { name: 'Save' }))

    await waitFor(() => {
      expect(puts).toEqual([
        {
          path: '/api/v1/configuration/notifications/recipients',
          body: { value: ['plant@example.com', 'plant@example.com'] },
        },
        {
          path: '/api/v1/configuration/notifications/min_severity',
          body: { value: 'high' },
        },
        {
          path: '/api/v1/configuration/notifications/notify_recovery',
          body: { value: false },
        },
        {
          path: '/api/v1/configuration/notifications/delivery_mode',
          body: { value: 'hourly_digest' },
        },
      ])
    })
    expect(screen.getByText(/Recovery email is not sent/)).toBeInTheDocument()
    expect(screen.getByText(/hourly_digest \(one email per hour/)).toBeInTheDocument()
  })

  it('posts a test notification for the master user', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    renderSettings()

    fireEvent.click(await screen.findByRole('button', { name: 'Send test notification' }))
    expect(await screen.findByText('Test notification sent')).toBeInTheDocument()
  })
})
