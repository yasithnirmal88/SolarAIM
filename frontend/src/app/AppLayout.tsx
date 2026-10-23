import { AppShell, Burger, Button, Group, NavLink, Text, Title } from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import { useQueryClient } from '@tanstack/react-query'
import { Link, Outlet, useLocation, useNavigate } from 'react-router'
import { api } from '../api/client.ts'
import { clearSession } from '../api/session.ts'
import { useCurrentUser } from '../features/auth/useCurrentUser.ts'
import { InstallButton } from './InstallButton.tsx'
import { isNavItemActive, navItems } from './navItems.ts'
import { PlantSelector } from './PlantSelector.tsx'

export function AppLayout() {
  const [opened, { toggle }] = useDisclosure(false)
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const currentUser = useCurrentUser()
  const username = currentUser.data?.username

  async function handleLogout(): Promise<void> {
    try {
      await api.post('/api/v1/auth/logout')
    } catch {
      // The server does not revoke the token. Drop it locally either way.
    }
    clearSession()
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
        {navItems.map((item) => (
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
        ))}
      </AppShell.Navbar>
      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  )
}
