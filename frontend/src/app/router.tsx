import { BrowserRouter, Route, Routes } from 'react-router'
import { AlertDetailPage } from '../features/alerts/AlertDetailPage.tsx'
import { AlertsPage } from '../features/alerts/AlertsPage.tsx'
import { FlagsPage } from '../features/alerts/FlagsPage.tsx'
import { LoginPage } from '../features/auth/LoginPage.tsx'
import { RequireAuth } from '../features/auth/RequireAuth.tsx'
import { UsersPage } from '../features/admin/UsersPage.tsx'
import { AssetMappingsPage } from '../features/assets/AssetMappingsPage.tsx'
import { MaintenancePage } from '../features/maintenance/MaintenancePage.tsx'
import { IngestionPage } from '../features/overview/IngestionPage.tsx'
import { OverviewPage } from '../features/overview/OverviewPage.tsx'
import { ReportsPage } from '../features/reports/ReportsPage.tsx'
import { SettingsPage } from '../features/settings/SettingsPage.tsx'
import { HeatmapPage } from '../features/strings/HeatmapPage.tsx'
import { StringDetailPage } from '../features/strings/StringDetailPage.tsx'
import { AppLayout } from './AppLayout.tsx'
import { AuthRedirect } from './AuthRedirect.tsx'

export function AppRouter() {
  return (
    <BrowserRouter>
      <AuthRedirect />
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<RequireAuth />}>
          <Route element={<AppLayout />}>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/inverters" element={<HeatmapPage />} />
            <Route path="/strings/:stringId" element={<StringDetailPage />} />
            <Route path="/flags" element={<FlagsPage />} />
            <Route path="/alerts" element={<AlertsPage />} />
            <Route path="/alerts/:alertId" element={<AlertDetailPage />} />
            <Route path="/maintenance" element={<MaintenancePage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/ingestion" element={<IngestionPage />} />
            <Route path="/asset-mappings" element={<AssetMappingsPage />} />
            <Route path="/users" element={<UsersPage />} />
          </Route>
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
