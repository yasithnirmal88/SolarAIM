import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'
import { configDefaults, defineConfig } from 'vitest/config'
import { pwaOptions } from './pwa.ts'

export default defineConfig({
  plugins: [
    react(),
    // Runtime API caching is `runtimeCaching` in pwa.ts.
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
