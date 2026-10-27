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
import { UsersPage } from './UsersPage.tsx'

const origin = 'http://127.0.0.1:8000'

const existing = {
  id: '00000000-0000-4000-8000-000000000001',
  username: 'master',
  email: null as string | null,
  active: true,
  role: 'Administrator',
  must_change_password: false,
  receive_alert_emails: false,
}

const created: unknown[] = []
const patches: unknown[] = []
const resets: unknown[] = []
let users = [existing]

const server = setupServer(
  http.get(`${origin}/api/v1/auth/me`, () =>
    HttpResponse.json(signedInAccount('Administrator', 'master')),
  ),
  http.get(`${origin}/api/v1/users`, () => HttpResponse.json(users)),
  http.post(`${origin}/api/v1/users`, async ({ request }) => {
    const body = await request.json()
    created.push(body)
    const row = {
      id: '00000000-0000-4000-8000-000000000002',
      username: 'viewer-1',
      email: 'viewer@example.com',
      active: true,
      role: 'Viewer',
      must_change_password: true,
      receive_alert_emails: true,
    }
    users = [...users, row]
    return HttpResponse.json(row, { status: 201 })
  }),
  http.patch(`${origin}/api/v1/users/:userId`, async ({ request }) => {
    const body = await request.json()
    patches.push(body)
    return HttpResponse.json({ ...existing, ...(typeof body === 'object' && body !== null ? body : {}) })
  }),
  http.post(`${origin}/api/v1/users/:userId/reset-password`, async ({ request }) => {
    resets.push(await request.json())
    return new HttpResponse(null, { status: 204 })
  }),
)

function renderUsers() {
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
  return render(<UsersPage />, { wrapper: Wrapper })
}

describe('users screen', () => {
  beforeAll(() => {
    server.listen({ onUnhandledRequest: 'error' })
  })

  afterEach(() => {
    users = [existing]
    created.length = 0
    patches.length = 0
    resets.length = 0
    server.resetHandlers()
    clearSession()
  })

  afterAll(() => {
    server.close()
  })

  it('creates a user and records a role change and a password reset', async () => {
    setSession('token', '2026-10-23T00:00:00Z')
    renderUsers()

    expect(await screen.findByRole('cell', { name: 'master' })).toBeInTheDocument()
    expect(screen.getByText(/token already issued keeps its previous role/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'New user' }))
    fireEvent.change(await screen.findByRole('textbox', { name: 'Username' }), {
      target: { value: 'viewer-1' },
    })
    const createForm = screen.getByRole('form', { name: 'Create user' })
    fireEvent.change(within(createForm).getByLabelText(/Temporary password/), {
      target: { value: 'temporary-secret' },
    })
    fireEvent.change(screen.getByRole('textbox', { name: 'Email' }), {
      target: { value: 'viewer@example.com' },
    })
    fireEvent.click(screen.getByRole('checkbox', { name: 'Receive alert emails' }))
    fireEvent.click(screen.getByRole('button', { name: 'Create user' }))

    await waitFor(() => {
      expect(created).toEqual([
        {
          username: 'viewer-1',
          password: 'temporary-secret',
          email: 'viewer@example.com',
          role: 'Viewer',
          receive_alert_emails: true,
        },
      ])
    })

    fireEvent.change(await screen.findByRole('combobox', { name: 'viewer-1 role' }), {
      target: { value: 'Operator' },
    })
    await waitFor(() => {
      expect(patches).toContainEqual({ role: 'Operator' })
    })

    fireEvent.click(screen.getByRole('button', { name: 'Edit master' }))
    const resetForm = await screen.findByRole('form', { name: 'Reset password for master' })
    fireEvent.change(within(resetForm).getByLabelText('master temporary password'), {
      target: { value: 'reset-secret' },
    })
    fireEvent.click(within(resetForm).getByRole('button', { name: 'Reset password' }))
    await waitFor(() => {
      expect(resets).toEqual([{ password: 'reset-secret' }])
    })
  })

  it('does not let the signed-in administrator deactivate or demote themselves', async () => {
    // Regression: master switched off its own Active switch (next to Alert emails); every
    // request then answered 403 and the alerts pages stacked "forbidden" toasts.
    users = [
      existing,
      {
        id: '00000000-0000-4000-8000-000000000003',
        username: 'operator-1',
        email: 'op@example.com',
        active: true,
        role: 'Operator',
        must_change_password: false,
        receive_alert_emails: false,
      },
    ]
    setSession('token', '2026-10-23T00:00:00Z')
    renderUsers()

    expect(await screen.findByRole('cell', { name: 'operator-1' })).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByRole('switch', { name: 'master active' })).toBeDisabled()
    })
    expect(screen.getByRole('combobox', { name: 'master role' })).toBeDisabled()
    expect(screen.getByRole('switch', { name: 'master alert emails' })).toBeEnabled()
    expect(screen.getByRole('switch', { name: 'operator-1 active' })).toBeEnabled()
    expect(screen.getByRole('combobox', { name: 'operator-1 role' })).toBeEnabled()
    expect(screen.getByText(/cannot deactivate your own account/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('switch', { name: 'master alert emails' }))
    await waitFor(() => {
      expect(patches).toEqual([{ receive_alert_emails: true }])
    })
  })
})
