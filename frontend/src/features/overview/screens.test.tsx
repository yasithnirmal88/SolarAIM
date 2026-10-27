import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { configure, render, screen, fireEvent, within, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { type ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'
import { clearSession, getAccessToken, setSession } from '../../api/session.ts'
import { PlantProvider } from '../../app/PlantProvider.tsx'
import { PlantSelector } from '../../app/PlantSelector.tsx'
import { clearStoredPlantId } from '../../app/plantStorage.ts'
import { theme } from '../../app/theme.ts'
import ingestion from './fixtures/ingestion.json' with { type: 'json' }
import overview from './fixtures/overview.json' with { type: 'json' }
import { IngestionPage } from './IngestionPage.tsx'
import { OverviewPage } from './OverviewPage.tsx'
import { performanceFixture } from '../reports/fixtures.ts'
import { DAILY_YIELD_ROUTE_MISSING, PLANT_READINGS_ROUTE_MISSING } from './yieldToday.ts'

configure({ asyncUtilTimeout: 5_000 })

const origin = 'http://127.0.0.1:8000'

let reading: typeof overview.reading | typeof overview.nullReading = overview.reading
let environment: typeof overview.environment | typeof overview.emptyEnvironment = overview.environment
let plantReadingsToday:
  | typeof overview.plantReadingsToday
  | typeof overview.emptyPlantReadingsToday = overview.plantReadingsToday

/** The Active alarms panel opens on the active list; the 24-hour timeline is its second tab. */
async function showLast24Hours() {
  fireEvent.click(await screen.findByRole('tab', { name: /Last 24 h/ }))
}

function timelinePage(total = 2) {
  return {
    items: overview.timeline,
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
  http.get(`${origin}/api/v1/plants/:plantId/plant-readings`, () => HttpResponse.json(plantReadingsToday)),
  http.get(`${origin}/api/v1/plants/:plantId/environment`, () => HttpResponse.json(environment)),
  http.get(`${origin}/api/v1/plants/:plantId/performance`, () => HttpResponse.json(performanceFixture())),
  http.get(`${origin}/api/v1/plants/:plantId/flags`, () => HttpResponse.json(overview.flags)),
  http.get(`${origin}/api/v1/plants/:plantId/alerts`, ({ request }) => alertsResponse(request)),
  http.get(`${origin}/api/v1/plants/:plantId/cycles`, () => HttpResponse.json(ingestion.cycles)),
  http.get(`${origin}/api/v1/plants/:plantId`, () => HttpResponse.json(overview.plant)),
  http.get(`${origin}/api/v1/plants/:plantId/inverters`, () => HttpResponse.json([])),
  http.get(`${origin}/api/v1/plants/:plantId/latest`, () =>
    HttpResponse.json({ items: [], total: 0, limit: 0, offset: 0 }),
  ),
  http.get(`${origin}/api/v1/plants/:plantId/string-snapshot`, () =>
    HttpResponse.json({
      state: 'live',
      reason: null,
      as_of: null,
      latest_observed_at: null,
      latest_irradiance_w_m2: null,
      items: [],
    }),
  ),
  http.get(`${origin}/api/v1/configuration/detection`, () =>
    HttpResponse.json({ category: 'detection', items: [] }),
  ),
  http.get(`${origin}/api/v1/operations/source-health`, () => HttpResponse.json(ingestion.sourceHealth)),
  http.get(`${origin}/api/v1/auth/me`, () => HttpResponse.json(ingestion.user)),
)

function renderPage(ui: ReactNode) {
  if (getAccessToken() === null) {
    // PlantProvider asks for plants only with a session.
    setSession('token', '2099-01-01T00:00:00Z')
  }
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
    plantReadingsToday = overview.plantReadingsToday
    server.resetHandlers()
    clearSession()
    clearStoredPlantId()
  })

  afterAll(() => {
    server.close()
  })

  it('shows the last daylight cycle on the string matrix at night instead of a blank grid', async () => {
    const inverterId = '77777777-7777-4777-8777-777777777771'
    const strings = [
      { id: 's-day', inverter_id: inverterId, code: 'inv-pv01', name: 'PV1', input_index: 1, mppt_group: null, monitored: true },
      { id: 's-gap', inverter_id: inverterId, code: 'inv-pv02', name: 'PV2', input_index: 2, mppt_group: null, monitored: true },
    ]
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/inverters`, () =>
        HttpResponse.json([{ id: inverterId, plant_id: overview.plant.id, code: 'inv', name: 'Inverter' }]),
      ),
      http.get(`${origin}/api/v1/inverters/:inverterId/strings`, () => HttpResponse.json(strings)),
      http.get(`${origin}/api/v1/plants/:plantId/string-snapshot`, () =>
        HttpResponse.json({
          state: 'last_daylight',
          reason: 'outside_daylight',
          as_of: '2026-10-27T12:30:00Z',
          latest_observed_at: '2026-10-27T14:00:00Z',
          latest_irradiance_w_m2: 0,
          items: [
            {
              string_id: 's-day',
              observed_at: '2026-10-27T12:30:00Z',
              current_a: 3,
              voltage_v: 700,
              quality: 'ok',
              expected_current_a: 6,
              deviation_ratio: 0.5,
            },
          ],
        }),
      ),
    )

    renderPage(<OverviewPage />)

    const matrix = await screen.findByRole('region', { name: 'String matrix' })
    expect(await within(matrix).findByTestId('matrix-notice')).toHaveTextContent(
      'Outside daylight hours · showing last daylight cycle (27 Oct, 18:00)',
    )
    expect(within(matrix).getByTitle('inv-pv01')).toHaveAttribute('data-tone', 'low')
    expect(within(matrix).getByTitle('inv-pv02')).toHaveAttribute('data-tone', 'no-data')
  })

  it('renders the overview tile from fixture JSON', async () => {
    renderPage(<OverviewPage />)
    await showLast24Hours()

    expect(await screen.findByRole('heading', { name: overview.plant.name })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Strings' })).toHaveTextContent(
      `${overview.plant.monitored_count} / ${overview.plant.string_count}`,
    )
    expect(await screen.findByText('High: 1')).toBeInTheDocument()
    expect(screen.getByText('Medium: 1')).toBeInTheDocument()
    expect(screen.getByText('Low: 1')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Flags' })).toHaveTextContent(String(overview.flags.total))
    expect(screen.getByRole('region', { name: 'Last cycle' })).toHaveTextContent(overview.plant.last_cycle.status)
    expect(await screen.findByText('12.5 kW')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Energy' })).toHaveTextContent('80.2 kWh')
    expect(screen.getByRole('region', { name: 'Energy' })).toHaveTextContent('1,400 kWh')
    expect(await screen.findByText('640 W/m²')).toBeInTheDocument()
    expect(await screen.findByText('low_current')).toBeInTheDocument()
    expect(screen.queryByText('stale_gap')).not.toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'Alert timeline' })).getByText('High')).toBeInTheDocument()
    expect(screen.getByText(/Readings as of/)).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Yield today' })).toBeInTheDocument()
  })

  it('requests plant readings for the anchored local day', async () => {
    let from = ''
    let to = ''
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/plant-readings`, ({ request }) => {
        const params = new URL(request.url).searchParams
        // The same-time-yesterday KPI comparison asks for a short window; this test checks the day request.
        if (Date.parse(params.get('to') ?? '') - Date.parse(params.get('from') ?? '') > 2 * 3_600_000) {
          from = params.get('from') ?? ''
          to = params.get('to') ?? ''
        }
        return HttpResponse.json(overview.plantReadingsToday)
      }),
    )

    renderPage(<OverviewPage />)

    expect(await screen.findByRole('region', { name: 'Yield today' })).toBeInTheDocument()
    await waitFor(() => {
      expect(from).toMatch(/2026-10-22T00:00:00/)
      expect(to).toMatch(/2026-10-23T00:00:00/)
    })
  })

  it('explains a missing plant-readings route instead of printing Not Found', async () => {
    // Regression: an API started before plant-readings existed answered the framework 404
    // and the Yield today card showed the bare text "Not Found".
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/plant-readings`, () =>
        HttpResponse.json({ error: { code: 'not_found', message: 'Not Found' } }, { status: 404 }),
      ),
    )

    renderPage(<OverviewPage />)

    const yieldCard = await screen.findByRole('region', { name: 'Yield today' })
    await waitFor(() => {
      expect(yieldCard).toHaveTextContent(PLANT_READINGS_ROUTE_MISSING)
    })
    expect(yieldCard).not.toHaveTextContent(/^Not Found$/)
    expect(screen.getByRole('region', { name: 'Energy trend' })).toHaveTextContent(PLANT_READINGS_ROUTE_MISSING)
  })

  it('opens the month and year yield views from daily yield', async () => {
    const ranges: string[] = []
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/daily-yield`, ({ request }) => {
        const params = new URL(request.url).searchParams
        ranges.push(`${params.get('from') ?? ''}/${params.get('to') ?? ''}`)
        return HttpResponse.json({
          items: [
            { date: '2026-10-21', yield_kwh: 70 },
            { date: '2026-10-22', yield_kwh: 80.2 },
          ],
          total: 2,
          limit: 2,
          offset: 0,
        })
      }),
    )

    renderPage(<OverviewPage />)

    const yieldCard = await screen.findByRole('region', { name: 'Yield today' })
    expect(await screen.findByText('12.5 kW')).toBeInTheDocument()
    expect(within(yieldCard).getByRole('tab', { name: 'Month' })).toBeEnabled()
    expect(ranges).toEqual([])

    fireEvent.click(within(yieldCard).getByRole('tab', { name: 'Month' }))
    expect(await within(yieldCard).findByRole('heading', { name: 'Yield by day, Oct 2026' })).toBeInTheDocument()
    expect(within(yieldCard).getByRole('tab', { name: 'Month' })).toHaveAttribute('aria-selected', 'true')
    await waitFor(() => {
      expect(ranges).toEqual(['2026-10-01/2026-11-01'])
    })

    fireEvent.click(within(yieldCard).getByRole('tab', { name: 'Year' }))
    expect(await within(yieldCard).findByRole('heading', { name: 'Yield by month, 2026' })).toBeInTheDocument()
    await waitFor(() => {
      expect(ranges).toEqual(['2026-10-01/2026-11-01', '2026-01-01/2027-01-01'])
    })

    fireEvent.click(within(yieldCard).getByRole('tab', { name: 'Day' }))
    expect(within(yieldCard).getByRole('heading', { name: 'Yield today' })).toBeInTheDocument()
  })

  it('explains a missing daily-yield route on the month view', async () => {
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/daily-yield`, () =>
        HttpResponse.json({ error: { code: 'not_found', message: 'Not Found' } }, { status: 404 }),
      ),
    )

    renderPage(<OverviewPage />)

    const yieldCard = await screen.findByRole('region', { name: 'Yield today' })
    expect(await screen.findByText('12.5 kW')).toBeInTheDocument()
    fireEvent.click(within(yieldCard).getByRole('tab', { name: 'Month' }))
    await waitFor(() => {
      expect(yieldCard).toHaveTextContent(DAILY_YIELD_ROUTE_MISSING)
    })
  })

  it('labels ranked strings and alert rows with the inverter and input', async () => {
    const inverterId = '77777777-7777-4777-8777-777777777771'
    const strings = [
      {
        id: '55555555-5555-4555-8555-555555555551',
        inverter_id: inverterId,
        code: 'mdb1-inverter-01-pv12',
        name: 'PV12',
        input_index: 12,
        mppt_group: null,
        monitored: true,
      },
      {
        id: '55555555-5555-4555-8555-555555555552',
        inverter_id: inverterId,
        code: 'mdb1-inverter-01-pv05',
        name: 'PV5',
        input_index: 5,
        mppt_group: null,
        monitored: true,
      },
    ]
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/inverters`, () =>
        HttpResponse.json([{ id: inverterId, plant_id: overview.plant.id, code: 'mdb1-inverter-01', name: 'Inverter-01' }]),
      ),
      http.get(`${origin}/api/v1/inverters/:inverterId/strings`, () => HttpResponse.json(strings)),
      http.get(`${origin}/api/v1/plants/:plantId/latest`, () =>
        HttpResponse.json({
          items: [
            {
              string_id: strings[0]?.id,
              observed_at: '2026-10-22T12:05:00Z',
              current_a: 3,
              voltage_v: 700,
              quality: 'valid',
              expected_current_a: 6,
              deviation_ratio: 0.5,
            },
            {
              // An insufficient baseline (expected at or below zero_current_a) is not ranked.
              string_id: strings[1]?.id,
              observed_at: '2026-10-22T12:05:00Z',
              current_a: 0,
              voltage_v: 700,
              quality: 'valid',
              expected_current_a: 0.1,
              deviation_ratio: 0,
            },
          ],
          total: 2,
          limit: 2,
          offset: 0,
        }),
      ),
    )

    renderPage(<OverviewPage />)
    await showLast24Hours()

    const ranking = await screen.findByRole('region', { name: 'String ranking' })
    expect(await within(ranking).findByText('INV-01 PV12')).toHaveAttribute('title', 'mdb1-inverter-01-pv12')
    expect(within(ranking).getByText('0.50')).toBeInTheDocument()
    expect(within(ranking).queryByText('INV-01 PV05')).not.toBeInTheDocument()
    const timeline = screen.getByRole('region', { name: 'Alert timeline' })
    expect(await within(timeline).findByText('INV-01 PV12')).toBeInTheDocument()
  })

  it('keeps an irradiance point and a confirmed alert from a reading weeks ago', async () => {
    const observedAt = '2026-09-29T05:35:00.000Z'
    let environmentTo = ''
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/plant-reading`, () =>
        HttpResponse.json({ ...overview.reading, observed_at: observedAt }),
      ),
      http.get(`${origin}/api/v1/plants/:plantId/environment`, ({ request }) => {
        const params = new URL(request.url).searchParams
        // Only the latest-hour request; the KPI sparklines ask for the last 24 h separately.
        if (Date.parse(params.get('to') ?? '') - Date.parse(params.get('from') ?? '') <= 2 * 3_600_000) {
          environmentTo = params.get('to') ?? ''
        }
        return HttpResponse.json({
          items: [
            {
              observed_at: '2026-09-29T05:20:00.000Z',
              irradiance_w_m2: 810,
              ambient_temp_c: 29,
              module_temp_c: 40,
              wind_speed_ms: 1,
            },
          ],
          total: 1,
          limit: 1,
          offset: 0,
        })
      }),
      http.get(`${origin}/api/v1/plants/:plantId/alerts`, ({ request }) => {
        const status = new URL(request.url).searchParams.get('status')
        if (status === 'open') {
          return HttpResponse.json(overview.openAlerts)
        }
        if (status === 'acknowledged') {
          return HttpResponse.json(overview.acknowledgedAlerts)
        }
        const inside = overview.timeline[0]
        const outside = overview.timeline[1]
        if (inside === undefined || outside === undefined) {
          throw new Error('timeline fixture is missing alerts')
        }
        return HttpResponse.json({
          items: [
            { ...inside, confirmed_at: '2026-09-29T04:00:00.000Z', fingerprint: 'replay_low' },
            { ...outside, confirmed_at: '2026-09-27T04:00:00.000Z', fingerprint: 'too_old' },
            { ...outside, id: '77777777-7777-4777-8777-777777777777', confirmed_at: '2026-10-22T11:50:00.000Z', fingerprint: 'later_day' },
          ],
          total: 3,
          limit: 200,
          offset: 0,
        })
      }),
    )

    renderPage(<OverviewPage />)
    await showLast24Hours()

    expect(await screen.findByText('810 W/m²')).toBeInTheDocument()
    expect(await screen.findByText('replay_low')).toBeInTheDocument()
    expect(screen.queryByText('too_old')).not.toBeInTheDocument()
    expect(screen.queryByText('later_day')).not.toBeInTheDocument()
    expect(screen.getByText(/Readings as of/)).toHaveTextContent('11:05')
    expect(environmentTo).toBe(observedAt)
  })

  it('ends the irradiance hour at now when the plant reading is inside the last hour', async () => {
    const observedAt = new Date(Date.now() - 30 * 60 * 1000).toISOString()
    let environmentTo = ''
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/plant-reading`, () =>
        HttpResponse.json({ ...overview.reading, observed_at: observedAt }),
      ),
      http.get(`${origin}/api/v1/plants/:plantId/environment`, ({ request }) => {
        const params = new URL(request.url).searchParams
        // Only the latest-hour request; the KPI sparklines ask for the last 24 h separately.
        if (Date.parse(params.get('to') ?? '') - Date.parse(params.get('from') ?? '') <= 2 * 3_600_000) {
          environmentTo = params.get('to') ?? ''
        }
        return HttpResponse.json(overview.environment)
      }),
      http.get(`${origin}/api/v1/plants/:plantId/alerts`, ({ request }) => {
        const status = new URL(request.url).searchParams.get('status')
        if (status === 'open') {
          return HttpResponse.json(overview.openAlerts)
        }
        if (status === 'acknowledged') {
          return HttpResponse.json(overview.acknowledgedAlerts)
        }
        const inside = overview.timeline[0]
        const outside = overview.timeline[1]
        if (inside === undefined || outside === undefined) {
          throw new Error('timeline fixture is missing alerts')
        }
        return HttpResponse.json({
          items: [
            { ...inside, confirmed_at: new Date(Date.now() - 23 * 60 * 60 * 1000).toISOString(), fingerprint: 'within_day' },
            { ...outside, confirmed_at: new Date(Date.now() - 30 * 60 * 60 * 1000).toISOString(), fingerprint: 'before_day' },
          ],
          total: 2,
          limit: 200,
          offset: 0,
        })
      }),
    )

    renderPage(<OverviewPage />)
    await showLast24Hours()

    expect(await screen.findByText('within_day')).toBeInTheDocument()
    expect(await screen.findByText('640 W/m²')).toBeInTheDocument()
    expect(screen.queryByText('before_day')).not.toBeInTheDocument()
    expect(screen.queryByText(/Readings as of/)).not.toBeInTheDocument()
    expect(environmentTo).not.toBe('')
    expect(Math.abs(Date.parse(environmentTo) - Date.now())).toBeLessThan(15_000)
    expect(Date.parse(environmentTo)).not.toBe(Date.parse(observedAt))
  })

  it('lists the same open and acknowledged alarms the header counts, even when none were confirmed in 24 h', async () => {
    // Regression: the header said "Open alarms (4) High: 4" while the panel said
    // "No alerts in the last 24 hours", because the panel only listed recent confirmations.
    const open = overview.timeline.map((item, index) => ({
      ...item,
      id: `0000000${String(index)}-0000-4000-8000-000000000000`,
      status: 'open',
      severity: 'high',
      confirmed_at: '2026-09-01T00:00:00.000Z',
      fingerprint: `old_open_${String(index)}`,
    }))
    server.use(
      http.get(`${origin}/api/v1/plants/:plantId/alerts`, ({ request }) => {
        const status = new URL(request.url).searchParams.get('status')
        if (status === 'open') {
          return HttpResponse.json({ items: open, total: open.length, limit: 200, offset: 0 })
        }
        if (status === 'acknowledged') {
          return HttpResponse.json({ items: [], total: 0, limit: 200, offset: 0 })
        }
        return HttpResponse.json({ items: [], total: 0, limit: 200, offset: 0 })
      }),
    )

    renderPage(<OverviewPage />)

    const panel = await screen.findByRole('region', { name: 'Active alarms' })
    expect(await screen.findByText(`High: ${String(open.length)}`)).toBeInTheDocument()
    for (const alert of open) {
      expect(await within(panel).findByText(alert.fingerprint)).toBeInTheDocument()
    }
    expect(within(panel).getByRole('tab', { name: `Active (${String(open.length)})` })).toHaveAttribute('aria-selected', 'true')
    await showLast24Hours()
    expect(await within(panel).findByText('No alerts in the last 24 hours')).toBeInTheDocument()
  })

  it('renders No plant reading when plant power is null', async () => {
    reading = overview.nullReading
    renderPage(<OverviewPage />)

    expect(await screen.findByText('No plant reading')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Power' })).not.toHaveTextContent('kW')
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
        const anchor = Date.parse(overview.reading.observed_at ?? '')
        const recent = new Date(anchor - 60 * 60 * 1000).toISOString()
        const older = new Date(anchor - 2 * 60 * 60 * 1000).toISOString()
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
    await showLast24Hours()

    expect(await screen.findByText(/timeline is truncated/i)).toBeInTheDocument()
    expect(screen.getByText('older_in_window')).toBeInTheDocument()
  })

  it('renders a failed cycle status on the ingestion screen', async () => {
    renderPage(<IngestionPage />)

    expect(await screen.findByRole('cell', { name: 'failed' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'succeeded' })).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Stored 18 of 18' })).toHaveAttribute('aria-valuenow', '100')
    expect(screen.getByRole('progressbar', { name: 'Stored 0 of 0' })).toHaveAttribute('aria-valuenow', '0')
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
