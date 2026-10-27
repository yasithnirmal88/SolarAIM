import { expect, test } from '@playwright/test'

const accessToken = 'test-token'
// Always in the future: an expired session is cleared before the 401 path is reached.
const expiresAt = new Date(Date.now() + 60 * 60 * 1000).toISOString()
const plant = {
  id: '11111111-1111-4111-8111-111111111111',
  code: 'CMB',
  name: 'Colombo Rooftop',
  timezone: 'Asia/Colombo',
  active: true,
  source_key: 'mock',
}

test('successful login lands on overview and a 401 returns to login', async ({ page }) => {
  let loginBody: unknown
  let meAuthorization: string | undefined
  let releaseMe = () => undefined
  const meHeld = new Promise<void>((resolve) => {
    releaseMe = resolve
  })

  // The overview loads plant data too. Keep those calls off the real API (the fake token would
  // answer 401 first) and hold them, so the only 401 is the /auth/me one below.
  await page.route('**/api/v1/**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path === '/api/v1/plants') {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([plant]) })
      return
    }
    await meHeld
    await route.abort().catch(() => undefined)
  })

  await page.route('**/api/v1/auth/login', async (route) => {
    loginBody = route.request().postDataJSON()
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        access_token: accessToken,
        token_type: 'bearer',
        expires_at: expiresAt,
      }),
    })
  })

  await page.route('**/api/v1/auth/me', async (route) => {
    meAuthorization = route.request().headers().authorization
    await meHeld
    try {
      await route.fulfill({
        status: 401,
        contentType: 'application/json',
        body: JSON.stringify({
          error: { code: 'unauthenticated', message: 'unauthenticated' },
        }),
      })
    } catch {
      // A replaced request can abort the previous one before fulfill.
    }
  })

  await page.goto('/login')
  await page.getByLabel('Username').fill('master')
  await page.getByLabel('Password').fill('secret')
  await page.getByRole('button', { name: 'Sign in' }).click()

  await expect(page).toHaveURL(/localhost:5173\/$/)
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
  await expect.poll(() => loginBody).toEqual({ username: 'master', password: 'secret' })
  await expect.poll(() => meAuthorization).toBe(`Bearer ${accessToken}`)
  await expect
    .poll(() =>
      page.evaluate(() => ({
        token: sessionStorage.getItem('solaraim.access_token'),
        expiresAt: sessionStorage.getItem('solaraim.expires_at'),
      })),
    )
    .toEqual({ token: accessToken, expiresAt })

  releaseMe()

  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await expect
    .poll(() => page.evaluate(() => sessionStorage.getItem('solaraim.access_token')))
    .toBeNull()
  await expect
    .poll(() => page.evaluate(() => sessionStorage.getItem('solaraim.expires_at')))
    .toBeNull()
})
