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
  const holdings = page.getByRole('list', { name: '基金持仓明细' })
  const row = holdings.getByRole('listitem').first()
  for (const width of [1440, 1280, 390]) {
    await assertViewport(page, width)
    if (width === 390) {
      const details = row.getByRole('button', { name: /^持仓详情/, expanded: false })
      if (await details.isVisible()) await details.click()
      await assertViewport(page, width)
    }
    for (const label of ['总成本', '当前市值']) {
      const cell = row.getByText(label, { exact: true }).locator('..').locator('dd')
      await expect(cell).toBeVisible()
      await expect(cell).toHaveText('987654321098765432109876543210.12 元')
      expect(await cell.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
    }
    expect(await holdings.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
    await holdings.screenshot({ path: info.outputPath(`long-equity-holdings-${width}.png`) })
  }
})

for (const [route, label, code] of [
  ['equity', '基金持仓明细', 'X'], ['gold', '基金持仓明细', 'GOLD-HELD'],
  ['bonds', '债券持仓明细', '999000'],
] as const) test(`${route} holding management fits without opening details or scrolling sideways`, async ({ page }) => {
  await installReads(page)
  await page.goto(`/${route}`)
  const holdings = page.getByRole('list', { name: label })
  const row = holdings.getByRole('listitem').first()
  for (const width of [963, 390, 320]) {
    await assertViewport(page, width)
    await row.scrollIntoViewIfNeeded()
    expect(await holdings.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
    const bounds = (await row.boundingBox())!
    const button = row.getByRole('button', { name: `管理持仓，${code}`, exact: true })
    await expect(button).toBeInViewport({ ratio: 1 })
    const box = (await button.boundingBox())!
    expect(box.x).toBeGreaterThanOrEqual(bounds.x)
    expect(box.x + box.width).toBeLessThanOrEqual(bounds.x + bounds.width)
    expect(await button.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
  }
})
