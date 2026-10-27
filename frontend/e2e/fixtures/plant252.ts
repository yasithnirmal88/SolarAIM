import type { Page, Route } from '@playwright/test'

/**
 * Test/demo fixture only: a 252-string plant (9 inverters × 28 strings) served
 * through Playwright route mocks. It never touches a database or the real API.
 * Deviations are deterministic so the screenshot is stable.
 */
export const plant252 = {
  plantId: '25200000-0000-4000-8000-000000000000',
  inverterCount: 9,
  stringsPerInverter: 28,
}

const pad = (value: number, size = 2) => String(value).padStart(size, '0')
const inverterId = (i: number) => `25200000-0000-4000-8000-0000000001${pad(i)}`
const stringId = (i: number, s: number) => `25200000-0000-4000-8000-0000000${pad(i)}${pad(s, 3)}`

/** Deterministic ratio: most strings near 1.0, a few low, zero, high or missing. */
function ratioFor(i: number, s: number): number | null {
  const n = i * 31 + s * 7
  if (n % 97 === 0) return null
  if (n % 53 === 0) return 0
  if (n % 41 === 0) return 0.45
  if (n % 29 === 0) return 0.72
  if (n % 67 === 0) return 1.5
  return 0.9 + ((n % 20) / 100)
}

export async function installPlant252(page: Page): Promise<void> {
  const { plantId, inverterCount, stringsPerInverter } = plant252
  const now = new Date()
  now.setUTCSeconds(0, 0)
  const observedAt = now.toISOString()
  const inverters = Array.from({ length: inverterCount }, (_, index) => {
    const i = index + 1
    return {
      id: inverterId(i),
      plant_id: plantId,
      code: `inv-${pad(i)}`,
      name: `INV-${pad(i)}`,
      logger_code: 'demo',
      active: true,
    }
  })
  const stringsOf = (i: number) =>
    Array.from({ length: stringsPerInverter }, (_, index) => {
      const s = index + 1
      return {
        id: stringId(i, s),
        inverter_id: inverterId(i),
        code: `PV${pad(s)}`,
        name: `PV${pad(s)}`,
        input_index: s,
        mppt_group: Math.ceil(s / 2),
        monitored: !(i === 9 && s === 28),
        active: true,
      }
    })
  const snapshotItems = inverters.flatMap((_, index) => {
    const i = index + 1
    return stringsOf(i).flatMap((item, sIndex) => {
      const ratio = ratioFor(i, sIndex + 1)
      if (ratio === null) return []
      const expected = 9.2
      return [
        {
          string_id: item.id,
          observed_at: observedAt,
          current_a: Math.round(expected * ratio * 100) / 100,
          voltage_v: 742.5,
          quality: 'ok',
          expected_current_a: expected,
          deviation_ratio: ratio,
        },
      ]
    })
  })
  const json = (route: Route, body: unknown) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) })
  const emptyPage = { items: [], total: 0, limit: 200, offset: 0 }

  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url())
    const path = url.pathname
    if (route.request().method() !== 'GET') {
      await route.fulfill({ status: 403, contentType: 'application/json', body: '{"error":{"code":"forbidden","message":"fixture is read-only"}}' })
      return
    }
    if (path === '/api/v1/auth/me') {
      return json(route, {
        id: '25200000-0000-4000-8000-00000000000a',
        username: 'demo-viewer',
        email: null,
        active: true,
        role: 'Viewer',
        must_change_password: false,
        permissions: ['view'],
      })
    }
    if (path === '/api/v1/plants') {
      return json(route, [
        { id: plantId, code: 'demo-252', name: 'Demo plant · 252 strings', timezone: 'Asia/Colombo', active: true, source_key: 'mock' },
      ])
    }
    if (path === `/api/v1/plants/${plantId}`) {
      return json(route, {
        id: plantId,
        code: 'demo-252',
        name: 'Demo plant · 252 strings',
        timezone: 'Asia/Colombo',
        active: true,
        source_key: 'mock',
        string_count: 252,
        monitored_count: 251,
        open_alert_count: 0,
        last_cycle: { id: '25200000-0000-4000-8000-0000000000c1', status: 'succeeded', window_start: observedAt, window_end: observedAt },
      })
    }
    if (path === `/api/v1/plants/${plantId}/inverters`) return json(route, inverters)
    const stringsMatch = /^\/api\/v1\/inverters\/([^/]+)\/strings$/.exec(path)
    if (stringsMatch) {
      const index = inverters.findIndex((inverter) => inverter.id === stringsMatch[1])
      return json(route, index < 0 ? [] : stringsOf(index + 1))
    }
    if (path === `/api/v1/plants/${plantId}/string-snapshot` || path === `/api/v1/plants/${plantId}/latest`) {
      return json(route, {
        state: 'live',
        reason: null,
        as_of: observedAt,
        latest_observed_at: observedAt,
        latest_irradiance_w_m2: 820,
        items: snapshotItems,
        total: snapshotItems.length,
        limit: 500,
        offset: 0,
      })
    }
    if (path === '/api/v1/configuration/detection') {
      return json(route, {
        category: 'detection',
        items: [
          { key: 'low_current_ratio', value: 0.6 },
          { key: 'high_current_ratio', value: 1.4 },
          { key: 'low_current_high_severity_ratio', value: 0.5 },
          { key: 'zero_current_a', value: 0.2 },
          { key: 'cycle_interval_minutes', value: 10 },
          { key: 'stale_tolerance_minutes', value: 15 },
        ],
      })
    }
    if (path === `/api/v1/plants/${plantId}/environment`) {
      return json(route, {
        items: [{ observed_at: observedAt, irradiance_w_m2: 820, ambient_temp_c: 30.5, module_temp_c: 47.2, wind_speed_ms: 2.1 }],
        total: 1,
        limit: 2000,
        offset: 0,
      })
    }
    if (path === `/api/v1/plants/${plantId}/plant-reading`) {
      return json(route, { observed_at: observedAt, active_power_kw: 1480.2, daily_yield_kwh: 6120.4, total_yield_kwh: 2_100_000 })
    }
    if (path === '/api/v1/operations/source-health') return json(route, { ok: true, source_time: observedAt })
    if (path === `/api/v1/plants/${plantId}/cycles`) {
      return json(route, {
        items: [
          {
            id: '25200000-0000-4000-8000-0000000000c1',
            source_key: 'mock',
            window_start: observedAt,
            window_end: observedAt,
            started_at: observedAt,
            finished_at: observedAt,
            status: 'succeeded',
            readings_received: 252,
            readings_stored: 252,
            readings_rejected: 0,
            error_summary: null,
          },
        ],
        total: 1,
        limit: 50,
        offset: 0,
      })
    }
    // Flags, alerts and any other list: empty page.
    return json(route, emptyPage)
  })
}
