// Dashboard screenshots for the Northbound demo evidence. Uses the Playwright that
// frontend/ already installs (npm ci); nothing else is installed.
//   $env:SHOT_PASSWORD = <master password>; node northbound-sim/scripts/shots.mjs http://localhost:8891 docs/evidence/northbound-sim/screens
// The password comes from the environment and is never written anywhere.
import { mkdirSync } from 'node:fs'
import { createRequire } from 'node:module'

const require = createRequire(new URL('../../frontend/package.json', import.meta.url))
const { chromium } = require('@playwright/test')

const base = (process.argv[2] ?? 'http://localhost:8891').replace(/\/$/, '')
const outDir = process.argv[3] ?? 'docs/evidence/northbound-sim/screens'
const prefix = process.env.SHOT_PREFIX ?? ''
const pages = (process.env.SHOT_PAGES ?? 'overview:/,heatmap:/inverters,ingestion:/ingestion,asset-mappings:/asset-mappings')
  .split(',').map((item) => item.split(':'))
const password = process.env.SHOT_PASSWORD
if (!password) throw new Error('SHOT_PASSWORD is not set')
mkdirSync(outDir, { recursive: true })

const browser = await chromium.launch()
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
const page = await context.newPage()
const problems = []
page.on('response', (r) => { if (r.status() >= 400) problems.push(`${r.status()} ${new URL(r.url()).pathname}`) })

await page.goto(`${base}/login`)
await page.getByLabel('Username').fill(process.env.SHOT_USER ?? 'master')
await page.getByLabel('Password').fill(password)
await page.getByRole('button', { name: 'Sign in' }).click()
await page.waitForURL((url) => !url.pathname.startsWith('/login'), { timeout: 30000 })

for (const [name, path] of pages) {
  const started = Date.now()
  await page.goto(`${base}${path}`)
  await page.waitForLoadState('networkidle', { timeout: 120000 }).catch(() => undefined)
  await page.waitForTimeout(1500)
  const file = `${outDir}/${prefix}${name}.png`
  await page.screenshot({ path: file, fullPage: true })
  console.log(`${file} (${((Date.now() - started) / 1000).toFixed(1)}s)`)
}
console.log(problems.length ? `HTTP >= 400: ${[...new Set(problems)].join(', ')}` : 'no HTTP errors')
await browser.close()
