import { getAccessToken } from '../../api/session.ts'
import { useCurrentUser } from './useCurrentUser.ts'

const signedInPermissions = [
  'acknowledge_alerts',
  'resolve_alerts',
  'manage_maintenance',
  'toggle_monitored',
  'edit_configuration',
  'run_operations',
] as const

export type Permission = (typeof signedInPermissions)[number]

/** Phase 10 replaces this check. Settings edits stay limited to the master username. */
export function canEditConfiguration(user: { username: string } | null | undefined): boolean {
  return user?.username === 'master'
}

/** Phase 10 replaces the body. Until then every signed-in user may call every write route. */
export function useCan(permission: Permission): boolean {
  const currentUser = useCurrentUser()
  const signedIn = currentUser.data != null || getAccessToken() !== null
  return signedIn && signedInPermissions.includes(permission)
}
