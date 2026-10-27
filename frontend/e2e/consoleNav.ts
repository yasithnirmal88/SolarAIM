import type { Page } from '@playwright/test'

export async function openSystem(page: Page): Promise<void> {
  await page.getByRole('button', { name: 'System', exact: true }).click()
}

export async function openAccount(page: Page): Promise<void> {
  await page.getByRole('button', { name: /Account menu/ }).click()
}
