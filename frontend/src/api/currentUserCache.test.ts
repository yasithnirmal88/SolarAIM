import { beforeEach, describe, expect, it } from 'vitest'
import { clearSession, getCachedCurrentUser, setCachedCurrentUser, setSession } from './session.ts'

function token(sub: string): string {
  const encoded = btoa(JSON.stringify({ sub })).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/u, '')
  return `header.${encoded}.sig`
}

const operator = { id: 'user-1', username: 'op', permissions: ['view', 'manage_maintenance'] }

describe('cached current user', () => {
  beforeEach(() => {
    clearSession()
  })

  it('returns the stored /auth/me body for the same token subject', () => {
    setSession(token('user-1'), '2026-10-23T00:00:00Z')
    setCachedCurrentUser(operator)

    expect(getCachedCurrentUser()).toEqual(operator)
  })

  it('ignores a body for another user and drops it when the subject changes', () => {
    setSession(token('user-1'), '2026-10-23T00:00:00Z')
    setCachedCurrentUser({ ...operator, id: 'user-2' })
    expect(getCachedCurrentUser()).toBeUndefined()

    setCachedCurrentUser(operator)
    setSession(token('user-2'), '2026-10-23T00:00:00Z')
    expect(getCachedCurrentUser()).toBeUndefined()
    expect(sessionStorage.getItem('solaraim.current_user')).toBeNull()
  })

  it('keeps the body when the same user refreshes the token', () => {
    setSession(token('user-1'), '2026-10-23T00:00:00Z')
    setCachedCurrentUser(operator)
    setSession(token('user-1'), '2026-10-24T00:00:00Z')

    expect(getCachedCurrentUser()).toEqual(operator)
  })

  it('is cleared on logout', () => {
    setSession(token('user-1'), '2026-10-23T00:00:00Z')
    setCachedCurrentUser(operator)
    clearSession()

    expect(sessionStorage.getItem('solaraim.current_user')).toBeNull()
    expect(getCachedCurrentUser()).toBeUndefined()
  })
})
