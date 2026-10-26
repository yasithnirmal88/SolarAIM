import { AppShell, Burger, Button, Group, NavLink, Text, Title } from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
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
  const [opened, { toggle }] = useDisclosure(false)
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
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 240, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group>
            <Burger
              opened={opened}
              onClick={toggle}
              hiddenFrom="sm"
              size="sm"
              aria-label="Navigation menu"
            />
            <Title order={4}>SolarAIM</Title>
            <PlantSelector />
          </Group>
          <Group>
            <InstallButton />
            {username ? <Text size="sm">{username}</Text> : null}
            <Button variant="subtle" onClick={() => void handleLogout()}>
              Log out
            </Button>
          </Group>
        </Group>
      </AppShell.Header>
      <AppShell.Navbar p="sm">
        {mustChangePassword ? (
          <Text size="sm">Change your password to continue.</Text>
        ) : (
          visibleNav.map((item) => (
            <NavLink
              key={item.to}
              component={Link}
              to={item.to}
              label={item.label}
              active={isNavItemActive(pathname, item)}
              onClick={() => {
                if (opened) {
                  toggle()
                }
              }}
            />
          ))
        )}
      </AppShell.Navbar>
      <AppShell.Main>
        <OfflineBanner />
        {mustChangePassword ? <ChangePasswordPage /> : <Outlet />}
      </AppShell.Main>
    </AppShell>
  )
}
