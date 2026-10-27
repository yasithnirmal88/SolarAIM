import { expect, test } from '@playwright/test'

const accessToken = 'test-token'
const expiresAt = '2026-10-24T00:00:00.000Z'
const plantId = '11111111-1111-4111-8111-111111111111'
const stringId = '55555555-5555-4555-8555-555555555551'
const alertId = '44444444-4444-4444-8444-444444444441'
const userId = '00000000-0000-4000-8000-000000000001'

test('an alert created in the mock is acknowledged and the status becomes acknowledged', async ({ page }) => {
  let status = 'open'
  let acknowledgeBody: string | null = 'unset'
  let acknowledgeCount = 0

  await page.addInitScript(
    ({ token, expires }) => {
      sessionStorage.setItem('solaraim.access_token', token)
      sessionStorage.setItem('solaraim.expires_at', expires)
    },
    { token: accessToken, expires: expiresAt },
  )

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const method = request.method()
    const url = new URL(request.url())
    const path = url.pathname

    if (method === 'GET' && path === '/api/v1/auth/me') {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: userId,
          username: 'master',
          email: 'master@example.com',
          active: true,
          role: 'Administrator',
          must_change_password: false,
          permissions: [
            'view',
            'acknowledge_alerts',
            'resolve_alerts',
            'manage_maintenance',
            'toggle_monitored',
            'edit_configuration',
            'run_operations',
            'manage_users',
          ],
        }),
      })
      return
    }

    if (method === 'GET' && path === '/api/v1/plants') {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([
          {
            id: plantId,
            code: 'CMB',
            name: 'Colombo Rooftop',
            timezone: 'Asia/Colombo',
            active: true,
            source_key: 'mock',
          },
        ]),
      })
      return
    }

    if (method === 'GET' && path === `/api/v1/strings/${stringId}`) {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          id: stringId,
          inverter_id: '33333333-3333-4333-8333-333333333333',
          code: 'PV01',
          name: 'String 1',
          input_index: 1,
          mppt_group: 1,
          monitored: true,
          active: true,
        }),
      })
      return
    }

    const alert = {
      id: alertId,
      string_id: stringId,
      fingerprint: 'low_current',
      status,
      severity: 'high',
      first_detected_at: '2026-10-22T06:20:00Z',
      confirmed_at: '2026-10-22T06:30:00Z',
      last_seen_at: '2026-10-22T06:30:00Z',
      recovered_at: null,
      acknowledged_by: status === 'open' ? null : userId,
      acknowledged_at: status === 'open' ? null : '2026-10-22T06:40:00Z',
      resolved_by: null,
      resolved_at: null,
      resolution_note: null,
    }

    if (method === 'GET' && path === `/api/v1/plants/${plantId}/alerts`) {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: [alert], total: 1, limit: 200, offset: 0 }),
      })
      return
    }

    if (method === 'GET' && path === `/api/v1/alerts/${alertId}/notifications`) {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: [] }),
      })
      return
    }

    if (method === 'GET' && path === `/api/v1/alerts/${alertId}`) {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ...alert,
          timeline: [
            {
              id: '77777777-7777-4777-8777-777777777771',
              string_id: stringId,
              cycle_id: '22222222-2222-4222-8222-222222222222',
              observed_at: '2026-10-22T06:25:00Z',
              actual_current_a: 2.5,
              expected_current_a: 8,
              deviation_ratio: 0.31,
              irradiance_w_m2: 600,
              baseline_level: 'string',
              baseline_confidence: 'high',
              outcome: 'abnormal',
              fingerprint: 'low_current',
              ineligibility_reason: null,
              severity: 'high',
              evaluated_at: '2026-10-22T06:26:00Z',
            },
          ],
        }),
      })
      return
    }

    if (method === 'POST' && path === `/api/v1/alerts/${alertId}/acknowledge`) {
      acknowledgeCount += 1
      acknowledgeBody = request.postData()
      status = 'acknowledged'
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          ...alert,
          status: 'acknowledged',
          acknowledged_by: userId,
          acknowledged_at: '2026-10-22T06:40:00Z',
        }),
      })
      return
    }

    await route.fulfill({
      status: 404,
      contentType: 'application/json',
      body: JSON.stringify({
        error: { code: 'not_found', message: `unmocked ${method} ${path}` },
      }),
    })
  })

  await page.goto('/alerts')
  await expect(page.getByRole('heading', { name: 'Alerts' })).toBeVisible()
  await page.getByRole('link', { name: 'low_current' }).click()
  await expect(page).toHaveURL(new RegExp(`/alerts\\?alert=${alertId}$`))
  const detail = page.getByRole('dialog', { name: /Alert detail/ })
  await expect(detail).toBeVisible()
  await expect(detail.getByLabel('Alert status')).toHaveText('open')
  await detail.getByRole('button', { name: 'Acknowledge', exact: true }).click()
  await expect(detail.getByLabel('Alert status')).toHaveText('acknowledged')
  await expect.poll(() => acknowledgeCount).toBe(1)
  expect(acknowledgeBody).toBeNull()
})
