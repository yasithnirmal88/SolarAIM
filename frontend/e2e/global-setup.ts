// Runs once before every `npm run e2e`. The test API (APP_ENV=test) empties
// the e2e databases except roles and the master user, seeds the catalog again
// and runs the demo scenario. Every run then starts with an open alert and a
// monitored toggle string, whatever the previous run acknowledged or changed.
// Set E2E_SKIP_RESET=1 to keep the current database state.
export default async function globalSetup(): Promise<void> {
  if (process.env.E2E_SKIP_RESET === '1') {
    return
  }
  const password = process.env.SEED_MASTER_PASSWORD
  if (password === undefined || password === '') {
    throw new Error('SEED_MASTER_PASSWORD is required. Set it to the master user password before npm run e2e.')
  }
  const configured = process.env.VITE_API_BASE_URL
  const origin =
    configured === undefined || configured.trim() === '' ? 'http://127.0.0.1:8000' : configured.replace(/\/$/, '')

  const login = await fetch(`${origin}/api/v1/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'master', password }),
  })
  if (!login.ok) {
    throw new Error(`e2e reset: login failed (${login.status}). Is the test API running on ${origin}?`)
  }
  const { access_token: token } = (await login.json()) as { access_token: string }

  const reset = await fetch(`${origin}/api/v1/operations/e2e-reset`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    signal: AbortSignal.timeout(120_000),
  })
  if (reset.status === 404) {
    throw new Error(
      'POST /api/v1/operations/e2e-reset returned 404. Start the backend with APP_ENV=test, SOURCE_ADAPTER=fake, and SCHEDULER_ENABLED=false.',
    )
  }
  if (!reset.ok) {
    throw new Error(`e2e reset failed (${reset.status}): ${(await reset.text()).slice(0, 300)}`)
  }
}
