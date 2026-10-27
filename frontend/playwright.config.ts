import { defineConfig, devices } from '@playwright/test'

// `npm run e2e` runs the suite once both processes are up:
// - the backend, with APP_ENV=test, SOURCE_ADAPTER=fake, and SCHEDULER_ENABLED=false
//   (Playwright does not start mock-fusionsolar)
// - `npm run dev` for the signed-in browser specs
// - `npm run build && vite preview` for the offline spec, so the production
//   service worker is registered. Set VITE_API_BASE_URL before the command so
//   the preview build calls the test API. Give that API CORS_ORIGINS that
//   include http://127.0.0.1:4173.
// The operator spec reads the master password from SEED_MASTER_PASSWORD.
// global-setup.ts resets the e2e databases through the test API before each run.
export default defineConfig({
  testDir: './e2e',
  globalSetup: './e2e/global-setup.ts',
  fullyParallel: true,
  forbidOnly: true,
  retries: 0,
  webServer: [
    {
      command: 'npm run dev',
      url: 'http://localhost:5173',
      reuseExistingServer: true,
      timeout: 120_000,
    },
    {
      command: 'npm run build && npx vite preview --host 127.0.0.1 --port 4173 --strictPort',
      url: 'http://127.0.0.1:4173',
      reuseExistingServer: false,
      timeout: 240_000,
    },
  ],
  projects: [
    {
      name: 'chromium',
      testIgnore: '**/offline.spec.ts',
      use: {
        ...devices['Desktop Chrome'],
        baseURL: 'http://localhost:5173',
      },
    },
    {
      name: 'offline',
      testMatch: '**/offline.spec.ts',
      use: {
        ...devices['Desktop Chrome'],
        baseURL: 'http://127.0.0.1:4173',
        serviceWorkers: 'allow',
      },
    },
  ],
})
