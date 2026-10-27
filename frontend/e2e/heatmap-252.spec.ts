import { expect, test } from '@playwright/test'
import { installPlant252, plant252 } from './fixtures/plant252.ts'

const evidenceDir = '../docs/evidence/ops-polish'
const total = plant252.inverterCount * plant252.stringsPerInverter

test.use({ viewport: { width: 1366, height: 768 } })

for (const scheme of ['light', 'dark'] as const) {
  test(`a 252-string plant fits the heatmap at 1366×768 without scrolling (${scheme})`, async ({ page }) => {
    await page.addInitScript(
      ({ value }) => {
        sessionStorage.setItem('solaraim.access_token', 'fixture-token')
        sessionStorage.setItem('solaraim.expires_at', '2099-01-01T00:00:00.000Z')
        localStorage.setItem('mantine-color-scheme-value', value)
      },
      { value: scheme },
    )
    await installPlant252(page)
    await page.goto('/inverters')

    const matrix = page.getByRole('group', { name: 'String matrix' })
    await expect(matrix).toBeVisible()
    const cells = matrix.locator('a.aim-cell')
    await expect(cells).toHaveCount(total)

    // Every cell is inside the viewport.
    const boxes = await cells.evaluateAll((nodes) =>
      nodes.map((node) => {
        const rect = node.getBoundingClientRect()
        return { left: rect.left, top: rect.top, right: rect.right, bottom: rect.bottom, width: rect.width, height: rect.height }
      }),
    )
    for (const box of boxes) {
      expect(box.left).toBeGreaterThanOrEqual(0)
      expect(box.top).toBeGreaterThanOrEqual(0)
      expect(box.right).toBeLessThanOrEqual(1366)
      expect(box.bottom).toBeLessThanOrEqual(768)
      expect(box.width).toBeGreaterThanOrEqual(12)
      expect(box.height).toBeGreaterThanOrEqual(12)
    }

    // Nothing on the way to the matrix scrolls, and the page itself does not scroll.
    const scrolling = await matrix.evaluate((node) => {
      const found: string[] = []
      for (let element: Element | null = node; element !== null; element = element.parentElement) {
        if (element.scrollHeight > element.clientHeight + 1 || element.scrollWidth > element.clientWidth + 1) {
          const style = getComputedStyle(element)
          const scrollsY = /(auto|scroll)/.test(style.overflowY) && element.scrollHeight > element.clientHeight + 1
          const scrollsX = /(auto|scroll)/.test(style.overflowX) && element.scrollWidth > element.clientWidth + 1
          if (scrollsY || scrollsX || element === document.documentElement) {
            found.push(`${element.tagName}.${element.className}`)
          }
        }
      }
      return found
    })
    expect(scrolling).toEqual([])

    // Labels: every inverter row label and every column number is shown in full at a readable size.
    const labels = await matrix.evaluate((node) => {
      const read = (selector: string) =>
        [...node.querySelectorAll<HTMLElement>(selector)].map((element) => ({
          text: element.textContent ?? '',
          size: Number.parseFloat(getComputedStyle(element).fontSize),
          clipped: element.scrollWidth > element.clientWidth + 1,
        }))
      return { rows: read('.aim-matrix-rowhead'), columns: read('.aim-matrix-colhead') }
    })
    expect(labels.rows).toHaveLength(plant252.inverterCount)
    for (const row of labels.rows) {
      expect(row.size).toBeGreaterThanOrEqual(11)
      expect(row.clipped).toBe(false)
    }
    const numbers = labels.columns.map((column) => column.text).filter((text) => /^\d+$/.test(text))
    expect(numbers).toEqual(Array.from({ length: plant252.stringsPerInverter }, (_, index) => String(index + 1)))
    for (const column of labels.columns) {
      expect(column.size).toBeGreaterThanOrEqual(10)
      expect(column.clipped).toBe(false)
    }

    await page.screenshot({ path: `${evidenceDir}/t4-heatmap-252-${scheme}.png` })
  })
}
