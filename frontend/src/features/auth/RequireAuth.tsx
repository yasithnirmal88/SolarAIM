import { Navigate, Outlet } from 'react-router'
import { getAccessToken } from '../../api/session.ts'

export function RequireAuth() {
  if (getAccessToken() === null) {
    return <Navigate to="/login" replace />
  }
  return <Outlet />
}
