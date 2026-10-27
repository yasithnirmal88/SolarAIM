import type { VitePWAOptions } from 'vite-plugin-pwa'
import { API_CACHE_MAX_AGE_SECONDS, API_RUNTIME_CACHE } from './src/lib/apiCache.ts'

interface RuntimeMatch {
  url: URL
  request: Request
}

interface CacheKeyArgs {
  request: Request
}

/**
 * The bodies of `isRuntimeApiGet`, `apiCacheKey`, and `apiCacheWillUpdate`
 * are copied into the generated service worker. They must not call helpers
 * from this module.
 */
export function isRuntimeApiGet({ url, request }: RuntimeMatch): boolean {
  if (request.method !== 'GET') {
    return false
  }
  const path = url.pathname
  if (!path.startsWith('/api/v1/')) {
    return false
  }
  if (path === '/api/v1/auth' || path.startsWith('/api/v1/auth/')) {
    return false
  }
  if (path === '/api/v1/operations' || path.startsWith('/api/v1/operations/')) {
    return false
  }
  const header = request.headers.get('Authorization')
  if (header === null || !header.startsWith('Bearer ')) {
    return false
  }
  const payload = header.slice('Bearer '.length).split('.')[1]
  if (payload === undefined || payload === '') {
    return false
  }
  try {
    const base64 = payload.replace(/-/g, '+').replace(/_/g, '/')
    const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4)
    const json: unknown = JSON.parse(atob(padded))
    return typeof json === 'object' && json !== null && 'sub' in json && typeof json.sub === 'string' && json.sub !== ''
  } catch {
    return false
  }
}

/** Workbox turns this string into a `Request`, so the key has to be a URL. */
interface CacheUpdateArgs {
  response: Response
}

/** Skips the write after logout. The flag lives on the service worker global. */
export async function apiCacheWillUpdate({ response }: CacheUpdateArgs): Promise<Response | null> {
  const worker = globalThis as { __solaraimAcceptApiCache?: boolean }
  if (worker.__solaraimAcceptApiCache === false) {
    return null
  }
  return response
}

export async function apiCacheKey({ request }: CacheKeyArgs): Promise<string> {
  const header = request.headers.get('Authorization')
  let subject = ''
  if (header !== null && header.startsWith('Bearer ')) {
    const payload = header.slice('Bearer '.length).split('.')[1]
    if (payload !== undefined && payload !== '') {
      try {
        const base64 = payload.replace(/-/g, '+').replace(/_/g, '/')
        const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4)
        const json: unknown = JSON.parse(atob(padded))
        if (typeof json === 'object' && json !== null && 'sub' in json && typeof json.sub === 'string') {
          subject = json.sub
        }
      } catch {
        subject = ''
      }
    }
  }
  const key = new URL(request.url)
  key.searchParams.set('solaraim_user', subject)
  return key.toString()
}

export const pwaOptions = {
  registerType: 'autoUpdate',
  manifest: {
    name: 'SolarAIM',
    short_name: 'SolarAIM',
    description: 'Solar string anomaly detection',
    start_url: '/',
    scope: '/',
    id: '/',
    display: 'standalone',
    background_color: '#ffffff',
    theme_color: '#228be6',
    icons: [
      {
        src: 'icon-192.png',
        sizes: '192x192',
        type: 'image/png',
        purpose: 'any',
      },
      {
        src: 'icon-512.png',
        sizes: '512x512',
        type: 'image/png',
        purpose: 'any',
      },
      {
        src: 'icon-512.png',
        sizes: '512x512',
        type: 'image/png',
        purpose: 'maskable',
      },
    ],
  },
  workbox: {
    // Plex is bundled as woff2; precache it so the console keeps its type offline.
    globPatterns: ['**/*.{js,wasm,css,html,woff2}'],
    navigateFallbackDenylist: [/^\/api\/v1/],
    importScripts: ['sw-cache-control.js'],
    runtimeCaching: [
      {
        urlPattern: isRuntimeApiGet,
        handler: 'StaleWhileRevalidate',
        method: 'GET',
        options: {
          cacheName: API_RUNTIME_CACHE,
          expiration: {
            maxAgeSeconds: API_CACHE_MAX_AGE_SECONDS,
          },
          cacheableResponse: {
            statuses: [200],
          },
          plugins: [
            {
              cacheKeyWillBeUsed: apiCacheKey,
              cacheWillUpdate: apiCacheWillUpdate,
            },
          ],
        },
      },
    ],
  },
} satisfies Partial<VitePWAOptions>
