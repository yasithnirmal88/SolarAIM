import { mkdirSync } from 'node:fs'

import { expect, test, type APIRequestContext, type APIResponse, type Page } from '@playwright/test'
import { openAccount, openSystem } from './consoleNav.ts'

const API_ORIGIN = apiOrigin()
const evidenceDir = '../docs/evidence/phase-11'
const OFFLINE_BANNER = /Offline - showing data from \d{2}:\d{2}/

interface DemoScenario {
  plantId: string
}

test('a warm session opens offline with cached pages and no writes', async ({ page, request }) => {
  test.setTimeout(180_000)
  mkdirSync(evidenceDir, { recursive: true })
  const writes: string[] = []
  page.on('request', (outgoing) => {
    if (outgoing.method() === 'GET' || outgoing.method() === 'HEAD' || outgoing.method() === 'OPTIONS') {
      return
    }
    const url = new URL(outgoing.url())
    if (url.pathname.startsWith('/api/v1/')) {
      writes.push(`${outgoing.method()} ${url.pathname}`)
    }
  })

  await warmSession(page, request)
  await expect
    .poll(() => indexedDbKeys(page).then(queryKeys))
    .toEqual(expect.arrayContaining([expect.stringMatching(/^solaraim\.query\./)]))
  await expect.poll(() => runtimeCacheCount(page)).toBeGreaterThan(0)
  const cached = await runtimeCacheEntries(page)
  expect(cached.every((entry) => entry.method === 'GET')).toBe(true)
  expect(cached.some((entry) => entry.pathname.includes('/api/v1/auth') || entry.pathname.includes('/api/v1/operations'))).toBe(
    false,
  )

  writes.length = 0
  await page.context().setOffline(true)
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
  await expect(page.getByRole('status')).toHaveText(OFFLINE_BANNER)
  await page.screenshot({ path: `${evidenceDir}/offline-overview.png`, fullPage: true })

  await page.getByRole('link', { name: 'Heatmap', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Heatmap' })).toBeVisible()
  await expect(page.locator('a[href^="/strings/"]').first()).toBeVisible()
  await page.screenshot({ path: `${evidenceDir}/offline-heatmap.png`, fullPage: true })

  await page.getByRole('link', { name: 'Flags' }).click()
  await expect(page.getByRole('heading', { name: 'Flags' })).toBeVisible()
  await expect(page.getByText('Loading flags')).toHaveCount(0)
  await page.screenshot({ path: `${evidenceDir}/offline-flags.png`, fullPage: true })

  await page.getByRole('link', { name: 'Alerts', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Alerts' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Alert list' })).toBeVisible()
  await page.screenshot({ path: `${evidenceDir}/offline-alerts.png`, fullPage: true })

  await page.getByRole('link', { name: 'Maintenance', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Maintenance' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Maintenance tasks' })).toBeVisible()
  await expect(page.getByText('Loading maintenance')).toHaveCount(0)
  await page.getByRole('button', { name: 'New task' }).click()
  await page.getByLabel('Title').fill('Offline task')
  await page.getByRole('button', { name: 'Panel or other asset by id' }).click()
  await page.getByLabel('Asset id').fill('string-1')
  const createTask = page.getByRole('button', { name: 'Create task' })
  await expect(createTask).toBeDisabled()
  // A disabled submit must not send anything: try a click and an Enter in the form.
  await createTask.dispatchEvent('click')
  await page.getByLabel('Title').press('Enter')
  await page.screenshot({ path: `${evidenceDir}/offline-maintenance.png`, fullPage: true })
  await page.getByRole('button', { name: 'Cancel' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)

  await openSystem(page)
  await page.getByRole('link', { name: 'Settings', exact: true }).click()
  const save = page.getByRole('button', { name: 'Save' }).first()
  await expect(save).toBeDisabled()
  await expect(save.locator('xpath=..')).toHaveAttribute('title', 'Unavailable while offline')

  await openSystem(page)
  await page.getByRole('link', { name: 'Ingestion', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Run cycle' })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Rebuild baselines' })).toBeDisabled()
  expect(writes).toEqual([])

  const refreshed = page.waitForResponse(
    (response) =>
      response.request().method() === 'GET' && new URL(response.url()).pathname.startsWith('/api/v1/'),
  )
  await page.context().setOffline(false)
  await refreshed
  await expect(page.getByText(OFFLINE_BANNER)).toHaveCount(0)
})

test('logout drops cached data and offline shows the login page', async ({ page, request }) => {
  test.setTimeout(180_000)
  mkdirSync(evidenceDir, { recursive: true })
  await warmSession(page, request)
  await expect.poll(() => indexedDbKeys(page).then(queryKeys)).not.toEqual([])

  await openAccount(page)
  await page.getByRole('button', { name: 'Log out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await expect.poll(async () => {
    const keys = await indexedDbKeys(page)
    const entries = await runtimeCacheEntries(page)
    return keys.every((key) => !key.startsWith('solaraim.')) && entries.length === 0
  }, { timeout: 15_000 }).toBe(true)

  await page.context().setOffline(true)
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Overview' })).toHaveCount(0)
  await expect(page.getByText(OFFLINE_BANNER)).toHaveCount(0)
  await page.screenshot({ path: `${evidenceDir}/offline-login-after-logout.png`, fullPage: true })
})

async function warmSession(page: Page, request: APIRequestContext): Promise<void> {
  const password = masterPassword()
  const token = await login(request, password)
  const scenario = await seedDemoScenario(request, token)
  await ignoreUnauthenticatedPlants(page)
  await page.addInitScript((plantId) => {
    sessionStorage.setItem('solaraim.plant_id', plantId)
  }, scenario.plantId)
  await page.goto('/login')
  await page.waitForFunction(async () => {
    const registration = await navigator.serviceWorker.getRegistration()
    return registration?.active != null
  })
  if ((await page.evaluate(() => navigator.serviceWorker.controller)) === null) {
    await page.reload()
  }
  await page.waitForFunction(() => navigator.serviceWorker.controller !== null)
  await page.getByLabel('Username').fill('master')
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
  await page.getByRole('link', { name: 'Heatmap', exact: true }).click()
  await expect(page.locator('a[href^="/strings/"]').first()).toBeVisible()
  await page.getByRole('link', { name: 'Flags' }).click()
  await expect(page.getByRole('heading', { name: 'Flags' })).toBeVisible()
  await page.getByRole('link', { name: 'Alerts', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Alert list' })).toBeVisible()
  await page.getByRole('link', { name: 'Maintenance', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Maintenance tasks' })).toBeVisible()
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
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

function queryKeys(keys: readonly string[]): string[] {
  return keys.filter((key) => key.startsWith('solaraim.query.'))
}

async function indexedDbKeys(page: Page): Promise<string[]> {
  return page.evaluate(async () => {
    const existing = await indexedDB.databases()
    if (!existing.some((database) => database.name === 'keyval-store')) {
      return []
    }
    const opened = await new Promise<IDBDatabase | null>((resolve) => {
      const request = indexedDB.open('keyval-store')
      request.onerror = () => {
        resolve(null)
      }
      request.onsuccess = () => {
        resolve(request.result)
      }
    })
    if (opened === null || !opened.objectStoreNames.contains('keyval')) {
      opened?.close()
      return []
    }
    const keys = await new Promise<IDBValidKey[]>((resolve, reject) => {
      const transaction = opened.transaction('keyval', 'readonly')
      const request = transaction.objectStore('keyval').getAllKeys()
      request.onerror = () => {
        reject(request.error)
      }
      request.onsuccess = () => {
        resolve(request.result)
      }
    })
    opened.close()
    return keys.filter((key): key is string => typeof key === 'string')
  })
}

async function runtimeCacheCount(page: Page): Promise<number> {
  return (await runtimeCacheEntries(page)).length
}

async function runtimeCacheEntries(page: Page): Promise<{ method: string; pathname: string }[]> {
  return page.evaluate(async () => {
    const cache = await caches.open('solaraim-api')
    const keys = await cache.keys()
    return keys.map((cached) => {
      const url = new URL(cached.url)
      url.searchParams.delete('solaraim_user')
      return { method: cached.method, pathname: url.pathname }
    })
  })
}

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
  if (!response.ok() || !isRecord(body) || typeof body.access_token !== 'string' || body.access_token === '') {
    throw new Error(`Login failed (${response.status()}): ${snippet(body)}`)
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
  return { plantId: readId(body, 'plant_id') }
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
