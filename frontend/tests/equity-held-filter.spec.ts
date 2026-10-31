import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'

test('stock held-fund local bucket filters, ten rows and no archive column', async ({ page }, info) => {
  const equity = clone(wire.assets.equity), base = equity.data.holdings[0]!
  equity.data.holdings = Array.from({ length: 25 }, (_, i) => ({ ...clone(base), holding_id: `held-${i}`, asset_code: `HELD-${i.toString().padStart(2, '0')}`,
    classification: i < 12 ? 'sp500' : i < 19 ? 'nasdaq100' : 'china_low_vol_dividend' }))
  const reads: string[] = [], errors: string[] = []
  page.on('request', request => { if (request.url().includes('/api/v1/')) reads.push(request.url()) })
  page.on('pageerror', e => errors.push(e.message))
  await installReads(page, { '/api/v1/equity/': equity }); await page.goto('/equity')
  const table = page.locator('.holdings-table'), rows = table.locator('tbody tr')
  const choices = page.getByRole('group', { name: '持仓基金战略桶筛选' }), paging = page.getByLabel('持仓基金分页')
  await expect(rows).toHaveCount(10)
  await expect(table.getByRole('columnheader').first()).toHaveText('基金代码 / 名称')
  await expect(table.getByRole('columnheader', { name: '操作', exact: true })).toHaveCount(0)
  await expect(page.getByRole('button', { name: '归档', exact: true })).toHaveCount(0)
  const before = reads.length
  await paging.getByRole('button', { name: '下一页' }).click(); await expect(rows).toHaveCount(10)
  await expect(rows.first()).toContainText('HELD-10')
  await paging.getByRole('button', { name: '下一页' }).click(); await expect(rows).toHaveCount(5)
  await expect(paging.getByRole('button', { name: '下一页' })).toBeDisabled()
  await choices.getByRole('button', { name: '纳斯达克100' }).click(); await expect(rows).toHaveCount(7)
  await expect(rows.first()).toContainText('HELD-12')
  await choices.getByRole('button', { name: '中国低波红利' }).click(); await expect(rows).toHaveCount(6)
  await choices.getByRole('button', { name: '标普500', exact: true }).click(); await expect(rows).toHaveCount(10)
  await expect(paging).toContainText('第 1 页')
  expect(reads).toHaveLength(before)
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await expect.poll(() => choices.locator('button').evaluateAll(buttons => new Set(buttons.map(b => Math.round(b.getBoundingClientRect().y))).size)).toBe(1)
    await choices.scrollIntoViewIfNeeded()
    await page.screenshot({ path: info.outputPath(`stock-holdings-${width}.png`) })
  }
  expect(errors).toEqual([])
})

test('gold retains its existing archive control', async ({ page }) => {
  await installReads(page); await page.goto('/gold')
  await expect(page.locator('.holdings-table').getByRole('button', { name: '归档', exact: true })).toHaveCount(1)
})
