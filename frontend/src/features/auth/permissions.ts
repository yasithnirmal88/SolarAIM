import { useCurrentUser } from './useCurrentUser.ts'

const permissionNames = [
  'view',
  'acknowledge_alerts',
  'resolve_alerts',
  'manage_maintenance',
  'toggle_monitored',
  'edit_configuration',
  'run_operations',
  'manage_users',
] as const

export type Permission = (typeof permissionNames)[number]

type PermissionSource = { permissions?: readonly string[] } | null | undefined

export function hasPermission(user: PermissionSource, permission: string): boolean {
  return user?.permissions?.includes(permission) === true
}

export function canEditConfiguration(user: PermissionSource): boolean {
  return hasPermission(user, 'edit_configuration')
}

export function useCan(permission: Permission): boolean {
  const currentUser = useCurrentUser()
  return hasPermission(currentUser.data, permission)
}
