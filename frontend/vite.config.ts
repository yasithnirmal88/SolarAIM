import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'
import { configDefaults, defineConfig } from 'vitest/config'
import { pwaOptions } from './pwa.ts'

export default defineConfig({
  plugins: [
    react(),
    // Phase 11 adds runtime API caching on the service worker here.
    // Do not cache /api/v1. The worker precaches the app shell only.
    VitePWA(pwaOptions),
  ],
  server: {
    port: 5173,
    strictPort: true,
  },
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
    exclude: [...configDefaults.exclude, 'e2e/**'],
  },
})
