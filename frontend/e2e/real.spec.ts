// Real-API e2e: Vite dev server (proxy /v1) + `energytwin serve` (see playwright.config.ts).
// Screenshots go to <repo>/runs/ui-smoke/ (git-ignored).
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

const SHOTS = '../runs/ui-smoke'
const watchErrors = (page: Page) => {
  const errors: string[] = []
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()) })
  page.on('pageerror', (e) => errors.push(e.message))
  return errors
}
const tick = async (page: Page) => Number(/Tick (\d+)/.exec(await page.getByTestId('tick').innerText())![1])
const hasGl = (page: Page) => page.evaluate(() => !!document.createElement('canvas').getContext('webgl2'))

async function createSummerFixed(page: Page) {
  await page.goto('/')
  await expect(page.getByTestId('mock-banner')).toHaveCount(0)
  await page.getByTestId('scenario-select').selectOption({ index: 0 })
  await expect(page.getByTestId('season')).toHaveText('summer')
  await page.getByTestId('controller-select').selectOption('fixed')
  await page.getByTestId('create-run').click()
  await expect(page.getByTestId('tick')).toContainText('Tick 0')
}

test('real API: run, step, select, fault, compare', async ({ page }) => {
  const errors = watchErrors(page)
  await createSummerFixed(page)
  const webgl = await hasGl(page)
  for (let i = 0; i < 4; i++) await page.getByTestId('step').click()
  await expect.poll(() => tick(page)).toBe(4)

  // Select a zone: accessible table when WebGL is off, otherwise click the 3D floor (see WebGL test).
  if (!webgl) {
    await page.getByTestId('select-zone-office').click()
  } else {
    const label = page.getByTestId('zone-label-office')
    if (await label.count()) await label.first().click()
    else await page.getByTestId('overlay-temperature').click()
  }
  if (!(await page.getByTestId('inspector-zone').count())) await clickFloors(page)
  const insp = page.getByTestId('inspector-zone')
  await expect(insp).toBeVisible()
  const t4 = await page.getByTestId('t-truth').innerText()
  await page.getByTestId('step').click()
  await expect.poll(() => tick(page)).toBe(5)
  await expect(page.getByTestId('t-truth')).not.toHaveText(t4)

  // Fault: offset on the selected zone's sensor; observed must differ from truth.
  await page.getByTestId('tab-faults').click()
  const zoneId = (await insp.locator('h3').innerText()).replace('Zone ', '')
  await page.getByTestId('fault-sensor').selectOption(`${zoneId}.temperature_c`)
  await page.getByTestId('fault-kind').selectOption('offset')
  await page.getByTestId('fault-start').fill('5')
  await page.getByTestId('fault-duration').fill('10')
  await page.getByTestId('fault-value').fill('3')
  await page.getByTestId('fault-submit').click()
  await expect(page.getByTestId('error')).toHaveCount(0)
  await page.getByTestId('step').click()
  await expect.poll(() => tick(page)).toBe(6)
  const truth = parseFloat(await page.getByTestId('t-truth').innerText())
  const observed = parseFloat(await page.getByTestId('t-observed').innerText())
  expect(observed - truth).toBeGreaterThan(2.5)

  await page.getByTestId('tab-compare').click()
  await page.getByTestId('load-summaries').click()
  await expect(page.locator('[data-testid^="compare-row-"]')).toHaveCount(1)
  await expect(page.locator('[data-testid^="compare-row-"]').first()).toContainText('fixed')
  await expect(page.locator('[data-testid^="compare-row-"]').first()).not.toContainText('not loaded')
  await page.screenshot({ path: `${SHOTS}/real-run-fault-compare.png`, fullPage: true })
  expect(errors).toEqual([])
})

test('real API: models listed and ML controller selection reaches the run', async ({ page }) => {
  const errors = watchErrors(page)
  await page.goto('/')
  await page.getByTestId('controller-select').selectOption('linear')
  await expect(page.getByTestId('models-status')).toContainText('model(s) available')
  const opts = await page.getByTestId('model-select').locator('option').allInnerTexts()
  expect(opts.some((o) => o.startsWith('linear-'))).toBe(true)
  await page.getByTestId('model-select').selectOption({ index: 1 })
  await page.getByTestId('create-run').click()
  await expect(page.getByTestId('tick')).toContainText('Tick 0')
  await page.getByTestId('step').click()
  await expect(page.getByTestId('decision')).toContainText('linear')
  await page.screenshot({ path: `${SHOTS}/real-ml-model.png`, fullPage: true })
  expect(errors).toEqual([])
})

test('real API: ML controller without a model shows the backend error', async ({ page }) => {
  await page.goto('/')
  await page.getByTestId('controller-select').selectOption('rf')
  await page.getByTestId('create-run').click()
  await expect(page.getByTestId('error')).toContainText('needs a models directory')
  await expect(page.getByTestId('tick')).toContainText('Tick -')
})

async function clickFloors(page: Page) {
  const box = (await page.getByTestId('scene-region').boundingBox())!
  for (let fy = 0.3; fy <= 0.8; fy += 0.1) {
    for (let fx = 0.2; fx <= 0.8; fx += 0.1) {
      await page.mouse.click(box.x + box.width * fx, box.y + box.height * fy)
      if (await page.getByTestId('inspector-zone').count()) return
    }
  }
}

test('WebGL: R3F canvas renders non-blank pixels and a floor click selects a zone', async ({ page }) => {
  const errors = watchErrors(page)
  await page.goto('/')
  test.skip(!(await hasGl(page)), 'WebGL2 unavailable in this headless Chromium (even with swiftshader flags)')
  await createSummerFixed(page)
  const canvas = page.locator('canvas').first()
  await expect(canvas).toBeVisible()
  await page.waitForTimeout(1000)
  const shot = await canvas.screenshot({ path: `${SHOTS}/webgl-canvas.png` })
  const b64 = shot.toString('base64')
  const distinct = await page.evaluate(async (src) => {
    const img = new Image(); img.src = `data:image/png;base64,${src}`; await img.decode()
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height
    const g = c.getContext('2d')!; g.drawImage(img, 0, 0)
    const d = g.getImageData(0, 0, c.width, c.height).data
    const set = new Set<number>()
    for (let i = 0; i < d.length; i += 4 * 97) set.add((d[i] << 16) | (d[i + 1] << 8) | d[i + 2])
    return set.size
  }, b64)
  expect(distinct).toBeGreaterThan(5)
  await clickFloors(page)
  await expect(page.getByTestId('inspector-zone')).toBeVisible()
  await page.waitForTimeout(800)
  await canvas.screenshot({ path: `${SHOTS}/webgl-canvas-zone-selected.png` })
  expect(errors).toEqual([])
})
