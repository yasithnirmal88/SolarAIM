import type { Permission } from '../features/auth/permissions.ts'

export interface NavItem {
  readonly to: string
  readonly label: string
  readonly end?: boolean
  readonly permission?: Permission
}

export const navItems: readonly NavItem[] = [
  { to: '/', label: 'Overview', end: true },
  { to: '/inverters', label: 'Heatmap' },
  { to: '/flags', label: 'Flags' },
  { to: '/alerts', label: 'Alerts' },
  { to: '/maintenance', label: 'Maintenance' },
  { to: '/settings', label: 'Settings' },
  { to: '/ingestion', label: 'Ingestion' },
  { to: '/asset-mappings', label: 'Asset mappings', permission: 'run_operations' },
  { to: '/users', label: 'Users', permission: 'manage_users' },
]

export function isNavItemActive(pathname: string, item: NavItem): boolean {
  if (item.end === true) {
    return pathname === item.to
  }
  return pathname === item.to || pathname.startsWith(`${item.to}/`)
}
