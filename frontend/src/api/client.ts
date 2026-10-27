import { notifications } from '@mantine/notifications'
import { isOffline, noteFetchFailure, noteNetworkSuccess } from '../lib/connectivity.ts'
import { clearSession, getAccessToken } from './session.ts'

const DEFAULT_API_ORIGIN = 'http://127.0.0.1:8000'

export class ApiError extends Error {
  readonly code: string
  readonly status: number
  readonly details: unknown

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.details = details
  }
}

interface ErrorBody {
  error?: {
    code?: unknown
    message?: unknown
    details?: unknown
  }
}

type Method = 'GET' | 'POST' | 'PATCH' | 'PUT'

let unauthorizedHandler: (() => void) | null = null
let forbiddenHandler: (() => void) | null = null

const CURRENT_USER_PATH = '/api/v1/auth/me'
const PASSWORD_CHANGE_REQUIRED = 'password_change_required'

/** Shown once when /auth/me itself is refused: the session can do nothing. */
export const SESSION_REVOKED_MESSAGE =
  'Your account is inactive or has no role. Sign in again or ask an administrator.'

/** Called after a 403 on any route other than /auth/me. */
export function setForbiddenHandler(handler: () => void): () => void {
  forbiddenHandler = handler
  return () => {
    if (forbiddenHandler === handler) {
      forbiddenHandler = null
    }
  }
}

/**
 * One toast per distinct 403 message. Mantine keeps a single notification
 * per id, so polling, retries, and parallel queries cannot stack copies.
 */
export function forbiddenToastId(message: string): string {
  return `api-403:${message}`
}

function pathOnly(path: string): string {
  const query = path.indexOf('?')
  return query === -1 ? path : path.slice(0, query)
}

function handleForbidden(path: string, error: ApiError): void {
  if (error.message === PASSWORD_CHANGE_REQUIRED) {
    return
  }
  if (pathOnly(path) === CURRENT_USER_PATH) {
    notifications.show({
      id: forbiddenToastId(SESSION_REVOKED_MESSAGE),
      color: 'red',
      message: SESSION_REVOKED_MESSAGE,
    })
    clearSession()
    sendToLogin()
    return
  }
  notifications.show({ id: forbiddenToastId(error.message), color: 'red', message: error.message })
  if (forbiddenHandler !== null) {
    forbiddenHandler()
  }
}

export function setUnauthorizedHandler(handler: () => void): () => void {
  unauthorizedHandler = handler
  return () => {
    if (unauthorizedHandler === handler) {
      unauthorizedHandler = null
    }
  }
}

function apiOrigin(): string {
  const configured = import.meta.env.VITE_API_BASE_URL
  if (configured === undefined || configured.trim() === '') {
    return DEFAULT_API_ORIGIN
  }
  return configured.replace(/\/$/, '')
}

function sendToLogin(): void {
  if (unauthorizedHandler !== null) {
    unauthorizedHandler()
    return
  }
  if (window.location.pathname === '/login') {
    return
  }
  window.location.assign('/login')
}

async function readApiError(response: Response): Promise<ApiError> {
  let code = 'http_error'
  let message = 'request failed'
  let details: unknown
  const text = await response.text()
  if (text !== '') {
    try {
      const body = JSON.parse(text) as ErrorBody
      if (typeof body.error?.code === 'string' && body.error.code !== '') {
        code = body.error.code
      }
      if (typeof body.error?.message === 'string' && body.error.message !== '') {
        message = body.error.message
      }
      details = body.error?.details
    } catch {
      message = text
    }
  }
  return new ApiError(response.status, code, message, details)
}

async function request<T>(method: Method, path: string, body?: unknown): Promise<T | null> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
  }
  const token = getAccessToken()
  if (token !== null && token !== '') {
    headers.Authorization = `Bearer ${token}`
  }
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
  }
  if (
    method !== 'GET' &&
    isOffline() &&
    path !== '/api/v1/auth/login' &&
    path !== '/api/v1/auth/logout'
  ) {
    throw new ApiError(0, 'offline', 'Unavailable while offline')
  }

  let response: Response
  try {
    response = await fetch(`${apiOrigin()}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: 'omit',
    })
  } catch (error) {
    if (error instanceof TypeError) {
      noteFetchFailure()
    }
    throw error
  }
  noteNetworkSuccess()

  if (response.status === 204) {
    return null
  }

  if (!response.ok) {
    const error = await readApiError(response)
    if (response.status === 401) {
      clearSession()
      sendToLogin()
    }
    if (response.status === 403) {
      handleForbidden(path, error)
    }
    throw error
  }

  return (await response.json()) as T
}

/** GET a file (CSV, PDF) with the session token and return it as a Blob. */
export async function getBlob(path: string): Promise<Blob> {
  const headers: Record<string, string> = {}
  const token = getAccessToken()
  if (token !== null && token !== '') {
    headers.Authorization = `Bearer ${token}`
  }
  let response: Response
  try {
    response = await fetch(`${apiOrigin()}${path}`, { method: 'GET', headers, credentials: 'omit' })
  } catch (error) {
    if (error instanceof TypeError) {
      noteFetchFailure()
    }
    throw error
  }
  noteNetworkSuccess()
  if (!response.ok) {
    const error = await readApiError(response)
    if (response.status === 401) {
      clearSession()
      sendToLogin()
    }
    if (response.status === 403) {
      handleForbidden(path, error)
    }
    throw error
  }
  return response.blob()
}

export const api = {
  get<T>(path: string): Promise<T | null> {
    return request<T>('GET', path)
  },
  post<T>(path: string, body?: unknown): Promise<T | null> {
    return request<T>('POST', path, body)
  },
  patch<T>(path: string, body?: unknown): Promise<T | null> {
    return request<T>('PATCH', path, body)
  },
  put<T>(path: string, body?: unknown): Promise<T | null> {
    return request<T>('PUT', path, body)
  },
}
