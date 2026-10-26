import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { http, HttpResponse, delay } from 'msw'
import { setupServer } from 'msw/node'
import { type ReactNode } from 'react'
import { MemoryRouter } from 'react-router'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'
import { clearSession, setSession } from '../../api/session.ts'
import { theme } from '../../app/theme.ts'
import { AssetMappingsPage } from './AssetMappingsPage.tsx'

const origin = 'http://127.0.0.1:8000'
const plantId = '11111111-1111-4111-8111-111111111111'
const stringId = '55555555-5555-4555-8555-555555555551'
const mappingId = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'

const user = {
  id: '00000000-0000-4000-8000-000000000001',
  username: 'master',
  email: null,
  active: true,
}

const confirmedRow = {
  id: mappingId,
  asset_type: 'plant' as const,
  asset_id: plantId,
  source_key: 'northbound',
  source_asset_id: 'NB-PLANT-1',
  confirmed_at: '2026-10-22T06:00:00Z',
}

const proposedRow = {
  asset_type: 'string' as const,
  asset_id: stringId,
  source_key: 'northbound',
  source_asset_id: 'NB-STRING-07',
  code: 'mdb1-inverter-01-pv07',
}

const seen: { method: string; path: string; body: unknown }[] = []

let listResponse = {
  confirmed: [confirmedRow],
  proposed: [proposedRow],
}

const server = setupServer(
  http.get(`${origin}/api/v1/auth/me`, () => HttpResponse.json(user)),
  http.get(`${origin}/api/v1/operations/asset-mappings`, () => HttpResponse.json(listResponse)),
  http.post(`${origin}/api/v1/operations/asset-mappings`, async ({ request }) => {
    const body = (await request.json()) as typeof proposedRow
    seen.push({
      method: request.method,
      path: new URL(request.url).pathname,
      body,
    })
    return HttpResponse.json({
      id: 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
      asset_type: body.asset_type,
      asset_id: body.asset_id,
      source_key: body.source_key,
      source_asset_id: body.source_asset_id,
      confirmed_at: '2026-10-23T12:00:00Z',
    })
  }),
)

function renderPage() {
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
          <MemoryRouter initialEntries={['/asset-mappings']}>{children}</MemoryRouter>
        </MantineProvider>
      </QueryClientProvider>
    )
  }
  return render(<AssetMappingsPage />, { wrapper: Wrapper })
}

describe('asset mappings', () => {
  beforeAll(() => {
    server.listen({ onUnhandledRequest: 'error' })
  })

  afterEach(() => {
    seen.length = 0
    listResponse = {
      confirmed: [confirmedRow],
      proposed: [proposedRow],
    }
    server.resetHandlers()
    clearSession()
  })

  afterAll(() => {
    server.close()
  })

  it('lists confirmed and proposed mappings', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    renderPage()

    expect(await screen.findByRole('heading', { name: 'Asset mappings' })).toBeInTheDocument()
    expect(await screen.findByText('NB-PLANT-1')).toBeInTheDocument()
    expect(screen.getByText('mdb1-inverter-01-pv07')).toBeInTheDocument()
    expect(screen.getByText('NB-STRING-07')).toBeInTheDocument()
  })

  it('confirms a proposal after the server responds', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    let getCount = 0
    server.use(
      http.get(`${origin}/api/v1/operations/asset-mappings`, () => {
        getCount += 1
        if (getCount === 1) {
          return HttpResponse.json({ confirmed: [confirmedRow], proposed: [proposedRow] })
        }
        return HttpResponse.json({
          confirmed: [
            confirmedRow,
            {
              id: 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
              asset_type: proposedRow.asset_type,
              asset_id: proposedRow.asset_id,
              source_key: proposedRow.source_key,
              source_asset_id: proposedRow.source_asset_id,
              confirmed_at: '2026-10-23T12:00:00Z',
            },
          ],
          proposed: [],
        })
      }),
      http.post(`${origin}/api/v1/operations/asset-mappings`, async ({ request }) => {
        await delay(150)
        const body = (await request.json()) as typeof proposedRow
        seen.push({
          method: request.method,
          path: new URL(request.url).pathname,
          body,
        })
        return HttpResponse.json({
          id: 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
          asset_type: body.asset_type,
          asset_id: body.asset_id,
          source_key: body.source_key,
          source_asset_id: body.source_asset_id,
          confirmed_at: '2026-10-23T12:00:00Z',
        })
      }),
    )

    renderPage()
    const button = await screen.findByRole('button', { name: `Confirm ${proposedRow.code}` })
    fireEvent.click(button)

    await waitFor(() => {
      expect(button).toHaveAttribute('data-loading', 'true')
    })

    await waitFor(() => {
      expect(seen).toContainEqual({
        method: 'POST',
        path: '/api/v1/operations/asset-mappings',
        body: {
          asset_type: proposedRow.asset_type,
          asset_id: proposedRow.asset_id,
          source_key: proposedRow.source_key,
          source_asset_id: proposedRow.source_asset_id,
        },
      })
    })

    await waitFor(() => {
      expect(screen.getByText('No proposed mappings')).toBeInTheDocument()
    })
    expect(getCount).toBeGreaterThanOrEqual(2)
  })

  it('shows the API message when confirm fails', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    server.use(
      http.post(`${origin}/api/v1/operations/asset-mappings`, async ({ request }) => {
        await request.json()
        return HttpResponse.json(
          { error: { code: 'conflict', message: 'That source id is already mapped' } },
          { status: 409 },
        )
      }),
    )

    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: `Confirm ${proposedRow.code}` }))

    expect(await screen.findByText('That source id is already mapped')).toBeInTheDocument()
    expect(screen.getByText('NB-STRING-07')).toBeInTheDocument()
  })
})
