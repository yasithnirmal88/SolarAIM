import { notifications } from '@mantine/notifications'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { noteBrowserOffline, resetConnectivityState } from '../lib/connectivity.ts'
import {
  api,
  ApiError,
  forbiddenToastId,
  SESSION_REVOKED_MESSAGE,
  setForbiddenHandler,
  setUnauthorizedHandler,
} from './client.ts'
import { clearSession, getAccessToken, setSession } from './session.ts'

const fetchMock = vi.fn<typeof fetch>()

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('api client', () => {
  let unauthorizedCalls = 0
  let unsubscribe: () => void = () => undefined

  beforeEach(() => {
    clearSession()
    unauthorizedCalls = 0
    unsubscribe = setUnauthorizedHandler(() => {
      unauthorizedCalls += 1
    })
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    unsubscribe()
    resetConnectivityState()
    vi.unstubAllGlobals()
  })

  it('attaches the bearer token and omits cookies', async () => {
    setSession('abc', '2026-10-23T00:00:00Z')
    fetchMock.mockResolvedValue(jsonResponse(200, { ok: true }))

    await api.get('/api/v1/auth/me')

    const [url, init] = fetchMock.mock.calls[0] ?? []
    expect(url).toBe('http://127.0.0.1:8000/api/v1/auth/me')
    expect(init?.method).toBe('GET')
    expect(init?.credentials).toBe('omit')
    expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer abc')
  })

  it('sends a JSON login body without a token', async () => {
    fetchMock.mockResolvedValue(
      jsonResponse(200, {
        access_token: 'issued',
        token_type: 'bearer',
        expires_at: '2026-10-23T00:00:00Z',
      }),
    )

    await api.post('/api/v1/auth/login', { username: 'master', password: 'secret' })

    const init = fetchMock.mock.calls[0]?.[1]
    expect(init?.method).toBe('POST')
    expect(init?.credentials).toBe('omit')
    expect(init?.body).toBe(JSON.stringify({ username: 'master', password: 'secret' }))
    expect(new Headers(init?.headers).get('Content-Type')).toBe('application/json')
    expect(new Headers(init?.headers).get('Authorization')).toBeNull()
  })

  it('clears the session and sends the app to login on 401', async () => {
    setSession('abc', '2026-10-23T00:00:00Z')
    fetchMock.mockResolvedValue(
      jsonResponse(401, { error: { code: 'unauthenticated', message: 'unauthenticated' } }),
    )

    const error: unknown = await api.get('/api/v1/auth/me').catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ code: 'unauthenticated', message: 'unauthenticated' })
    expect(getAccessToken()).toBeNull()
    expect(sessionStorage.getItem('solaraim.access_token')).toBeNull()
    expect(sessionStorage.getItem('solaraim.expires_at')).toBeNull()
    expect(unauthorizedCalls).toBe(1)
  })

  it('surfaces the error envelope and keeps the session for other statuses', async () => {
    setSession('abc', '2026-10-23T00:00:00Z')
    fetchMock.mockResolvedValue(
      jsonResponse(404, {
        error: { code: 'not_found', message: 'plant missing', details: { id: 'x' } },
      }),
    )

    const error: unknown = await api.get('/api/v1/plants/x').catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      code: 'not_found',
      message: 'plant missing',
      status: 404,
    })
    expect(getAccessToken()).toBe('abc')
    expect(unauthorizedCalls).toBe(0)
  })

  it('shows a toast on 403 and keeps the session', async () => {
    setSession('abc', '2026-10-23T00:00:00Z')
    const show = vi.spyOn(notifications, 'show').mockImplementation(() => 'toast')
    fetchMock.mockResolvedValue(
      jsonResponse(403, { error: { code: 'forbidden', message: 'forbidden' } }),
    )

    const error: unknown = await api.get('/api/v1/users').catch((caught: unknown) => caught)

    expect(error).toMatchObject({ status: 403, message: 'forbidden' })
    expect(getAccessToken()).toBe('abc')
    expect(unauthorizedCalls).toBe(0)
    expect(show).toHaveBeenCalledWith({ id: forbiddenToastId('forbidden'), color: 'red', message: 'forbidden' })
    show.mockRestore()
  })

  it('keeps one 403 toast for repeated failures', async () => {
    // Regression: alerts list and alert detail stacked 3-5 "forbidden" toasts.
    setSession('abc', '2026-10-23T00:00:00Z')
    fetchMock.mockImplementation(() =>
      Promise.resolve(jsonResponse(403, { error: { code: 'forbidden', message: 'forbidden' } })),
    )
    const show = vi.spyOn(notifications, 'show').mockImplementation(() => 'toast')

    await Promise.all(
      ['/api/v1/alerts/a', '/api/v1/alerts/a/notifications', '/api/v1/plants/p/alerts'].map((path) =>
        api.get(path).catch(() => undefined),
      ),
    )

    const ids = new Set(show.mock.calls.map(([options]) => options.id))
    expect(ids).toEqual(new Set([forbiddenToastId('forbidden')]))
    show.mockRestore()
  })

  it('asks the app to re-check the account after a 403', async () => {
    setSession('abc', '2026-10-23T00:00:00Z')
    const show = vi.spyOn(notifications, 'show').mockImplementation(() => 'toast')
    let forbiddenCalls = 0
    const release = setForbiddenHandler(() => {
      forbiddenCalls += 1
    })
    fetchMock.mockResolvedValue(jsonResponse(403, { error: { code: 'forbidden', message: 'forbidden' } }))

    await api.get('/api/v1/plants').catch(() => undefined)

    expect(forbiddenCalls).toBe(1)
    expect(getAccessToken()).toBe('abc')
    release()
    show.mockRestore()
  })

  it('ends the session when /auth/me answers 403', async () => {
    // A deactivated account keeps a valid token; every route then answers 403.
    setSession('abc', '2026-10-23T00:00:00Z')
    const show = vi.spyOn(notifications, 'show').mockImplementation(() => 'toast')
    fetchMock.mockResolvedValue(jsonResponse(403, { error: { code: 'forbidden', message: 'forbidden' } }))

    const error: unknown = await api.get('/api/v1/auth/me').catch((caught: unknown) => caught)

    expect(error).toMatchObject({ status: 403 })
    expect(getAccessToken()).toBeNull()
    expect(unauthorizedCalls).toBe(1)
    expect(show).toHaveBeenCalledTimes(1)
    expect(show).toHaveBeenCalledWith({
      id: forbiddenToastId(SESSION_REVOKED_MESSAGE),
      color: 'red',
      message: SESSION_REVOKED_MESSAGE,
    })
    show.mockRestore()
  })

  it('does not toast when a password change is required', async () => {
    setSession('abc', '2026-10-23T00:00:00Z')
    const show = vi.spyOn(notifications, 'show').mockImplementation(() => 'toast')
    fetchMock.mockResolvedValue(
      jsonResponse(403, { error: { code: 'forbidden', message: 'password_change_required' } }),
    )

    const error: unknown = await api.get('/api/v1/plants').catch((caught: unknown) => caught)

    expect(error).toMatchObject({ status: 403, message: 'password_change_required' })
    expect(getAccessToken()).toBe('abc')
    expect(show).not.toHaveBeenCalled()
    show.mockRestore()
  })

  it('returns null for a 204 response', async () => {
    setSession('abc', '2026-10-23T00:00:00Z')
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }))

    await expect(api.post('/api/v1/auth/logout')).resolves.toBeNull()

    fetchMock.mockResolvedValue(new Response(null, { status: 204 }))
    await expect(api.get('/api/v1/auth/logout')).resolves.toBeNull()

    fetchMock.mockResolvedValue(new Response(null, { status: 204 }))
    await expect(api.patch('/api/v1/strings/1', { monitored: false })).resolves.toBeNull()
  })

  it('refuses a write while offline and still attempts logout', async () => {
    noteBrowserOffline()
    const error: unknown = await api.post('/api/v1/maintenance', { title: 'Inspect' }).catch((caught: unknown) => caught)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ code: 'offline', message: 'Unavailable while offline' })
    expect(fetchMock).not.toHaveBeenCalled()

    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    await expect(api.post('/api/v1/auth/logout')).rejects.toThrow(TypeError)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
