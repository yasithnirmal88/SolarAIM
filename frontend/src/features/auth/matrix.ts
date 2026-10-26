/** Matches the backend matrix. The API list on `/auth/me` is what the UI checks. */

export const rolePermissions = {
  Administrator: [
    'view',
    'acknowledge_alerts',
    'resolve_alerts',
    'manage_maintenance',
    'toggle_monitored',
    'edit_configuration',
    'run_operations',
    'manage_users',
  ],
  Operator: [
    'view',
    'acknowledge_alerts',
    'resolve_alerts',
    'manage_maintenance',
    'toggle_monitored',
  ],
  Viewer: ['view'],
} as const

export type RoleName = keyof typeof rolePermissions
