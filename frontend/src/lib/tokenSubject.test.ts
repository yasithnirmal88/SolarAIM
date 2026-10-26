import { describe, expect, it } from 'vitest'
import { tokenSubject } from './tokenSubject.ts'

function accessToken(payload: unknown): string {
  const encoded = btoa(JSON.stringify(payload)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/u, '')
  return `header.${encoded}.sig`
}

describe('token subject', () => {
  it('reads the user id and ignores the role', () => {
    const token = accessToken({ sub: 'user-1', role: 'Administrator' })
    expect(tokenSubject(token)).toBe('user-1')
  })

  it('returns null for a missing or unsigned token', () => {
    expect(tokenSubject(null)).toBeNull()
    expect(tokenSubject('')).toBeNull()
    expect(tokenSubject('not-a-jwt')).toBeNull()
    expect(tokenSubject(accessToken({ role: 'Viewer' }))).toBeNull()
    expect(tokenSubject(accessToken({ sub: '' }))).toBeNull()
  })
})
