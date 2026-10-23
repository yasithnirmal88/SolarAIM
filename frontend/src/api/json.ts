import { ApiError, api } from './client.ts'

export async function getJson<T>(path: string): Promise<T> {
  const body = await api.get<T>(path)
  if (body === null) {
    throw new ApiError(500, 'empty_response', 'Empty response')
  }
  return body
}

export async function postJson<T>(path: string, body?: unknown): Promise<T> {
  const result = await api.post<T>(path, body)
  if (result === null) {
    throw new ApiError(500, 'empty_response', 'Empty response')
  }
  return result
}

export async function patchJson<T>(path: string, body?: unknown): Promise<T> {
  const result = await api.patch<T>(path, body)
  if (result === null) {
    throw new ApiError(500, 'empty_response', 'Empty response')
  }
  return result
}

export async function putJson<T>(path: string, body: unknown): Promise<T> {
  const result = await api.put<T>(path, body)
  if (result === null) {
    throw new ApiError(500, 'empty_response', 'Empty response')
  }
  return result
}

export function apiPath(path: string, query?: Record<string, string | number | undefined>): string {
  if (query === undefined) {
    return path
  }
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined) {
      params.set(key, String(value))
    }
  }
  const text = params.toString()
  return text === '' ? path : `${path}?${text}`
}
