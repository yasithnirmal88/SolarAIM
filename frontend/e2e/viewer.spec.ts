import { randomBytes } from 'node:crypto'
import { mkdirSync } from 'node:fs'

import { expect, test, type APIRequestContext, type Page } from '@playwright/test'
import { openAccount, openSystem } from './consoleNav.ts'

const API_ORIGIN = apiOrigin()
const evidenceDir = '../docs/evidence/phase-10'

test('a viewer sees no action buttons', async ({ page, request }) => {
  test.setTimeout(120_000)
  mkdirSync(evidenceDir, { recursive: true })
  const master = masterPassword()
  const adminToken = await login(request, 'master', master)
  const username = `viewer-${randomBytes(4).toString('hex')}`
  const password = randomBytes(12).toString('hex')
  await createUser(request, adminToken, username, password, 'Viewer')

  await ignoreUnauthenticatedPlants(page)
  await signIn(page, username, password)
  await changePassword(page, password, `${password}n`)
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
  await page.screenshot({ path: `${evidenceDir}/viewer-overview.png`, fullPage: true })

  await openSystem(page)
  await expect(page.getByRole('link', { name: 'Users', exact: true })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Asset mappings' })).toHaveCount(0)
  await openAccount(page)
  await expect(page.getByRole('button', { name: 'Log out' })).toBeVisible()
  await page.keyboard.press('Escape')

  await openSystem(page)
  await page.getByRole('link', { name: 'Settings', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Settings' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Save' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Send test notification' })).toHaveCount(0)
  await page.screenshot({ path: `${evidenceDir}/viewer-settings.png`, fullPage: true })

  await openSystem(page)
  await page.getByRole('link', { name: 'Ingestion', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Ingestion health' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Run cycle' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Rebuild baselines' })).toHaveCount(0)

  await page.getByRole('link', { name: 'Maintenance', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Maintenance' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'New task' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Create task' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Start' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Complete' })).toHaveCount(0)

  await page.getByRole('link', { name: 'Alerts', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Alerts' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Acknowledge' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Resolve' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Create maintenance task' })).toHaveCount(0)

  await page.goto('/inverters')
  const stringLink = page.locator('a[href^="/strings/"]').first()
  if ((await stringLink.count()) > 0) {
    await stringLink.click()
    await expect(page.getByRole('switch', { name: 'Monitored' })).toHaveCount(0)
  }
})

test('an operator can open maintenance and cannot open user administration', async ({ page, request }) => {
  test.setTimeout(120_000)
  mkdirSync(evidenceDir, { recursive: true })
  const adminToken = await login(request, 'master', masterPassword())
  const username = `operator-${randomBytes(4).toString('hex')}`
  const password = randomBytes(12).toString('hex')
  await createUser(request, adminToken, username, password, 'Operator')

  await ignoreUnauthenticatedPlants(page)
  await signIn(page, username, password)
  await changePassword(page, password, `${password}n`)
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
  await page.screenshot({ path: `${evidenceDir}/operator-overview.png`, fullPage: true })
  await openSystem(page)
  await expect(page.getByRole('link', { name: 'Users', exact: true })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Asset mappings' })).toHaveCount(0)
  await page.keyboard.press('Escape')

  await page.getByRole('link', { name: 'Maintenance', exact: true }).click()
  await expect(page.getByRole('button', { name: 'New task' })).toBeVisible()
  await openSystem(page)
  await page.getByRole('link', { name: 'Settings', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Save' })).toHaveCount(0)
})

test('an administrator sees the users screen', async ({ page }) => {
  test.setTimeout(120_000)
  mkdirSync(evidenceDir, { recursive: true })
  await ignoreUnauthenticatedPlants(page)
  await signIn(page, 'master', masterPassword())
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
  await page.screenshot({ path: `${evidenceDir}/administrator-overview.png`, fullPage: true })
  await openSystem(page)
  await page.getByRole('link', { name: 'Users', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Users' })).toBeVisible()
  await expect(page.getByRole('cell', { name: 'master', exact: true })).toBeVisible()
  await page.screenshot({ path: `${evidenceDir}/administrator-users.png`, fullPage: true })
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

async function login(request: APIRequestContext, username: string, password: string): Promise<string> {
  const response = await request.post(`${API_ORIGIN}/api/v1/auth/login`, {
    data: { username, password },
    timeout: 30_000,
  })
  const body: unknown = await response.json()
  if (!response.ok() || !isRecord(body) || typeof body.access_token !== 'string') {
    throw new Error(`Login failed for ${username} (${response.status()})`)
  }
  return body.access_token
}

async function createUser(
  request: APIRequestContext,
  token: string,
  username: string,
  password: string,
  role: string,
): Promise<void> {
  const response = await request.post(`${API_ORIGIN}/api/v1/users`, {
    headers: { Authorization: `Bearer ${token}` },
    data: {
      username,
      password,
      email: null,
      role,
      receive_alert_emails: false,
    },
    timeout: 30_000,
  })
  if (response.status() !== 201) {
    throw new Error(`Create user failed (${response.status()}): ${await response.text()}`)
  }
}

async function ignoreUnauthenticatedPlants(page: Page): Promise<void> {
  await page.route('**/api/v1/plants', async (route) => {
    const url = new URL(route.request().url())
    const authorization = route.request().headers().authorization ?? ''
    if (route.request().method() === 'GET' && url.pathname === '/api/v1/plants' && authorization === '') {
      await route.abort()
      return
    }
    await route.continue()
  })
}

async function signIn(page: Page, username: string, password: string): Promise<void> {
  await page.goto('/login')
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
}

async function changePassword(page: Page, currentPassword: string, nextPassword: string): Promise<void> {
  await expect(page.getByRole('heading', { name: 'Change password' })).toBeVisible()
  await page.getByLabel('Current password').fill(currentPassword)
  await page.getByLabel('New password').fill(nextPassword)
  await page.getByRole('button', { name: 'Change password' }).click()
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}
