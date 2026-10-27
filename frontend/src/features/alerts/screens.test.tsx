import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'
import { clearSession, getAccessToken, setSession } from '../../api/session.ts'
import { PlantProvider } from '../../app/PlantProvider.tsx'
import { clearStoredPlantId } from '../../app/plantStorage.ts'
import { theme } from '../../app/theme.ts'
import { shouldRetryQuery } from '../../lib/liveQuery.ts'
import { formatInTimeZone } from '../../lib/time.ts'
import { signedInAccount } from '../auth/fixtures.ts'
import { FLAG_EXPLANATION } from '../strings/heatmap.ts'
import { AlertDetailPage } from './AlertDetailPage.tsx'
import { AlertsPage } from './AlertsPage.tsx'
import { FlagsPage } from './FlagsPage.tsx'

const origin = 'http://127.0.0.1:8000'
const timeZone = 'Asia/Colombo'
const plantId = '11111111-1111-4111-8111-111111111111'
const stringA = '55555555-5555-4555-8555-555555555551'
const stringB = '55555555-5555-4555-8555-555555555552'
const alertId = '44444444-4444-4444-8444-444444444441'

const plants = [
  {
    id: plantId,
    code: 'CMB',
    name: 'Colombo Rooftop',
    timezone: timeZone,
    active: true,
    source_key: 'mock',
  },
]

const user = {
  ...signedInAccount('Administrator', 'master'),
  email: 'master@example.com',
}

function stringBody(id: string, code: string) {
  return {
    id,
    inverter_id: '33333333-3333-4333-8333-333333333333',
    code,
    name: code,
    input_index: 1,
    mppt_group: 1,
    monitored: true,
    active: true,
  }
}

const openAlert = {
  id: alertId,
  string_id: stringA,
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
}

const evaluation = {
  id: '77777777-7777-4777-8777-777777777771',
  string_id: stringA,
  cycle_id: '22222222-2222-4222-8222-222222222222',
  observed_at: '2026-10-22T06:25:00Z',
  actual_current_a: 2.5,
  expected_current_a: 8,
  deviation_ratio: 0.31,
  irradiance_w_m2: 600,
  baseline_level: 'string',
  baseline_confidence: 'high',
  outcome: 'abnormal',
  fingerprint: 'low_current',
  ineligibility_reason: null,
  severity: 'high',
  evaluated_at: '2026-10-22T06:26:00Z',
}

const flags = {
  items: [
    {
      string_id: stringA,
      fingerprint: 'low_current',
      consecutive_count: 2,
      last_abnormal_cycle_id: '22222222-2222-4222-8222-222222222222',
      window_start: '2026-10-22T12:00:00Z',
      window_end: '2026-10-22T12:10:00Z',
    },
    {
      string_id: stringB,
      fingerprint: 'zero_current',
      consecutive_count: 1,
      last_abnormal_cycle_id: null,
      window_start: null,
      window_end: null,
    },
  ],
  total: 2,
  limit: 200,
  offset: 0,
}

const alertPage = {
  items: [openAlert],
  total: 1,
  limit: 200,
  offset: 0,
}

const alertUrls: string[] = []
const resolveBodies: unknown[] = []

const server = setupServer(
  http.get(`${origin}/api/v1/plants`, () => HttpResponse.json(plants)),
  http.get(`${origin}/api/v1/auth/me`, () => HttpResponse.json(user)),
  http.get(`${origin}/api/v1/plants/:plantId/flags`, () => HttpResponse.json(flags)),
  http.get(`${origin}/api/v1/plants/:plantId/alerts`, ({ request }) => {
    alertUrls.push(request.url)
    return HttpResponse.json(alertPage)
  }),
  http.get(`${origin}/api/v1/alerts/:alertId`, () => HttpResponse.json({ ...openAlert, timeline: [evaluation] })),
  http.get(`${origin}/api/v1/alerts/:alertId/notifications`, () => HttpResponse.json({ items: [] })),
  http.get(`${origin}/api/v1/strings/:stringId`, ({ params }) => {
    const id = String(params.stringId)
    return HttpResponse.json(stringBody(id, id === stringB ? 'PV02' : 'PV01'))
  }),
  http.post(`${origin}/api/v1/alerts/:alertId/acknowledge`, () =>
    HttpResponse.json({
      ...openAlert,
      status: 'acknowledged',
      acknowledged_at: '2026-10-22T06:40:00Z',
      acknowledged_by: user.id,
    }),
  ),
  http.post(`${origin}/api/v1/alerts/:alertId/resolve`, async ({ request }) => {
    const body = await request.json()
    resolveBodies.push(body)
    const note = typeof body === 'object' && body !== null && 'note' in body ? String(body.note) : ''
    return HttpResponse.json({
      ...openAlert,
      status: 'resolved',
      resolution_note: note,
      resolved_at: '2026-10-22T08:00:00Z',
      resolved_by: user.id,
    })
  }),
)

function renderAt(path: string, appRetry = false) {
  if (getAccessToken() === null) {
    // PlantProvider asks for plants only with a session.
    setSession('token', '2099-01-01T00:00:00Z')
  }
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        retry: appRetry ? (failureCount, error) => shouldRetryQuery(failureCount, error, false) : false,
        refetchOnWindowFocus: false,
      },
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
              <Route path="/flags" element={<FlagsPage />} />
              <Route path="/alerts" element={<AlertsPage />} />
              <Route path="/alerts/:alertId" element={<AlertDetailPage />} />
            </Routes>
          </MemoryRouter>
        </MantineProvider>
      </PlantProvider>
    </QueryClientProvider>,
  )
}

describe('flags and alerts', () => {
  beforeAll(() => {
    server.listen({ onUnhandledRequest: 'error' })
  })

  afterEach(() => {
    alertUrls.length = 0
    resolveBodies.length = 0
    server.resetHandlers()
    clearSession()
    clearStoredPlantId()
  })

  afterAll(() => {
    server.close()
  })

  it('lists flags with the cycle window and the confirmation explanation', async () => {
    renderAt('/flags')

    const windowStart = formatInTimeZone('2026-10-22T12:00:00Z', timeZone)
    const windowEnd = formatInTimeZone('2026-10-22T12:10:00Z', timeZone)
    expect(await screen.findByRole('link', { name: 'PV01' })).toHaveAttribute('href', `/strings/${stringA}`)
    expect(screen.getByText(FLAG_EXPLANATION)).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: `${windowStart} – ${windowEnd}` })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'No cycle window' })).toBeInTheDocument()
    const flagged = screen.getByRole('row', { name: /low_current/ })
    expect(within(flagged).getAllByRole('cell')[3]).toHaveTextContent('2')
    expect(screen.getByRole('link', { name: 'PV02' })).toHaveAttribute('href', `/strings/${stringB}`)
    expect(screen.queryByText('Alert', { exact: true })).not.toBeInTheDocument()
  })

  it('requests alerts with the status and severity filters', async () => {
    renderAt('/alerts')

    expect(await screen.findByRole('link', { name: 'low_current' })).toHaveAttribute('href', `/alerts?alert=${alertId}`)
    expect(screen.getByText('Alert', { exact: true })).toBeInTheDocument()
    await waitFor(() => {
      expect(alertUrls.some((url) => !url.includes('status=') && url.includes('limit=200'))).toBe(true)
    })

    fireEvent.change(screen.getByRole('combobox', { name: 'Status' }), { target: { value: 'open' } })
    fireEvent.change(screen.getByRole('combobox', { name: 'Severity' }), { target: { value: 'high' } })

    await waitFor(() => {
      expect(alertUrls.some((url) => url.includes('status=open') && url.includes('severity=high'))).toBe(true)
    })
  })

  it('sets the severity filter when High is clicked', async () => {
    renderAt('/alerts')

    fireEvent.click(await screen.findByRole('button', { name: 'High: 1' }))

    expect(screen.getByRole('combobox', { name: 'Severity' })).toHaveValue('high')
    await waitFor(() => {
      expect(alertUrls.some((url) => url.includes('severity=high'))).toBe(true)
    })
  })

  it('shows the alert timeline and links maintenance to the alert', async () => {
    setSession('token', '2026-10-24T00:00:00Z')
    renderAt(`/alerts/${alertId}`)

    expect(await screen.findByLabelText('First detected')).toHaveTextContent(
      formatInTimeZone(openAlert.first_detected_at, timeZone),
    )
    expect(screen.getByLabelText('Confirmed')).toHaveTextContent(formatInTimeZone(openAlert.confirmed_at, timeZone))
    expect(screen.getByLabelText('Last seen')).toHaveTextContent(formatInTimeZone(openAlert.last_seen_at, timeZone))
    expect(screen.getByLabelText('Recovered')).toHaveTextContent('Not recovered')
    expect(
      screen.getByText('One abnormal cycle is a flag. The next consecutive cycle confirms the alert.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'abnormal' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '2.5 A' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: '600 W/m²' })).toBeInTheDocument()
    expect(screen.getByLabelText('Alert status')).toHaveTextContent('open')
    expect(screen.getByRole('button', { name: 'Resolve' })).toBeDisabled()
    expect(screen.getByRole('link', { name: 'Create maintenance task' })).toHaveAttribute(
      'href',
      `/maintenance?alert_id=${alertId}`,
    )
    expect(screen.getByText('No deliveries')).toBeInTheDocument()
  })

  it('opens the alert detail in a drawer from a deep link and closes it', async () => {
    setSession('token', '2026-10-24T00:00:00Z')
    renderAt(`/alerts?alert=${alertId}`)

    const drawer = await screen.findByRole('dialog', { name: /Alert detail/ })
    expect(await within(drawer).findByLabelText('Alert status')).toHaveTextContent('open')
    expect(within(drawer).getByRole('link', { name: 'Open full page' })).toHaveAttribute('href', `/alerts/${alertId}`)
    expect(within(drawer).getByRole('button', { name: 'Acknowledge' })).toBeInTheDocument()
    fireEvent.keyDown(drawer, { key: 'Escape' })
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: /Alert detail/ })).not.toBeInTheDocument()
    })
  })

  it('shows an error instead of loading forever when the alert is forbidden', async () => {
    // Regression: a 403 left "Loading alert" up while retries stacked "forbidden" toasts.
    const requests: string[] = []
    server.use(
      http.get(`${origin}/api/v1/alerts/:alertId`, ({ request }) => {
        requests.push(request.url)
        return HttpResponse.json({ error: { code: 'forbidden', message: 'forbidden' } }, { status: 403 })
      }),
      http.get(`${origin}/api/v1/alerts/:alertId/notifications`, ({ request }) => {
        requests.push(request.url)
        return HttpResponse.json({ error: { code: 'forbidden', message: 'forbidden' } }, { status: 403 })
      }),
    )
    setSession('token', '2026-10-24T00:00:00Z')
    renderAt(`/alerts/${alertId}`, true)

    const unavailable = await screen.findByRole('alert', { name: 'Alert unavailable' })
    expect(unavailable).toHaveTextContent('You do not have permission to view this alert.')
    expect(within(unavailable).getByRole('link', { name: 'Back to alerts' })).toHaveAttribute('href', '/alerts')
    expect(screen.queryByText('Loading alert')).not.toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getAllByText('forbidden')).toHaveLength(1)
    })
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(requests).toEqual([`${origin}/api/v1/alerts/${alertId}`])
    expect(screen.getAllByText('forbidden')).toHaveLength(1)
  })

  it('says when the alert does not exist', async () => {
    server.use(
      http.get(`${origin}/api/v1/alerts/:alertId`, () =>
        HttpResponse.json({ error: { code: 'not_found', message: 'alert not found' } }, { status: 404 }),
      ),
    )
    setSession('token', '2026-10-24T00:00:00Z')
    renderAt(`/alerts/${alertId}`, true)

    expect(await screen.findByRole('alert', { name: 'Alert unavailable' })).toHaveTextContent(
      'This alert does not exist.',
    )
    expect(screen.queryByText('Loading alert')).not.toBeInTheDocument()
  })

  it('shows delivery status for the alert', async () => {
    server.use(
      http.get(`${origin}/api/v1/alerts/:alertId/notifications`, () =>
        HttpResponse.json({
          items: [
            {
              id: '88888888-8888-4888-8888-888888888881',
              alert_id: alertId,
              channel: 'email',
              recipient: 'ops@example.com',
              status: 'pending',
              attempts: 1,
              last_error: 'smtp host is not configured',
              created_at: '2026-10-22T06:30:00Z',
              updated_at: '2026-10-22T06:30:00Z',
            },
          ],
        }),
      ),
    )
    setSession('token', '2026-10-24T00:00:00Z')
    renderAt(`/alerts/${alertId}`)

    const row = await screen.findByRole('row', { name: /ops@example.com/ })
    expect(within(row).getByRole('cell', { name: 'pending' })).toBeInTheDocument()
    expect(within(row).getByRole('cell', { name: '1' })).toBeInTheDocument()
    expect(within(row).getByRole('cell', { name: 'smtp host is not configured' })).toBeInTheDocument()
  })

  it('rolls acknowledge back when the API returns 409', async () => {
    let release: () => void = () => undefined
    const gate = new Promise<void>((resolve) => {
      release = resolve
    })
    server.use(
      http.post(`${origin}/api/v1/alerts/:alertId/acknowledge`, async () => {
        await gate
        return HttpResponse.json(
          {
            error: {
              code: 'invalid_transition',
              message: 'cannot acknowledge an alert that is acknowledged',
            },
          },
          { status: 409 },
        )
      }),
    )
    setSession('token', '2026-10-24T00:00:00Z')
    renderAt(`/alerts/${alertId}`)

    fireEvent.click(await screen.findByRole('button', { name: 'Acknowledge' }))
    await waitFor(() => {
      expect(screen.getByLabelText('Alert status')).toHaveTextContent('acknowledged')
    })
    release()
    expect(await screen.findByText('cannot acknowledge an alert that is acknowledged')).toBeInTheDocument()
    expect(screen.getByLabelText('Alert status')).toHaveTextContent('open')
  })

  it('resolves with a note and rolls back when resolve fails', async () => {
    setSession('token', '2026-10-24T00:00:00Z')
    const view = renderAt(`/alerts/${alertId}`)

    fireEvent.change(await screen.findByRole('textbox', { name: /resolution note/i }), {
      target: { value: 'Replaced the fuse' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Resolve' }))

    expect(await screen.findByLabelText('Resolution')).toHaveTextContent('Replaced the fuse')
    expect(screen.getByLabelText('Alert status')).toHaveTextContent('resolved')
    await waitFor(() => {
      expect(resolveBodies).toEqual([{ note: 'Replaced the fuse' }])
    })

    view.unmount()
    resolveBodies.length = 0
    let release: () => void = () => undefined
    const gate = new Promise<void>((resolve) => {
      release = resolve
    })
    server.use(
      http.post(`${origin}/api/v1/alerts/:alertId/resolve`, async () => {
        await gate
        return HttpResponse.json(
          { error: { code: 'invalid_transition', message: 'cannot resolve an alert that is resolved' } },
          { status: 409 },
        )
      }),
    )
    renderAt(`/alerts/${alertId}`)
    fireEvent.change(await screen.findByRole('textbox', { name: /resolution note/i }), {
      target: { value: 'Checked again' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Resolve' }))
    await waitFor(() => {
      expect(screen.getByLabelText('Alert status')).toHaveTextContent('resolved')
    })
    release()
    expect(await screen.findByText('cannot resolve an alert that is resolved')).toBeInTheDocument()
    expect(screen.getByLabelText('Alert status')).toHaveTextContent('open')
    expect(resolveBodies).toEqual([])
  })
  it('hides shelved alerts unless Show shelved is ticked', async () => {
    renderAt('/alerts')

    await screen.findByRole('link', { name: 'low_current' })
    await waitFor(() => {
      expect(alertUrls.some((url) => url.includes('shelved=false'))).toBe(true)
    })
    alertUrls.length = 0
    fireEvent.click(screen.getByRole('checkbox', { name: 'Show shelved' }))
    await waitFor(() => {
      expect(alertUrls.length).toBeGreaterThan(0)
    })
    expect(alertUrls.every((url) => !url.includes('shelved='))).toBe(true)
  })

  it('groups alerts by string and type with a count and first and last times', async () => {
    const groupUrls: string[] = []
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/alert-groups`, ({ request }) => {
        groupUrls.push(request.url)
        return HttpResponse.json({
          items: [
            {
              string_id: stringA,
              fingerprint: 'low_current',
              count: 3,
              active_count: 1,
              severity: 'high',
              first_detected_at: '2026-10-20T06:20:00Z',
              last_seen_at: '2026-10-22T06:30:00Z',
              latest: {
                ...openAlert,
                shelved: true,
                shelved_until: '2099-01-01T08:30:00Z',
                shelved_by: user.id,
                shelved_at: '2099-01-01T06:30:00Z',
              },
            },
          ],
          total: 1,
          limit: 200,
          offset: 0,
        })
      }),
    )
    renderAt('/alerts')

    fireEvent.click(await screen.findByText('Grouped by string + type'))

    const groups = await screen.findByRole('region', { name: 'Alert groups' })
    const row = await within(groups).findByRole('row', { name: /low_current/ })
    expect(within(row).getByRole('cell', { name: '3 alerts' })).toHaveTextContent('3')
    expect(within(row).getByRole('link', { name: 'low_current' })).toHaveAttribute(
      'href',
      `/alerts?view=grouped&alert=${alertId}`,
    )
    expect(await within(row).findByRole('link', { name: 'PV01' })).toBeInTheDocument()
    expect(row).toHaveTextContent('Shelved until')
    expect(within(groups).getByText(/1 group\./)).toBeInTheDocument()
    expect(screen.queryByRole('checkbox', { name: 'Show shelved' })).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Alert list' })).not.toBeInTheDocument()

    fireEvent.change(screen.getByRole('combobox', { name: 'Status' }), { target: { value: 'resolved' } })
    await waitFor(() => {
      expect(groupUrls.some((url) => url.includes('status=resolved'))).toBe(true)
    })
  })

  it('shelves an alert for 2 h and unshelves it', async () => {
    const shelveUrls: string[] = []
    const until = '2099-01-01T08:30:00Z'
    server.use(
      http.post(`${origin}/api/v1/alerts/:alertId/shelve`, ({ request }) => {
        shelveUrls.push(request.url)
        return HttpResponse.json({
          ...openAlert,
          shelved: true,
          shelved_until: until,
          shelved_by: user.id,
          shelved_at: '2099-01-01T06:30:00Z',
        })
      }),
      http.post(`${origin}/api/v1/alerts/:alertId/unshelve`, ({ request }) => {
        shelveUrls.push(request.url)
        return HttpResponse.json({ ...openAlert, shelved: false, shelved_until: null })
      }),
    )
    setSession('token', '2026-10-24T00:00:00Z')
    renderAt(`/alerts/${alertId}`)

    fireEvent.click(await screen.findByRole('button', { name: 'Shelve for 2 h' }))

    expect(await screen.findByLabelText('Shelved until')).toHaveTextContent(formatInTimeZone(until, timeZone))
    fireEvent.click(screen.getByRole('button', { name: 'Unshelve' }))
    await waitFor(() => {
      expect(screen.queryByLabelText('Shelved until')).not.toBeInTheDocument()
    })
    expect(shelveUrls).toEqual([
      `${origin}/api/v1/alerts/${alertId}/shelve`,
      `${origin}/api/v1/alerts/${alertId}/unshelve`,
    ])
  })

  it('does not offer Shelve to a viewer', async () => {
    server.use(http.get(`${origin}/api/v1/auth/me`, () => HttpResponse.json(signedInAccount('Viewer'))))
    setSession('token', '2026-10-24T00:00:00Z')
    renderAt(`/alerts/${alertId}`)

    expect(await screen.findByLabelText('Alert status')).toHaveTextContent('open')
    expect(screen.queryByRole('button', { name: 'Shelve for 2 h' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Acknowledge' })).not.toBeInTheDocument()
  })
})
