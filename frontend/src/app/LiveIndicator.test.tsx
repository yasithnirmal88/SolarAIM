import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearSession, setSession } from '../api/session.ts'
import { LiveIndicator } from './LiveIndicator.tsx'

const plantId = '11111111-1111-4111-8111-111111111111'
const start = Date.parse('2026-10-27T14:00:12.000Z')
let finishedAt = '2026-10-27T14:00:00.000Z'

function cyclesPage() {
  return {
    items: [
      {
        id: 'c1',
        source_key: 'mock',
        window_start: '2026-10-27T13:50:00Z',
        window_end: '2026-10-27T14:00:00Z',
        started_at: '2026-10-27T13:59:58Z',
        finished_at: finishedAt,
        status: 'succeeded',
        readings_received: 1,
        readings_stored: 1,
        readings_rejected: 0,
        error_summary: null,
      },
    ],
    total: 1,
    limit: 5,
    offset: 0,
  }
}

function url(input: RequestInfo | URL): string {
  return typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url
}

function renderIndicator(offline = false) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <LiveIndicator plantId={plantId} offline={offline} timeZone="Asia/Colombo" />
    </QueryClientProvider>,
  )
  return client
}

describe('LiveIndicator', () => {
  beforeEach(() => {
    finishedAt = '2026-10-27T14:00:00.000Z'
    setSession('token', '2099-01-01T00:00:00Z')
    vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
    vi.setSystemTime(start)
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const target = url(input)
        if (target.includes('/cycles')) {
          expect(target).toContain('status=succeeded')
          return Response.json(cyclesPage())
        }
        if (target.includes('/configuration/ingestion')) {
          return Response.json({ category: 'ingestion', items: [{ key: 'cycle_interval_minutes', value: 10 }] })
        }
        return Response.json({}, { status: 404 })
      }),
    )
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
    clearSession()
  })

  it('counts up every second from the last successful cycle and resets on new data', async () => {
    const client = renderIndicator()
    expect(await screen.findByText('Live · updated 12 s ago')).toBeInTheDocument()
    act(() => {
      vi.advanceTimersByTime(1000)
    })
    expect(screen.getByText('Live · updated 13 s ago')).toBeInTheDocument()

    finishedAt = new Date(Date.now() - 2000).toISOString()
    await act(async () => {
      await client.invalidateQueries()
    })
    expect(await screen.findByText('Live · updated 2 s ago')).toBeInTheDocument()
    expect(screen.getByLabelText(/^Data freshness/)).toHaveAttribute('data-state', 'live')
  })

  it('turns stale after twice the ingestion interval', async () => {
    renderIndicator()
    expect(await screen.findByText('Live · updated 12 s ago')).toBeInTheDocument()
    await act(async () => {
      vi.advanceTimersByTime(20 * 60_000)
      await Promise.resolve()
    })
    expect(screen.getByText('Stale · last data 20 min ago')).toBeInTheDocument()
    expect(screen.getByLabelText(/^Data freshness/)).toHaveAttribute('data-state', 'stale')
  })

  it('shows the offline state when the browser is offline', async () => {
    renderIndicator(true)
    expect(await screen.findByText('Offline')).toBeInTheDocument()
  })
})
