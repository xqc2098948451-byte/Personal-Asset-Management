import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'
import { summaryFixture } from '../src/features/fund-fees/summary-fixtures'

test('comprehensive fee sorting works with pagination, filtering and narrow viewports', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  const pool = clone(wire.assets.pool), template = pool.data.members.find(row => row.currency === 'CNY')!
  pool.data.members = Array.from({ length: 14 }, (_, index) => ({ ...clone(template),
    share_code: String(500000 + index), target_index: 'sp500', purchase_status: index % 2 ? 'LIMITED' : 'OPEN',
  })) as typeof pool.data.members
  await installReads(page, { '/api/v1/equity/fund-pool/': pool })
  await page.route('**/api/v1/fund-product-summary/**', async route => {
    const code = new URL(route.request().url()).searchParams.get('code')!
    const rate = ({ '500000': '10', '500001': '2', '500002': null, '500013': '0' } as Record<string, string | null>)[code]
    await route.fulfill({ json: { schema_version: 'fund-product-summary-v1',
      data: { code, summary: { ...summaryFixture(), code, comprehensive_rate: rate === undefined ? '0.66' : rate }, issue: null } } })
  })
  await page.goto('/equity')
  const table = page.locator('.pool-table'), rows = table.locator('tbody tr'), order = page.getByLabel('基金池费率排序')
  await expect(rows).toHaveCount(10)
  await order.selectOption('ASC')
  await expect(rows.first().getByRole('rowheader')).toContainText('500013')
  await page.getByLabel('基金池分页').getByRole('button', { name: '下一页', exact: true }).click()
  await expect(rows.last().getByRole('rowheader')).toContainText('500002')
  await order.selectOption('DESC')
  await expect(rows.first().getByRole('rowheader')).toContainText('500000')
  await expect(page.getByLabel('基金池分页')).toContainText('第 1 页')
  await page.getByLabel('基金池申购状态').selectOption('LIMITED')
  await expect(rows).toHaveCount(7)
  await expect(rows.first().getByRole('rowheader')).toContainText('500001')
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await page.getByRole('group', { name: '基金池筛选', exact: true }).scrollIntoViewIfNeeded()
    await page.screenshot({ path: info.outputPath(`fee-sort-${width}.png`), animations: 'disabled' })
  }
  expect(errors).toEqual([])
})
