import { ApiError } from '../../api/client.ts'
import { apiErrorMessage } from '../../lib/apiError.ts'

/** Alert detail error state. A 403 or 404 is final; the page stops loading. */
export function alertLoadErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) {
    return 'You do not have permission to view this alert.'
  }
  if (error instanceof ApiError && error.status === 404) {
    return 'This alert does not exist.'
  }
  return apiErrorMessage(error, 'Could not load the alert')
}
