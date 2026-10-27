import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { configure, render, screen, fireEvent } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { type ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'
import { clearSession, setSession } from '../../api/session.ts'
import { PlantProvider } from '../../app/PlantProvider.tsx'
import { PlantSelector } from '../../app/PlantSelector.tsx'
import { clearStoredPlantId } from '../../app/plantStorage.ts'
import { theme } from '../../app/theme.ts'
import ingestion from './fixtures/ingestion.json' with { type: 'json' }
import overview from './fixtures/overview.json' with { type: 'json' }
import { IngestionPage } from './IngestionPage.tsx'
import { OverviewPage } from './OverviewPage.tsx'

configure({ asyncUtilTimeout: 5_000 })

const origin = 'http://127.0.0.1:8000'

let reading: typeof overview.reading | typeof overview.nullReading = overview.reading
let environment: typeof overview.environment | typeof overview.emptyEnvironment = overview.environment

function timelinePage(total = 2) {
  const now = Date.now()
  const recent = new Date(now - 60 * 60 * 1000).toISOString()
  const old = new Date(now - 48 * 60 * 60 * 1000).toISOString()
  const recentAlert = overview.timeline[0]
  const oldAlert = overview.timeline[1]
  if (recentAlert === undefined || oldAlert === undefined) {
    throw new Error('timeline fixture is missing alerts')
  }
  return {
    items: [
      { ...recentAlert, confirmed_at: recent },
      { ...oldAlert, confirmed_at: old },
    ],
    total,
    limit: 200,
    offset: 0,
  }
}

function alertsResponse(request: Request) {
  const status = new URL(request.url).searchParams.get('status')
  if (status === 'open') {
    return HttpResponse.json(overview.openAlerts)
  }
  if (status === 'acknowledged') {
    return HttpResponse.json(overview.acknowledgedAlerts)
  }
  return HttpResponse.json(timelinePage())
}

const server = setupServer(
  http.get(`${origin}/api/v1/plants`, () => HttpResponse.json(overview.plants)),
  http.get(`${origin}/api/v1/plants/:plantId/plant-reading`, () => HttpResponse.json(reading)),
  http.get(`${origin}/api/v1/plants/:plantId/environment`, () => HttpResponse.json(environment)),
  http.get(`${origin}/api/v1/plants/:plantId/flags`, () => HttpResponse.json(overview.flags)),
  http.get(`${origin}/api/v1/plants/:plantId/alerts`, ({ request }) => alertsResponse(request)),
  http.get(`${origin}/api/v1/plants/:plantId/cycles`, () => HttpResponse.json(ingestion.cycles)),
  http.get(`${origin}/api/v1/plants/:plantId`, () => HttpResponse.json(overview.plant)),
  http.get(`${origin}/api/v1/operations/source-health`, () => HttpResponse.json(ingestion.sourceHealth)),
  http.get(`${origin}/api/v1/auth/me`, () => HttpResponse.json(ingestion.user)),
)

function renderPage(ui: ReactNode) {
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
          <MemoryRouter>{ui}</MemoryRouter>
        </MantineProvider>
      </PlantProvider>
    </QueryClientProvider>,
  )
}

describe('overview and ingestion', () => {
  beforeAll(() => {
    server.listen({ onUnhandledRequest: 'error' })
  })

  afterEach(() => {
    reading = overview.reading
    environment = overview.environment
    server.resetHandlers()
    clearSession()
    clearStoredPlantId()
  })

  afterAll(() => {
    server.close()
  })

  it('renders the overview tile from fixture JSON', async () => {
    renderPage(<OverviewPage />)

    expect(await screen.findByRole('heading', { name: overview.plant.name })).toBeInTheDocument()
    expect(screen.getByText(`Strings: ${overview.plant.string_count}`)).toBeInTheDocument()
    expect(screen.getByText(`Monitored: ${overview.plant.monitored_count}`)).toBeInTheDocument()
    expect(screen.getByText(`Open alerts: ${overview.plant.open_alert_count}`)).toBeInTheDocument()
    expect(await screen.findByText('High: 1')).toBeInTheDocument()
    expect(screen.getByText('Medium: 1')).toBeInTheDocument()
    expect(screen.getByText('Low: 1')).toBeInTheDocument()
    expect(await screen.findByText(`Flags: ${overview.flags.total}`)).toBeInTheDocument()
    expect(screen.getByText(`Last cycle: ${overview.plant.last_cycle.status}`)).toBeInTheDocument()
    expect(await screen.findByText('12.5 kW')).toBeInTheDocument()
    expect(await screen.findByText('640 W/m²')).toBeInTheDocument()
    expect(await screen.findByText('low_current')).toBeInTheDocument()
    expect(screen.queryByText('stale_gap')).not.toBeInTheDocument()
    expect(screen.getByText('Alert high')).toBeInTheDocument()
  })

  it('renders No plant reading when plant power is null', async () => {
    reading = overview.nullReading
    renderPage(<OverviewPage />)

    expect(await screen.findByText('No plant reading')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Plant power' })).not.toHaveTextContent('kW')
  })

  it('renders No environment when the last hour has no points', async () => {
    environment = overview.emptyEnvironment
    renderPage(<OverviewPage />)

    expect(await screen.findByText('No environment')).toBeInTheDocument()
  })

  it('says the alert timeline is truncated when older rows in the window were not returned', async () => {
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/alerts`, ({ request }) => {
        const status = new URL(request.url).searchParams.get('status')
        if (status === 'open') {
          return HttpResponse.json(overview.openAlerts)
        }
        if (status === 'acknowledged') {
          return HttpResponse.json(overview.acknowledgedAlerts)
        }
        const now = Date.now()
        const recent = new Date(now - 60 * 60 * 1000).toISOString()
        const older = new Date(now - 2 * 60 * 60 * 1000).toISOString()
        const first = overview.timeline[0]
        const second = overview.timeline[1]
        if (first === undefined || second === undefined) {
          throw new Error('timeline fixture is missing alerts')
        }
        return HttpResponse.json({
          items: [
            { ...first, confirmed_at: recent },
            { ...second, confirmed_at: older, fingerprint: 'older_in_window' },
          ],
          total: 5,
          limit: 200,
          offset: 0,
        })
      }),
    )

    renderPage(<OverviewPage />)

    expect(await screen.findByText(/timeline is truncated/i)).toBeInTheDocument()
    expect(screen.getByText('older_in_window')).toBeInTheDocument()
  })

  it('renders a failed cycle status on the ingestion screen', async () => {
    renderPage(<IngestionPage />)

    expect(await screen.findByRole('cell', { name: 'failed' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'succeeded' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'fetch failed: TimeoutError' })).toBeInTheDocument()
    expect(screen.getByText('Unreachable')).toBeInTheDocument()
  })

  it('keeps a failed run-cycle status and shows the response counts', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    let windowStart = ''
    server.use(
      http.post(`${origin}/api/v1/operations/run-cycle`, async ({ request }) => {
        const body = (await request.json()) as { window_start: string }
        windowStart = body.window_start
        return HttpResponse.json(ingestion.runResult)
      }),
    )

    renderPage(<IngestionPage />)

    expect(
      await screen.findByText('Read in Asia/Colombo and sent with that offset.'),
    ).toBeInTheDocument()
    const button = screen.getByRole('button', { name: 'Run cycle' })
    expect(button).toBeEnabled()
    const input = document.querySelector('input[type="datetime-local"]')
    if (!(input instanceof HTMLInputElement)) {
      throw new Error('Window start input is missing')
    }
    fireEvent.change(input, { target: { value: '2026-10-22T12:00' } })
    const form = input.form
    if (form === null) {
      throw new Error('Run cycle form is missing')
    }
    fireEvent.submit(form)

    const report = await screen.findByRole('region', { name: 'Last run' })
    expect(report).toHaveTextContent('Status: failed')
    expect(report).toHaveTextContent('Received: 8')
    expect(report).toHaveTextContent('Stored: 5')
    expect(report).toHaveTextContent('Rejected: 3')
    expect(screen.getByRole('cell', { name: 'failed' })).toBeInTheDocument()
    expect(windowStart).toBe('2026-10-22T12:00:00+05:30')
  })

  it('shows a skipped evaluation instead of zero counts', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    server.use(
      http.post(`${origin}/api/v1/operations/run-cycle`, () =>
        HttpResponse.json({
          ...ingestion.runResult,
          status: 'succeeded',
          error_summary: null,
          evaluation: {
            cycle_id: ingestion.runResult.cycle_id,
            status: 'skipped',
            skip_reason: 'window_out_of_order',
            normal: 0,
            abnormal: 0,
            ineligible: 0,
            flags: 0,
            confirmations: 0,
            refreshes: 0,
            recoveries: 0,
          },
        }),
      ),
    )

    renderPage(<IngestionPage />)
    expect(
      await screen.findByText('Read in Asia/Colombo and sent with that offset.'),
    ).toBeInTheDocument()
    const input = document.querySelector('input[type="datetime-local"]')
    if (!(input instanceof HTMLInputElement) || input.form === null) {
      throw new Error('Run cycle form is missing')
    }
    fireEvent.change(input, { target: { value: '2026-10-22T12:00' } })
    fireEvent.submit(input.form)

    const report = await screen.findByRole('region', { name: 'Last run' })
    expect(report).toHaveTextContent('Evaluation skipped: window_out_of_order')
    expect(report).not.toHaveTextContent('Evaluation normal')
  })

  it('stores the chosen plant when several plants are returned', async () => {
    const second = {
      ...overview.plants[0],
      id: '99999999-9999-4999-8999-999999999999',
      code: 'KDY',
      name: 'Kandy Ground',
    }
    server.use(
      http.get(`${origin}/api/v1/plants`, () => HttpResponse.json([overview.plants[0], second])),
    )

    renderPage(<PlantSelector />)

    const select = await screen.findByRole('combobox', { name: 'Plant' })
    fireEvent.change(select, { target: { value: second.id } })
    expect(sessionStorage.getItem('solaraim.plant_id')).toBe(second.id)
  })
})
