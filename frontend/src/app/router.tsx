import { lazy, type ReactNode, Suspense } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router'
import { LinesSkeleton } from '../components/Skeletons.tsx'
import { RequireAuth } from '../features/auth/RequireAuth.tsx'
import { AppLayout } from './AppLayout.tsx'
import { AuthRedirect } from './AuthRedirect.tsx'

// Every page is its own chunk, so the main bundle carries only the shell
// (providers, layout, auth). The service worker precaches all chunks, so
// pages still open offline.
const LoginPage = lazy(() => import('../features/auth/LoginPage.tsx').then((m) => ({ default: m.LoginPage })))
const OverviewPage = lazy(() => import('../features/overview/OverviewPage.tsx').then((m) => ({ default: m.OverviewPage })))
const HeatmapPage = lazy(() => import('../features/strings/HeatmapPage.tsx').then((m) => ({ default: m.HeatmapPage })))
const StringDetailPage = lazy(() =>
  import('../features/strings/StringDetailPage.tsx').then((m) => ({ default: m.StringDetailPage })),
)
const FlagsPage = lazy(() => import('../features/alerts/FlagsPage.tsx').then((m) => ({ default: m.FlagsPage })))
const AlertsPage = lazy(() => import('../features/alerts/AlertsPage.tsx').then((m) => ({ default: m.AlertsPage })))
const AlertDetailPage = lazy(() =>
  import('../features/alerts/AlertDetailPage.tsx').then((m) => ({ default: m.AlertDetailPage })),
)
const MaintenancePage = lazy(() =>
  import('../features/maintenance/MaintenancePage.tsx').then((m) => ({ default: m.MaintenancePage })),
)
const ReportsPage = lazy(() => import('../features/reports/ReportsPage.tsx').then((m) => ({ default: m.ReportsPage })))
const SettingsPage = lazy(() => import('../features/settings/SettingsPage.tsx').then((m) => ({ default: m.SettingsPage })))
const IngestionPage = lazy(() => import('../features/overview/IngestionPage.tsx').then((m) => ({ default: m.IngestionPage })))
const AssetMappingsPage = lazy(() =>
  import('../features/assets/AssetMappingsPage.tsx').then((m) => ({ default: m.AssetMappingsPage })),
)
const UsersPage = lazy(() => import('../features/admin/UsersPage.tsx').then((m) => ({ default: m.UsersPage })))

function page(element: ReactNode) {
  return <Suspense fallback={<LinesSkeleton label="Loading page" lines={4} />}>{element}</Suspense>
}

export function AppRouter() {
  return (
    <BrowserRouter>
      <AuthRedirect />
      <Routes>
        <Route path="/login" element={page(<LoginPage />)} />
        <Route element={<RequireAuth />}>
          <Route element={<AppLayout />}>
            <Route path="/" element={page(<OverviewPage />)} />
            <Route path="/inverters" element={page(<HeatmapPage />)} />
            <Route path="/strings/:stringId" element={page(<StringDetailPage />)} />
            <Route path="/flags" element={page(<FlagsPage />)} />
            <Route path="/alerts" element={page(<AlertsPage />)} />
            <Route path="/alerts/:alertId" element={page(<AlertDetailPage />)} />
            <Route path="/maintenance" element={page(<MaintenancePage />)} />
            <Route path="/reports" element={page(<ReportsPage />)} />
            <Route path="/settings" element={page(<SettingsPage />)} />
            <Route path="/ingestion" element={page(<IngestionPage />)} />
            <Route path="/asset-mappings" element={page(<AssetMappingsPage />)} />
            <Route path="/users" element={page(<UsersPage />)} />
          </Route>
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
