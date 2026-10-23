import { defineConfig, devices } from '@playwright/test'

// `npm run e2e` runs the suite once both processes are up:
// - the backend, with APP_ENV=test, SOURCE_ADAPTER=fake, and SCHEDULER_ENABLED=false
//   (Playwright does not start mock-fusionsolar)
// - `npm run dev`
// The operator spec reads the master password from SEED_MASTER_PASSWORD.
export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: true,
  retries: 0,
  use: {
    baseURL: 'http://localhost:5173',
  },
  webServer: {
    command: 'npm run dev',
    url: 'http://localhost:5173',
    reuseExistingServer: true,
    timeout: 120_000,
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
})
