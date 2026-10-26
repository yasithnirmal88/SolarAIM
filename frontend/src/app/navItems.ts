export interface NavItem {
  readonly to: string
  readonly label: string
  readonly end?: boolean
}

export const navItems: readonly NavItem[] = [
  { to: '/', label: 'Overview', end: true },
  { to: '/inverters', label: 'Heatmap' },
  { to: '/flags', label: 'Flags' },
  { to: '/alerts', label: 'Alerts' },
  { to: '/maintenance', label: 'Maintenance' },
  { to: '/settings', label: 'Settings' },
  { to: '/ingestion', label: 'Ingestion' },
  { to: '/asset-mappings', label: 'Asset mappings' },
]

export function isNavItemActive(pathname: string, item: NavItem): boolean {
  if (item.end === true) {
    return pathname === item.to
  }
  return pathname === item.to || pathname.startsWith(`${item.to}/`)
}
