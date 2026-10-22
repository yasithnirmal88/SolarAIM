import { beforeEach, describe, expect, it } from 'vitest'
import {
  clearSession,
  getAccessToken,
  getExpiresAt,
  loadSession,
  setSession,
} from './session.ts'

describe('session', () => {
  beforeEach(() => {
    clearSession()
  })

  it('stores the access token and expiry in memory and sessionStorage', () => {
    setSession('abc', '2026-10-23T00:00:00Z')

    expect(getAccessToken()).toBe('abc')
    expect(getExpiresAt()).toBe('2026-10-23T00:00:00Z')
    expect(sessionStorage.getItem('solaraim.access_token')).toBe('abc')
    expect(sessionStorage.getItem('solaraim.expires_at')).toBe('2026-10-23T00:00:00Z')
  })

  it('loads sessionStorage into memory', () => {
    sessionStorage.setItem('solaraim.access_token', 'from-tab')
    sessionStorage.setItem('solaraim.expires_at', '2026-10-23T00:00:00Z')

    expect(getAccessToken()).toBeNull()
    loadSession()

    expect(getAccessToken()).toBe('from-tab')
    expect(getExpiresAt()).toBe('2026-10-23T00:00:00Z')
  })

  it('clears memory and sessionStorage', () => {
    setSession('abc', '2026-10-23T00:00:00Z')
    clearSession()

    expect(getAccessToken()).toBeNull()
    expect(getExpiresAt()).toBeNull()
    expect(sessionStorage.getItem('solaraim.access_token')).toBeNull()
    expect(sessionStorage.getItem('solaraim.expires_at')).toBeNull()
  })
})
