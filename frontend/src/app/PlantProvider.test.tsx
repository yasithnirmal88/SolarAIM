import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'
import { clearSession, setSession } from '../api/session.ts'
import { PlantProvider } from './PlantProvider.tsx'
import { clearStoredPlantId } from './plantStorage.ts'
import { useSelectedPlant } from './selectedPlant.ts'

const origin = 'http://127.0.0.1:8000'
const plantRequests: string[] = []

const server = setupServer(
  http.get(`${origin}/api/v1/plants`, ({ request }) => {
    plantRequests.push(request.headers.get('authorization') ?? '')
    return HttpResponse.json([
      {
        id: '11111111-1111-4111-8111-111111111111',
        code: 'CMB',
        name: 'Colombo Rooftop',
        timezone: 'Asia/Colombo',
        active: true,
        source_key: 'mock',
      },
    ])
  }),
)

function PlantName() {
  const { plant } = useSelectedPlant()
  return <p>{plant?.name ?? 'No plant'}</p>
}

function renderProvider() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <PlantProvider>
        <PlantName />
      </PlantProvider>
    </QueryClientProvider>,
  )
}

describe('plant provider', () => {
  beforeAll(() => {
    server.listen({ onUnhandledRequest: 'error' })
  })

  afterEach(() => {
    plantRequests.length = 0
    server.resetHandlers()
    clearSession()
    clearStoredPlantId()
  })

  afterAll(() => {
    server.close()
  })

  it('waits for a session before asking for plants', async () => {
    // Regression: the login page logged a 401 for GET /api/v1/plants before sign-in.
    renderProvider()
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(plantRequests).toEqual([])
    expect(screen.getByText('No plant')).toBeInTheDocument()

    act(() => {
      setSession('token', '2099-01-01T00:00:00Z')
    })

    expect(await screen.findByText('Colombo Rooftop')).toBeInTheDocument()
    expect(plantRequests).toEqual(['Bearer token'])
  })
})
