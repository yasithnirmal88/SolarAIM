import { Anchor, AppShell, Button, Group, Text, Title } from '@mantine/core'
import { useQueryClient } from '@tanstack/react-query'
import { Link, Outlet, useLocation, useNavigate } from 'react-router'
import { api } from '../api/client.ts'
import { clearSession } from '../api/session.ts'
import { flushCacheQueue } from '../lib/queryPersistence.ts'
import { ChangePasswordPage } from '../features/auth/ChangePasswordPage.tsx'
import { hasPermission } from '../features/auth/permissions.ts'
import { useCurrentUser } from '../features/auth/useCurrentUser.ts'
import { InstallButton } from './InstallButton.tsx'
import { OfflineBanner } from './OfflineBanner.tsx'
import { isNavItemActive, navItems } from './navItems.ts'
import { PlantSelector } from './PlantSelector.tsx'

export function AppLayout() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const currentUser = useCurrentUser()
  const username = currentUser.data?.username
  const mustChangePassword = currentUser.data?.must_change_password === true
  const visibleNav = navItems.filter(
    (item) => item.permission === undefined || hasPermission(currentUser.data, item.permission),
  )

  async function handleLogout(): Promise<void> {
    try {
      await api.post('/api/v1/auth/logout')
    } catch {
      // The server does not revoke the token. Drop it locally either way.
    }
    clearSession()
    await flushCacheQueue()
    queryClient.clear()
    void navigate('/login', { replace: true })
  }

  return (
    <AppShell header={{ height: 64 }} padding="md">
      <AppShell.Header style={{ background: '#0b0d10', borderBottom: 'none' }}>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap" gap="md">
          <Group gap="lg" wrap="nowrap" style={{ minWidth: 0, overflowX: 'auto' }}>
            <Title order={4} c="white" style={{ flex: '0 0 auto' }}>
              SolarAIM
            </Title>
            {mustChangePassword ? null : (
              <Group gap="md" wrap="nowrap">
                {visibleNav.map((item) => {
                  const active = isNavItemActive(pathname, item)
                  return (
                    <Anchor
                      key={item.to}
                      component={Link}
                      to={item.to}
                      underline="never"
                      c={active ? 'white' : 'gray.5'}
                      fw={active ? 700 : 500}
                      size="sm"
                      style={{
                        flex: '0 0 auto',
                        borderBottom: active ? '2px solid #4dabf7' : '2px solid transparent',
                        paddingBottom: 2,
                      }}
                    >
                      {item.label}
                    </Anchor>
                  )
                })}
              </Group>
            )}
          </Group>
          <Group gap="sm" wrap="nowrap" style={{ flex: '0 0 auto' }}>
            <PlantSelector />
            <InstallButton />
            {username ? (
              <Text size="sm" c="white">
                {username}
              </Text>
            ) : null}
            <Button variant="subtle" c="white" onClick={() => void handleLogout()}>
              Log out
            </Button>
          </Group>
        </Group>
      </AppShell.Header>
      <AppShell.Main style={{ background: '#f4f6f8' }}>
        <OfflineBanner />
        {mustChangePassword ? <ChangePasswordPage /> : <Outlet />}
      </AppShell.Main>
    </AppShell>
  )
}
