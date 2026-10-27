import { expect, test, type APIRequestContext, type APIResponse } from '@playwright/test'

const API_ORIGIN = apiOrigin()

const FLAG_EXPLANATION =
  'A flag becomes an alert only if the same fingerprint is seen again on the next consecutive cycle. A normal or ineligible cycle clears it. Missing, stale, or invalid readings never confirm it.'

interface DemoScenario {
  plantId: string
  flagStringId: string
  alertId: string
  toggleStringId: string
}

test('operator sees the flag, acknowledges the alert, creates a task, and toggles monitored', async ({
  page,
  request,
}) => {
  test.setTimeout(180_000)
  const password = masterPassword()
  const token = await login(request, password)
  const scenario = await seedDemoScenario(request, token)
  const flagCode = await stringCode(request, token, scenario.flagStringId)

  // The shell requests plants before sign-in. That 401 would clear the session.
  // Drop only that unauthenticated call. Signed-in calls still reach the backend.
  await page.route('**/api/v1/plants', async (route) => {
    const url = new URL(route.request().url())
    const authorization = route.request().headers().authorization ?? ''
    if (route.request().method() === 'GET' && url.pathname === '/api/v1/plants' && authorization === '') {
      await route.abort()
      return
    }
    await route.continue()
  })
  await page.addInitScript((plantId) => {
    sessionStorage.setItem('solaraim.plant_id', plantId)
  }, scenario.plantId)
  await page.goto('/login')
  await page.getByLabel('Username').fill('master')
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/localhost:5173\/$/)
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()

  await page.getByRole('link', { name: 'Flags' }).click()
  await expect(page.getByRole('heading', { name: 'Flags' })).toBeVisible()
  await expect(page.getByText(FLAG_EXPLANATION)).toBeVisible()
  const flagRow = page.getByRole('row').filter({
    has: page.getByRole('link', { name: flagCode, exact: true }),
  })
  await expect(flagRow.getByRole('cell', { name: 'Flag low_current', exact: true })).toBeVisible()
  await expect(flagRow.getByText('Alert', { exact: true })).toHaveCount(0)

  await page.getByRole('link', { name: 'Alerts', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Alerts' })).toBeVisible()
  await page.locator(`a[href="/alerts?alert=${scenario.alertId}"]`).click()
  await expect(page).toHaveURL(new RegExp(`/alerts\\?alert=${scenario.alertId}$`))
  const detail = page.getByRole('dialog', { name: /Alert detail/ })
  await expect(detail).toBeVisible()
  await expect(detail.getByLabel('Alert status')).toHaveText('open')
  await detail.getByRole('button', { name: 'Acknowledge', exact: true }).click()
  await expect(detail.getByLabel('Alert status')).toHaveText('acknowledged')

  await detail.getByRole('link', { name: 'Create maintenance task' }).click()
  await expect(page).toHaveURL(new RegExp(`/maintenance\\?alert_id=${scenario.alertId}$`))
  await expect(page.getByRole('heading', { name: 'Create from alert' })).toBeVisible()
  const taskTitle = `Inspect alert ${scenario.alertId}`
  await page.getByLabel('Title').fill(taskTitle)
  const created = page.waitForResponse(isMaintenanceCreate)
  await page.getByRole('button', { name: 'Create task' }).click()
  const createResponse = await created
  expect(createResponse.request().postDataJSON()).toEqual({
    alert_id: scenario.alertId,
    title: taskTitle,
  })
  await expect(page.getByRole('cell', { name: taskTitle, exact: true })).toBeVisible()

  await page.goto(`/strings/${scenario.toggleStringId}`)
  const monitored = page.getByRole('switch', { name: 'Monitored' })
  await expect(monitored).toBeChecked()
  const patched = page.waitForResponse((response) => isStringPatch(response, scenario.toggleStringId))
  await monitored.click({ force: true })
  const patchResponse = await patched
  expect(patchResponse.request().postDataJSON()).toEqual({ monitored: false })
  await expect(monitored).not.toBeChecked()
})

function masterPassword(): string {
  const password = process.env.SEED_MASTER_PASSWORD
  if (password === undefined || password === '') {
    throw new Error(
      'SEED_MASTER_PASSWORD is required. Set it to the master user password before npm run e2e.',
    )
  }
  return password
}

function apiOrigin(): string {
  const configured = process.env.VITE_API_BASE_URL
  if (configured === undefined || configured.trim() === '') {
    return 'http://127.0.0.1:8000'
  }
  return configured.replace(/\/$/, '')
}

async function login(request: APIRequestContext, password: string): Promise<string> {
  const response = await call(
    () =>
      request.post(`${API_ORIGIN}/api/v1/auth/login`, {
        data: { username: 'master', password },
        timeout: 30_000,
      }),
    `${API_ORIGIN}/api/v1/auth/login`,
  )
  const body = await readBody(response)
  if (!response.ok()) {
    throw new Error(`Login failed (${response.status()}): ${snippet(body)}`)
  }
  if (!isRecord(body) || typeof body.access_token !== 'string' || body.access_token === '') {
    throw new Error('Login response did not include an access token')
  }
  return body.access_token
}

async function seedDemoScenario(request: APIRequestContext, token: string): Promise<DemoScenario> {
  const response = await call(
    () =>
      request.post(`${API_ORIGIN}/api/v1/operations/demo-scenario`, {
        headers: { Authorization: `Bearer ${token}` },
        timeout: 120_000,
      }),
    `${API_ORIGIN}/api/v1/operations/demo-scenario`,
  )
  const body = await readBody(response)
  if (response.status() === 404) {
    throw new Error(
      'POST /api/v1/operations/demo-scenario returned 404. Start the backend with APP_ENV=test, SOURCE_ADAPTER=fake, and SCHEDULER_ENABLED=false.',
    )
  }
  if (!response.ok() || !isRecord(body)) {
    throw new Error(`demo-scenario failed (${response.status()}): ${snippet(body)}`)
  }
  return {
    plantId: readId(body, 'plant_id'),
    flagStringId: readId(body, 'flag_string_id'),
    alertId: readId(body, 'alert_id'),
    toggleStringId: readId(body, 'toggle_string_id'),
  }
}

async function stringCode(
  request: APIRequestContext,
  token: string,
  stringId: string,
): Promise<string> {
  const response = await call(
    () =>
      request.get(`${API_ORIGIN}/api/v1/strings/${stringId}`, {
        headers: { Authorization: `Bearer ${token}` },
        timeout: 30_000,
      }),
    `${API_ORIGIN}/api/v1/strings/${stringId}`,
  )
  const body = await readBody(response)
  if (!response.ok() || !isRecord(body) || typeof body.code !== 'string' || body.code === '') {
    throw new Error(`Could not read string ${stringId} (${response.status()}): ${snippet(body)}`)
  }
  return body.code
}

function isMaintenanceCreate(response: APIResponse): boolean {
  return response.request().method() === 'POST' && pathname(response) === '/api/v1/maintenance' && response.ok()
}

function isStringPatch(response: APIResponse, stringId: string): boolean {
  return (
    response.request().method() === 'PATCH' &&
    pathname(response) === `/api/v1/strings/${stringId}` &&
    response.ok()
  )
}

function pathname(response: APIResponse): string {
  return new URL(response.url()).pathname
}

async function call(send: () => Promise<APIResponse>, url: string): Promise<APIResponse> {
  try {
    return await send()
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    throw new Error(
      `Could not reach ${url}. Start the backend with APP_ENV=test, SOURCE_ADAPTER=fake, and SCHEDULER_ENABLED=false. ${message}`,
    )
  }
}

async function readBody(response: APIResponse): Promise<unknown> {
  const text = await response.text()
  if (text === '') {
    return null
  }
  try {
    return JSON.parse(text) as unknown
  } catch {
    return text
  }
}

function readId(body: Record<string, unknown>, key: string): string {
  const value = body[key]
  if (typeof value !== 'string' || value === '') {
    throw new Error(`demo-scenario response is missing ${key}`)
  }
  return value
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function snippet(body: unknown): string {
  const text = typeof body === 'string' ? body : JSON.stringify(body)
  return text.slice(0, 500)
}
