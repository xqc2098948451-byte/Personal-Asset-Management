import { expect, test } from '@playwright/test'
import { assertViewport, installReads } from './read-support'
import { clone, wire } from './fixtures/read'

const routes = ['overview', 'equity', 'bonds', 'gold', 'cash', 'history', 'settings'] as const
for (const route of routes) test(`batch visual ${route}: pending reads and unavailable responses remain recoverable`, async ({ page }, info) => {
  await installReads(page)
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/v1/**', async request => {
    await pending
    await request.fulfill({ status: 503, json: { code: 'READ_UNAVAILABLE' } })
  })
  await page.goto(`/${route}`)
  await expect(page.getByText('正在读取资料…', { exact: true }).first()).toBeVisible()
  await page.screenshot({ path: info.outputPath('loading-1440.png') })
  release()
  const alert = page.getByRole('alert').first()
  await expect(alert).toBeVisible()
  await expect(alert.getByRole('button', { name: '重试读取', exact: true })).toBeVisible()
  await assertViewport(page, 1440)
  await page.screenshot({ path: info.outputPath('error-1440.png') })
  await assertViewport(page, 390)
  await page.screenshot({ path: info.outputPath('error-390.png') })
})

test('batch visual large two-decimal monetary text stays readable without page overflow', async ({ page }, info) => {
  const overview = clone(wire.assets.overview), equity = clone(wire.assets.equity)
  const large = '987654321098765432109876543210.123456789'
  Object.assign(overview.data.personal_total, { value: large, state: 'EVALUATED', not_evaluated_reason: null })
  equity.data.holdings[0]!.total_cost = large
  Object.assign(equity.data.holdings[0]!.market_value, { value: large, state: 'EVALUATED', not_evaluated_reason: null })
  await installReads(page, { '/api/v1/overview/': overview, '/api/v1/equity/': equity })
  await page.goto('/overview')
  await expect(page.getByText('987,654,321,098,765,432,109,876,543,210.12', { exact: true })).toBeVisible()
  for (const width of [1440, 1280, 390]) { await assertViewport(page, width); await page.screenshot({ path: info.outputPath(`large-overview-${width}.png`) }) }
  await page.goto('/equity')
  const table = page.getByLabel('基金持仓明细', { exact: true })
  const row = table.locator('tbody tr').first()
  for (const width of [1440, 1280, 390]) {
    await assertViewport(page, width)
    for (const cell of [row.locator('.holding-cost-column'), row.locator('.holding-market-column')]) {
      await expect(cell).toBeVisible()
      await expect(cell).toHaveText('987654321098765432109876543210.12 元')
      expect(await cell.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
    }
    if (await table.evaluate(el => el.scrollWidth > el.clientWidth + 1)) {
      await table.focus(); await page.keyboard.press('ArrowRight')
      await expect.poll(() => table.evaluate(el => el.scrollLeft)).toBeGreaterThan(0)
    }
    await table.screenshot({ path: info.outputPath(`long-equity-table-${width}.png`) })
  }
})
