// UNVERIFIED: written but not executed (no Playwright browsers installed when authored).
// Run: VITE_USE_MOCK=1 npm run e2e   (the playwright webServer builds with the env var inherited).
import { expect, test } from '@playwright/test'

test('mock studio: create run, step, no console errors', async ({ page }) => {
  const errors: string[] = []
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()) })
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/')
  await expect(page.getByTestId('mock-banner')).toBeVisible()
  await page.getByTestId('create-run').click()
  await expect(page.getByTestId('tick')).toContainText('Tick 0')
  await page.getByTestId('step').click()
  await expect(page.getByTestId('tick')).toContainText('Tick 1')
  // WebGL scene when available (software GL may be absent), else the accessible table fallback.
  await expect(page.getByTestId('scene-region').or(page.getByTestId('zone-table'))).toBeVisible()
  expect(errors).toEqual([])
})
