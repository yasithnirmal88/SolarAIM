import { rolePermissions, type RoleName } from './matrix.ts'

export function signedInAccount(role: RoleName, username?: string) {
  return {
    id: '00000000-0000-4000-8000-000000000001',
    username: username ?? role.toLowerCase(),
    email: null as string | null,
    active: true,
    role,
    permissions: [...rolePermissions[role]],
    must_change_password: false,
  }
}
