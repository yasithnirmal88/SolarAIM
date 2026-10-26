import { notifications } from '@mantine/notifications'
import { ApiError } from '../api/client.ts'

export function apiErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError && error.message !== '') {
    return error.message
  }
  if (error instanceof Error && error.message !== '') {
    return error.message
  }
  return fallback
}

/** 403 is toasted by the API client. Other failures still toast here. */
export function showApiError(error: unknown, fallback: string): void {
  if (error instanceof ApiError && error.status === 403) {
    return
  }
  notifications.show({ color: 'red', message: apiErrorMessage(error, fallback) })
}
