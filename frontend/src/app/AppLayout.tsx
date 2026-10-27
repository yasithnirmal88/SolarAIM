import { useComputedColorScheme, useMantineColorScheme } from '@mantine/core'
import { useEffect, useState } from 'react'
import { PageTitleSlotContext } from '../components/PageTitle.tsx'
import { CommandPalette } from './CommandPalette.tsx'
import { ContextStatus } from './ContextStatus.tsx'
import { Link, Outlet, useLocation, useNavigate } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client.ts'
import { clearSession } from '../api/session.ts'
import { flushCacheQueue } from '../lib/queryPersistence.ts'
import { ChangePasswordPage } from '../features/auth/ChangePasswordPage.tsx'
import { hasPermission } from '../features/auth/permissions.ts'
import { useCurrentUser } from '../features/auth/useCurrentUser.ts'
import { ChevronIcon, GlobeIcon, HelpIcon, SearchIcon, SolarLogo, UserIcon } from './icons.tsx'
import { InstallButton } from './InstallButton.tsx'
import { OfflineBanner } from './OfflineBanner.tsx'
import { isNavItemActive, primaryNavItems, systemNavItems, type NavItem } from './navItems.ts'
import { PlantSelector } from './PlantSelector.tsx'

type MenuId = 'system' | 'account' | 'language' | 'help'

export function AppLayout() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const currentUser = useCurrentUser()
  const username = currentUser.data?.username
  const mustChangePassword = currentUser.data?.must_change_password === true
  const [titleSlot, setTitleSlot] = useState<HTMLElement | null>(null)
  const [menuState, setMenuState] = useState<{ menu: MenuId | null; path: string }>({
    menu: null,
    path: pathname,
  })
  const menu = menuState.path === pathname ? menuState.menu : null
  function setMenu(next: MenuId | null) {
    setMenuState({ menu: next, path: pathname })
  }
  function canSee(item: NavItem): boolean {
    return item.permission === undefined || hasPermission(currentUser.data, item.permission)
  }
  const visiblePrimary = primaryNavItems.filter(canSee)
  const visibleSystem = systemNavItems.filter(canSee)
  const systemActive = visibleSystem.some((item) => isNavItemActive(pathname, item))

  useEffect(() => {
    if (menu === null) {
      return
    }
    function closeMenu() {
      setMenuState({ menu: null, path: pathname })
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        closeMenu()
      }
    }
    function onPointer(event: MouseEvent) {
      const target = event.target
      if (!(target instanceof Element)) {
        return
      }
      if (target.closest('.aim-menu') !== null) {
        return
      }
      closeMenu()
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('mousedown', onPointer)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('mousedown', onPointer)
    }
  }, [menu, pathname])

  const [paletteOpen, setPaletteOpen] = useState(false)
  useEffect(() => {
    if (mustChangePassword) {
      return
    }
    function onKey(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setMenuState({ menu: null, path: pathname })
        setPaletteOpen((current) => !current)
      }
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
    }
  }, [mustChangePassword, pathname])

  function toggle(next: MenuId) {
    setMenu(menu === next ? null : next)
  }

  const { setColorScheme } = useMantineColorScheme()
  const colorScheme = useComputedColorScheme('light', { getInitialValueInEffect: false })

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
    <div className="aim-shell">
      <header className="aim-header">
        {mustChangePassword ? (
          <span className="aim-brand">
            <SolarLogo />
            SolarAIM
          </span>
        ) : (
          <Link to="/" className="aim-brand">
            <SolarLogo />
            SolarAIM
          </Link>
        )}
        {mustChangePassword ? <span className="aim-nav" /> : (
          <nav className="aim-nav" aria-label="Primary">
            {visiblePrimary.map((item) => {
              const active = isNavItemActive(pathname, item)
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className={active ? 'aim-nav-link is-active' : 'aim-nav-link'}
                  aria-current={active ? 'page' : undefined}
                >
                  {item.label}
                </Link>
              )
            })}
            <div className="aim-menu aim-nav-menu">
              <button
                type="button"
                className={systemActive ? 'aim-nav-link is-active' : 'aim-nav-link'}
                aria-expanded={menu === 'system'}
                aria-haspopup="true"
                aria-current={systemActive ? 'page' : undefined}
                onClick={() => {
                  toggle('system')
                }}
              >
                System
                <ChevronIcon />
              </button>
              {menu === 'system' ? (
                <div className="aim-popover">
                  {visibleSystem.map((item) => {
                    const active = isNavItemActive(pathname, item)
                    return (
                      <Link key={item.to} to={item.to} aria-current={active ? 'page' : undefined}>
                        {item.label}
                      </Link>
                    )
                  })}
                </div>
              ) : null}
            </div>
          </nav>
        )}
        <div className="aim-tools">
          <PlantSelector />
          <InstallButton />
          <button
            type="button"
            className="aim-icon-btn"
            aria-label="Search"
            aria-haspopup="dialog"
            aria-expanded={paletteOpen}
            aria-keyshortcuts="Control+K Meta+K"
            title="Search (Ctrl+K)"
            disabled={mustChangePassword}
            onClick={() => {
              setMenu(null)
              setPaletteOpen(true)
            }}
          >
            <SearchIcon />
          </button>
          <div className="aim-menu">
            <button
              type="button"
              className="aim-lang"
              aria-label="Language"
              aria-expanded={menu === 'language'}
              title="Language selection is not available"
              onClick={() => {
                toggle('language')
              }}
            >
              <GlobeIcon />
              <span className="aim-lang-label">English</span>
              <ChevronIcon />
            </button>
            {menu === 'language' ? (
              <div className="aim-popover" role="dialog" aria-label="Language">
                <p className="aim-popover-note">English is the only language.</p>
              </div>
            ) : null}
          </div>
          <div className="aim-menu">
            <button
              type="button"
              className="aim-user"
              aria-label={username ? `Account menu for ${username}` : 'Account menu'}
              aria-expanded={menu === 'account'}
              aria-haspopup="true"
              onClick={() => {
                toggle('account')
              }}
            >
              <UserIcon />
              {username ? <span className="aim-user-name">{username}</span> : <span>Account</span>}
              <ChevronIcon />
            </button>
            {menu === 'account' ? (
              <div className="aim-popover">
                <button
                  type="button"
                  role="menuitemcheckbox"
                  aria-checked={colorScheme === 'dark'}
                  className="aim-menu-toggle"
                  onClick={() => {
                    setColorScheme(colorScheme === 'dark' ? 'light' : 'dark')
                  }}
                >
                  <span>Dark mode</span>
                  <span className="aim-switch" data-on={colorScheme === 'dark'} aria-hidden="true" />
                </button>
                <button type="button" onClick={() => void handleLogout()}>
                  Log out
                </button>
              </div>
            ) : null}
          </div>
          <div className="aim-menu">
            <button
              type="button"
              className="aim-icon-btn"
              aria-label="Help"
              aria-expanded={menu === 'help'}
              onClick={() => {
                toggle('help')
              }}
            >
              <HelpIcon />
            </button>
            {menu === 'help' ? (
              <div className="aim-popover" role="dialog" aria-label="Help">
                <p>
                  This console shows plant power, the string heatmap, alerts, flags, and maintenance
                  for the selected plant. System opens settings, ingestion, and the administration
                  pages your role can use.
                </p>
              </div>
            ) : null}
          </div>
        </div>
      </header>
      {paletteOpen && !mustChangePassword ? (
        <CommandPalette
          pages={[...visiblePrimary, ...visibleSystem]}
          onClose={() => {
            setPaletteOpen(false)
          }}
        />
      ) : null}
      <div className="aim-context">
        <div className="aim-context-title" ref={setTitleSlot} />
        {mustChangePassword ? null : <ContextStatus />}
      </div>
      <PageTitleSlotContext.Provider value={titleSlot}>
        <main className="aim-main">
          <OfflineBanner />
          {mustChangePassword ? <ChangePasswordPage /> : <Outlet />}
        </main>
      </PageTitleSlotContext.Provider>
    </div>
  )
}
