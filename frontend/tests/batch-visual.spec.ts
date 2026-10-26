import { expect, test } from '@playwright/test'
import { assertViewport, installReads } from './read-support'
import { clone, wire } from './fixtures/read'

const routes = ['overview', 'equity', 'bonds', 'gold', 'cash', 'risk', 'history', 'settings'] as const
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

test('batch visual long Chinese and large exact monetary text stay readable without page overflow', async ({ page }, info) => {
  const overview = clone(wire.assets.overview), equity = clone(wire.assets.equity)
  const large = '987654321098765432109876543210.123456789'
  overview.data.personal_total.value = large
  equity.data.holdings[0]!.asset_code = '经过授权的隔离测试用于检查非常长的中文基金名称与金融数字在较窄视口中是否保持完整可读且能够通过表格独立滚动查看'
  equity.data.holdings[0]!.total_cost = large
  await installReads(page, { '/api/v1/overview/': overview, '/api/v1/equity/': equity })
  await page.goto('/overview')
  await expect(page.getByText(large, { exact: true })).toBeVisible()
  for (const width of [1440, 1280, 390]) { await assertViewport(page, width); await page.screenshot({ path: info.outputPath(`large-overview-${width}.png`) }) }
  await page.goto('/equity')
  await expect(page.getByText(equity.data.holdings[0]!.asset_code, { exact: true })).toBeVisible()
  for (const width of [1440, 1280, 390]) {
    await assertViewport(page, width)
    const table = page.getByLabel('基金持仓明细', { exact: true })
    await table.focus(); await page.keyboard.press('ArrowRight')
    expect(await table.evaluate(el => el.scrollWidth > el.clientWidth)).toBe(true)
    await table.screenshot({ path: info.outputPath(`long-equity-table-${width}.png`) })
  }
})
