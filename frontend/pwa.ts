import type { VitePWAOptions } from 'vite-plugin-pwa'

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
    runtimeCaching: [],
    navigateFallbackDenylist: [/^\/api\/v1/],
  },
} satisfies Partial<VitePWAOptions>
