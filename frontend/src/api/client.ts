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
    if (response.status === 403 && error.message !== 'password_change_required') {
      notifications.show({ color: 'red', message: error.message })
    }
    throw error
  }

  return (await response.json()) as T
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
