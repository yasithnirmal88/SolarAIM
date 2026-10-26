import { describe, expect, it } from 'vitest'
import { apiCacheKey, isRuntimeApiGet, pwaOptions } from '../../pwa.ts'

function accessToken(subject: string): string {
  const payload = btoa(JSON.stringify({ sub: subject }))
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/u, '')
  return `eyJhbGciOiJIUzI1NiJ9.${payload}.sig`
}

function request(url: string, method: string, token: string | null): Request {
  const headers = new Headers()
  if (token !== null) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  return new Request(url, { method, headers })
}

describe('pwa shell', () => {
  it('caches authenticated API GETs with stale-while-revalidate for 24 hours', () => {
    const rules = pwaOptions.workbox?.runtimeCaching ?? []
    expect(rules).toHaveLength(1)
    const rule = rules[0]
    expect(rule?.handler).toBe('StaleWhileRevalidate')
    expect(rule?.method ?? 'GET').toBe('GET')
    expect(rule?.options?.cacheName).toBe('solaraim-api')
    expect(rule?.options?.expiration?.maxAgeSeconds).toBe(24 * 60 * 60)
    expect(rule?.options?.cacheableResponse?.statuses).toEqual([200])
    expect(pwaOptions.workbox?.importScripts).toEqual(['sw-cache-control.js'])
  })

  it('skips auth, operations, non-GET, and requests with no user id', () => {
    const token = accessToken('user-a')
    const plants = 'http://127.0.0.1:8002/api/v1/plants'
    expect(isRuntimeApiGet({ url: new URL(plants), request: request(plants, 'GET', token) })).toBe(true)
    expect(
      isRuntimeApiGet({
        url: new URL('http://127.0.0.1:8002/api/v1/auth/me'),
        request: request('http://127.0.0.1:8002/api/v1/auth/me', 'GET', token),
      }),
    ).toBe(false)
    expect(
      isRuntimeApiGet({
        url: new URL('http://127.0.0.1:8002/api/v1/operations/source-health'),
        request: request('http://127.0.0.1:8002/api/v1/operations/source-health', 'GET', token),
      }),
    ).toBe(false)
    expect(isRuntimeApiGet({ url: new URL(plants), request: request(plants, 'POST', token) })).toBe(false)
    expect(isRuntimeApiGet({ url: new URL(plants), request: request(plants, 'GET', null) })).toBe(false)
  })

  it('keys the runtime cache on the token subject', async () => {
    const url = 'http://127.0.0.1:8002/api/v1/plants/plant-1'
    const first = await apiCacheKey({ request: request(url, 'GET', accessToken('user-a')) })
    const second = await apiCacheKey({ request: request(url, 'GET', accessToken('user-b')) })
    expect(new URL(first).searchParams.get('solaraim_user')).toBe('user-a')
    expect(new URL(second).searchParams.get('solaraim_user')).toBe('user-b')
    expect(new Request(first).url).toBe(first)
    expect(first).not.toBe(second)
  })

  it('installs as a standalone SolarAIM app with 192 and 512 icons', () => {
    const manifest = pwaOptions.manifest
    expect(manifest?.name).toBe('SolarAIM')
    expect(manifest.display).toBe('standalone')
    expect(manifest.icons?.map((icon) => `${icon.sizes} ${icon.purpose}`)).toEqual([
      '192x192 any',
      '512x512 any',
      '512x512 maskable',
    ])
  })
})
