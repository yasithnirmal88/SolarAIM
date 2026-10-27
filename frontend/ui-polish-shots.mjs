import { mkdirSync } from 'node:fs'
import { chromium } from '@playwright/test'

const phase = process.argv[2]
if (phase !== 'before' && phase !== 'after') {
  console.error('usage: node ui-polish-shots.mjs before|after')
  process.exit(1)
}

const outDir = `/workspace/docs/evidence/ui-polish/${phase}`
mkdirSync(outDir, { recursive: true })

const plantId = '11111111-1111-4111-8111-111111111111'
const userId = '22222222-2222-4222-8222-222222222222'
const inv1 = '33333333-3333-4333-8333-333333333331'
const inv2 = '33333333-3333-4333-8333-333333333332'

function uuid(n) {
  return `55555555-5555-4555-8555-${String(n).padStart(12, '0')}`
}

const tones = [
  { ratio: 0.81, current: 8.4, monitored: true },
  { ratio: 0.81, current: 8.4, monitored: true },
  { ratio: 0.85, current: 8.4, monitored: true },
  { ratio: 0.45, current: 4.1, monitored: true },
  { ratio: 0.25, current: 2.1, monitored: true },
  { ratio: 0.75, current: 7.5, monitored: true },
  { ratio: 1.55, current: 12.4, monitored: true },
  { ratio: null, current: null, monitored: true },
  { ratio: 0.2, current: 1.6, monitored: false },
  { ratio: 0.92, current: 8.1, monitored: true },
  { ratio: 0.88, current: 7.9, monitored: true },
  { ratio: 0.7, current: 6.4, monitored: true },
]

function buildStrings(inverterId, prefix) {
  return tones.map((tone, index) => {
    const code = `PV${String(index + 1).padStart(2, '0')}`
    return {
      id: uuid(prefix + index + 1),
      inverter_id: inverterId,
      code,
      name: code,
      input_index: index + 1,
      mppt_group: Math.floor(index / 2) + 1,
      monitored: tone.monitored,
      active: true,
      tone,
    }
  })
}

const strings1 = buildStrings(inv1, 100)
const strings2 = buildStrings(inv2, 200)
const allStrings = [...strings1, ...strings2]
const stringById = new Map(allStrings.map((item) => [item.id, item]))

const observed = '2026-10-27T06:35:00.000Z'
const alerts = [
  {
    id: '44444444-4444-4444-8444-444444444441',
    string_id: strings1[4].id,
    fingerprint: 'low_current',
    status: 'open',
    severity: 'high',
    first_detected_at: '2026-10-27T05:40:00.000Z',
    confirmed_at: '2026-10-27T05:50:00.000Z',
    last_seen_at: '2026-10-27T06:30:00.000Z',
    recovered_at: null,
    acknowledged_by: null,
    acknowledged_at: null,
    resolved_by: null,
    resolved_at: null,
    resolution_note: null,
  },
  {
    id: '44444444-4444-4444-8444-444444444442',
    string_id: strings1[3].id,
    fingerprint: 'low_current',
    status: 'open',
    severity: 'medium',
    first_detected_at: '2026-10-27T05:20:00.000Z',
    confirmed_at: '2026-10-27T05:30:00.000Z',
    last_seen_at: '2026-10-27T06:20:00.000Z',
    recovered_at: null,
    acknowledged_by: null,
    acknowledged_at: null,
    resolved_by: null,
    resolved_at: null,
    resolution_note: null,
  },
  {
    id: '44444444-4444-4444-8444-444444444443',
    string_id: strings2[6].id,
    fingerprint: 'high_current',
    status: 'acknowledged',
    severity: 'low',
    first_detected_at: '2026-10-27T04:10:00.000Z',
    confirmed_at: '2026-10-27T04:20:00.000Z',
    last_seen_at: '2026-10-27T05:10:00.000Z',
    recovered_at: null,
    acknowledged_by: userId,
    acknowledged_at: '2026-10-27T05:12:00.000Z',
    resolved_by: null,
    resolved_at: null,
    resolution_note: null,
  },
]

const flags = [
  {
    string_id: strings1[4].id,
    fingerprint: 'zero_current',
    consecutive_count: 1,
    last_abnormal_cycle_id: '22222222-2222-4222-8222-222222222223',
    window_start: '2026-10-27T06:20:00.000Z',
    window_end: '2026-10-27T06:30:00.000Z',
  },
]

const me = {
  id: userId,
  username: 'chamika',
  email: 'chamika@example.com',
  active: true,
  role: 'Administrator',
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
  must_change_password: false,
}

const plantSummary = {
  id: plantId,
  code: 'vallibel-dolahena-plant-1',
  name: 'Vallibel Dolahena - Plant 1',
  timezone: 'Asia/Colombo',
  active: true,
  source_key: 'fake',
}

const plantDetail = {
  ...plantSummary,
  string_count: allStrings.length,
  monitored_count: allStrings.filter((item) => item.monitored).length,
  open_alert_count: alerts.filter((item) => item.status === 'open').length,
  last_cycle: {
    id: '22222222-2222-4222-8222-222222222223',
    status: 'succeeded',
    window_start: '2026-10-27T06:20:00.000Z',
    window_end: '2026-10-27T06:30:00.000Z',
  },
}

const reading = {
  observed_at: observed,
  active_power_kw: 6.79,
  daily_yield_kwh: 10.52,
  total_yield_kwh: 10390,
}

const hours = [6, 7, 8, 9, 10, 11, 12]
const plantReadings = {
  items: hours.map((hour, index) => ({
    observed_at: `2026-10-27T${String(hour).padStart(2, '0')}:30:00.000Z`,
    active_power_kw: [1.2, 3.4, 5.1, 6.4, 7.2, 6.9, 6.79][index],
    daily_yield_kwh: [0.4, 1.6, 3.4, 5.8, 8.1, 9.6, 10.52][index],
    total_yield_kwh: 10390,
  })),
  total: hours.length,
  limit: hours.length,
  offset: 0,
}

const environment = {
  items: [
    {
      observed_at: '2026-10-27T06:20:00.000Z',
      irradiance_w_m2: 760,
      ambient_temp_c: 30,
      module_temp_c: 44,
      wind_speed_ms: 2.1,
    },
    {
      observed_at: '2026-10-27T06:30:00.000Z',
      irradiance_w_m2: 810,
      ambient_temp_c: 31,
      module_temp_c: 46,
      wind_speed_ms: 2.4,
    },
  ],
  total: 2,
  limit: 2,
  offset: 0,
}

function pageOf(items) {
  return { items, total: items.length, limit: 200, offset: 0 }
}

function latestItems() {
  return allStrings
    .filter((item) => item.tone.current !== null && item.tone.ratio !== null)
    .map((item) => ({
      string_id: item.id,
      observed_at: observed,
      current_a: item.tone.current,
      voltage_v: 450,
      quality: 'valid',
      expected_current_a: item.tone.ratio === 0 ? null : Number((item.tone.current / item.tone.ratio).toFixed(2)),
      deviation_ratio: item.tone.ratio,
    }))
}

const inverters = [
  { id: inv1, plant_id: plantId, code: 'MDB1-INV-01', name: 'MDB1 inverter 1', logger_code: 'LOG-1', active: true },
  { id: inv2, plant_id: plantId, code: 'MDB1-INV-02', name: 'MDB1 inverter 2', logger_code: 'LOG-1', active: true },
]

const maintenance = [
  {
    id: '66666666-6666-4666-8666-666666666661',
    asset_type: 'string',
    asset_id: strings1[4].id,
    alert_id: alerts[0].id,
    title: 'Inspect string PV05 connectors',
    description: 'Low current confirmed on the last cycle.',
    assignee: 'chamika',
    status: 'open',
    created_at: '2026-10-27T06:00:00.000Z',
    updated_at: '2026-10-27T06:00:00.000Z',
    completion_note: null,
  },
  {
    id: '66666666-6666-4666-8666-666666666662',
    asset_type: 'inverter',
    asset_id: inv2,
    alert_id: null,
    title: 'Check inverter fan filter',
    description: null,
    assignee: null,
    status: 'in_progress',
    created_at: '2026-10-26T04:00:00.000Z',
    updated_at: '2026-10-27T02:00:00.000Z',
    completion_note: null,
  },
]

const config = {
  detection: [
    { key: 'low_current_ratio', value: 0.6 },
    { key: 'high_current_ratio', value: 1.4 },
    { key: 'low_current_high_severity_ratio', value: 0.5 },
    { key: 'eval_min_irradiance_w_m2', value: 200 },
  ],
  baseline: [
    { key: 'baseline_min_samples', value: 12 },
    { key: 'baseline_window_days', value: 60 },
  ],
  ingestion: [
    { key: 'cycle_interval_minutes', value: 10 },
    { key: 'max_string_current_a', value: 30 },
  ],
  notifications: [
    { key: 'min_severity', value: 'low' },
    { key: 'notify_recovery', value: false },
    { key: 'recipients', value: [] },
  ],
}

function filterAlerts(url) {
  const status = url.searchParams.get('status')
  const severity = url.searchParams.get('severity')
  return alerts.filter((item) => {
    if (status && item.status !== status) return false
    if (severity && item.severity !== severity) return false
    return true
  })
}

function json(route, body) {
  return route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify(body),
  })
}

const header = Buffer.from(JSON.stringify({ alg: 'none', typ: 'JWT' })).toString('base64url')
const payload = Buffer.from(JSON.stringify({ sub: userId })).toString('base64url')
const token = `${header}.${payload}.sig`

const browser = await chromium.launch()
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })
const page = await context.newPage()

await page.route('**/api/v1/**', async (route) => {
  const url = new URL(route.request().url())
  const path = url.pathname
  if (path === '/api/v1/auth/me') return json(route, me)
  if (path === '/api/v1/plants') return json(route, [plantSummary])
  if (path === `/api/v1/plants/${plantId}`) return json(route, plantDetail)
  if (path === `/api/v1/plants/${plantId}/plant-reading`) return json(route, reading)
  if (path === `/api/v1/plants/${plantId}/plant-readings`) return json(route, plantReadings)
  if (path === `/api/v1/plants/${plantId}/environment`) return json(route, environment)
  if (path === `/api/v1/plants/${plantId}/flags`) return json(route, pageOf(flags))
  if (path === `/api/v1/plants/${plantId}/alerts`) return json(route, pageOf(filterAlerts(url)))
  if (path === `/api/v1/plants/${plantId}/inverters`) return json(route, inverters)
  if (path === `/api/v1/plants/${plantId}/latest`) return json(route, pageOf(latestItems()))
  if (path === `/api/v1/plants/${plantId}/cycles`) {
    return json(route, pageOf([
      {
        id: plantDetail.last_cycle.id,
        source_key: 'fake',
        window_start: plantDetail.last_cycle.window_start,
        window_end: plantDetail.last_cycle.window_end,
        status: 'succeeded',
        received_count: 24,
        stored_count: 24,
        rejected_count: 0,
        error_summary: null,
      },
    ]))
  }
  if (path === `/api/v1/plants/${plantId}/maintenance`) return json(route, pageOf(maintenance))
  if (path === `/api/v1/inverters/${inv1}/strings`) return json(route, strings1.map(stripTone))
  if (path === `/api/v1/inverters/${inv2}/strings`) return json(route, strings2.map(stripTone))
  if (path === `/api/v1/inverters/${inv1}`) return json(route, inverters[0])
  if (path === `/api/v1/inverters/${inv2}`) return json(route, inverters[1])
  if (path.startsWith('/api/v1/strings/')) {
    const id = path.split('/').pop()
    const item = stringById.get(id)
    if (item) return json(route, stripTone(item))
  }
  if (path.startsWith('/api/v1/configuration/')) {
    const category = path.split('/').pop()
    return json(route, { category, items: config[category] ?? [] })
  }
  if (path === '/api/v1/operations/source-health') {
    return json(route, { ok: true, source_time: observed })
  }
  if (path === '/api/v1/users') {
    return json(route, [me])
  }
  if (path === '/api/v1/operations/asset-mappings') {
    return json(route, { confirmed: [], proposed: [] })
  }
  return json(route, {})
})

function stripTone(item) {
  const rest = { ...item }
  delete rest.tone
  return rest
}

async function shot(name) {
  await page.screenshot({ path: `${outDir}/${name}.png`, fullPage: true })
  console.log('saved', name)
}

await page.goto('http://localhost:5173/login')
await page.getByRole('heading', { name: 'Sign in' }).waitFor()
await shot('login')

await page.addInitScript(
  ({ access, expires, plant }) => {
    sessionStorage.setItem('solaraim.access_token', access)
    sessionStorage.setItem('solaraim.expires_at', expires)
    sessionStorage.setItem('solaraim.plant_id', plant)
  },
  { access: token, expires: '2026-10-28T00:00:00.000Z', plant: plantId },
)
await page.goto('http://localhost:5173/')
await page.getByText('6.79 kW').first().waitFor({ timeout: 20_000 })
await page.waitForTimeout(400)
await shot('overview')

await page.getByRole('link', { name: 'Heatmap' }).click()
await page.getByText('Latest reading').waitFor({ timeout: 20_000 })
const highTile = page.locator('[data-tone="high"]').first()
await highTile.hover()
await page.getByText('Expected current').waitFor()
await shot('heatmap')

await page.getByRole('link', { name: 'Alerts' }).click()
await page.getByRole('heading', { name: 'Alerts' }).waitFor()
await page.getByText('low_current').first().waitFor()
await shot('alerts')

await page.getByRole('link', { name: 'Flags' }).click()
await page.getByRole('heading', { name: 'Flags' }).waitFor()
await page.getByText('zero_current').waitFor()
await shot('flags')

await page.getByRole('link', { name: 'Maintenance' }).click()
await page.getByRole('heading', { name: 'Maintenance' }).waitFor()
await page.getByText('Inspect string PV05 connectors').waitFor()
await shot('maintenance')

const system = page.getByRole('button', { name: 'System', exact: true })
if (await system.count()) {
  await system.click()
  await page.getByRole('link', { name: 'Settings' }).click()
} else {
  await page.getByRole('link', { name: 'Settings' }).click()
}
await page.getByRole('heading', { name: 'Settings' }).waitFor()
await page.getByText('low_current_ratio').first().waitFor()
await shot('system')

await browser.close()
console.log('done', phase)
