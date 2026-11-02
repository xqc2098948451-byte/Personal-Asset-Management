import { expect, test } from '@playwright/test'
import { assertViewport, installReads } from './read-support'

for (const route of ['equity', 'bonds', 'gold', 'cash']) test(`${route}: compact display preserves contextual actions and periodic reads`, async ({ page }, info) => {
  const writes: string[] = [], reads: string[] = []
  await installReads(page, { '/api/v1/bonds/market-data/': { schema_version: 'bond-market-read-v1', observed_at: '2026-10-31T06:00:00Z', data: { contracts: [], quote_count: 0, sources: [] } } })
  page.on('request', request => {
    if (!request.url().includes('/api/v1/')) return
    if (request.method() === 'GET') reads.push(new URL(request.url()).pathname)
    else writes.push(request.url())
  })
  await page.clock.install(); await page.goto('/' + route)
  await expect(page.locator('.metric-value').first()).toBeVisible()
  await expect(page.getByText('字段状态未提供', { exact: false })).toHaveCount(0)
  await expect(page.locator('summary').filter({ hasText: /估值与策略口径|^数据依据$|^技术依据$/ })).toHaveCount(0)
  await expect(page.locator('.metric-value .data-date')).toHaveCount(0)
  const before = reads.filter(path => path === `/api/v1/${route}/`).length
  await page.clock.fastForward(61_000)
  await expect.poll(() => reads.filter(path => path === `/api/v1/${route}/`).length).toBeGreaterThan(before)
  await expect(page.getByLabel('事实日期', { exact: true })).toHaveCount(0)
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await page.screenshot({ path: info.outputPath(`${route}-clean-${width}.png`), fullPage: false })
  }
  if (route === 'cash') await expect(page.getByRole('button', { name: '添加', exact: true }).first()).toBeVisible()
  else await expect(page.getByRole('button', { name: '添加', exact: true }).first()).toBeVisible()
  expect(writes).toEqual([])
})
