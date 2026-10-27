import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { configure, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { MemoryRouter } from 'react-router'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'
import { clearSession, setSession } from '../../api/session.ts'
import { PlantProvider } from '../../app/PlantProvider.tsx'
import { clearStoredPlantId } from '../../app/plantStorage.ts'
import { theme } from '../../app/theme.ts'
import type { PerformanceReport } from './performance.ts'
import { performanceFixture } from './fixtures.ts'
import { PerformanceCard } from './PerformanceCard.tsx'
import { ReportsPage } from './ReportsPage.tsx'

configure({ asyncUtilTimeout: 5_000 })

const origin = 'http://127.0.0.1:8000'
const plant = {
  id: '11111111-1111-4111-8111-111111111111',
  code: 'CMB',
  name: 'Colombo Rooftop',
  timezone: 'Asia/Colombo',
  active: true,
  source_key: 'mock',
}

let report: PerformanceReport = performanceFixture()
const requested: string[] = []

const server = setupServer(
  http.get(`${origin}/api/v1/plants`, () => HttpResponse.json([plant])),
  http.get(`${origin}/api/v1/plants/:plantId/performance`, ({ request }) => {
    requested.push(new URL(request.url).search)
    return HttpResponse.json(report)
  }),
  http.get(`${origin}/api/v1/plants/:plantId/performance/report.csv`, ({ request }) => {
    requested.push(`csv${new URL(request.url).search}`)
    return new HttpResponse('date,scope\n', { headers: { 'Content-Type': 'text/csv' } })
  }),
)

function renderUi(ui: React.ReactNode, path = '/reports') {
  setSession('token', '2099-01-01T00:00:00Z')
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } } })
  return render(
    <QueryClientProvider client={client}>
      <PlantProvider>
        <MantineProvider theme={theme}>
          <Notifications />
          <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
        </MantineProvider>
      </PlantProvider>
    </QueryClientProvider>,
  )
}

describe('performance reports', () => {
  beforeAll(() => {
    server.listen({ onUnhandledRequest: 'error' })
  })

  afterEach(() => {
    report = performanceFixture()
    requested.length = 0
    server.resetHandlers()
    clearSession()
    clearStoredPlantId()
  })

  afterAll(() => {
    server.close()
  })

  it('shows dashes and Settings hints when tariff and capacity are unset', async () => {
    renderUi(<ReportsPage />, '/reports?week=2026-10-21')

    const daily = await screen.findByRole('region', { name: 'Daily performance' })
    expect(requested[0]).toBe('?from=2026-10-19&to=2026-10-26')
    expect(screen.getByRole('link', { name: 'set tariff in Settings' })).toHaveAttribute('href', '/settings#settings-economics')
    expect(screen.getByRole('link', { name: 'set capacity in Settings' })).toBeInTheDocument()
    const rows = within(daily).getAllByRole('row')
    const first = within(rows[1]).getAllByRole('cell').map((cell) => cell.textContent)
    expect(first).toEqual(['2026-10-19', '4,000.0', '5.00', '—', '900.0', '12.50', '—', '1', 'Set DC capacity in Settings'])
    const second = within(rows[2]).getAllByRole('cell').map((cell) => cell.textContent)
    expect(second[5]).toBe('—')
    expect(second[8]).toContain('Expected value cannot be computed (no baseline)')
    const strings = screen.getByRole('region', { name: 'Strings with lost energy' })
    expect(within(strings).getByRole('link', { name: 'pv-07' })).toHaveAttribute('href', '/strings/s-low')
  })

  it('shows PR and LKR once both are set', async () => {
    report = performanceFixture({ tariff_lkr_per_kwh: 40, dc_capacity_kwp: 1000 })
    renderUi(<ReportsPage />, '/reports?week=2026-10-19')

    const figures = await screen.findByLabelText('Week figures')
    expect(within(figures).getByText('78.9 %')).toBeInTheDocument()
    expect(within(figures).getByText('kWh · LKR 500')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'set tariff in Settings' })).not.toBeInTheDocument()
  })

  it('moves a week back and downloads the CSV for that week', async () => {
    const created: string[] = []
    URL.createObjectURL = () => {
      created.push('blob')
      return 'blob:report'
    }
    URL.revokeObjectURL = () => undefined
    renderUi(<ReportsPage />, '/reports?week=2026-10-19')
    await screen.findByRole('region', { name: 'Daily performance' })

    fireEvent.click(screen.getByRole('button', { name: 'Previous week' }))
    await waitFor(() => expect(requested).toContain('?from=2026-10-12&to=2026-10-19'))
    fireEvent.click(screen.getByRole('button', { name: 'Download CSV' }))
    await waitFor(() => expect(requested).toContain('csv?from=2026-10-12&to=2026-10-19'))
    await waitFor(() => expect(created).toEqual(['blob']))
  })

  it('summarises the last seven days on the Overview card', async () => {
    renderUi(<PerformanceCard plantId={plant.id} timeZone="Asia/Colombo" />, '/')

    const card = await screen.findByRole('region', { name: 'Performance' })
    await within(card).findByText('2026-10-19')
    expect(within(card).getByRole('link', { name: 'set tariff in Settings' })).toBeInTheDocument()
    expect(within(card).getByRole('link', { name: 'Reports' })).toHaveAttribute('href', '/reports')
    expect(within(card).getAllByRole('columnheader').map((cell) => cell.textContent)).toEqual([
      'Date',
      'Yield kWh',
      'PR',
      'Lost kWh',
      'Lost LKR',
      'Low strings',
    ])
  })
})
