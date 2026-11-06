import { expect, test } from '@playwright/test'
import { assertViewport, installReads } from './read-support'
import { quotedBonds } from './fixtures/bond-quotes'
import { clone } from './fixtures/read'

test('quotes have local maturity/type/yield filters, ten rows and no disclosure panel', async ({ page }, info) => {
  const quote = quotedBonds(), base = clone(quote.data[0]!)
  quote.data = Array.from({ length: 15 }, (_, i) => ({ ...clone(base), instrument_code: `TEST${i.toString().padStart(2, '0')}`,
    type: i < 5 ? 'TREASURY' : 'CDB', remaining_maturity: i < 10 ? '2.0000' : '9.5000',
    client_buy_ytm: { ...clone(base.client_buy_ytm), value: i === 14 ? null : `0.0${i % 3 + 1}` } }))
  quote.pagination.count = 15
  const requests: string[] = []
  page.on('request', r => { if (r.url().includes('/api/v1/')) requests.push(r.url()) })
  await installReads(page, { '/api/v1/bonds/quotes/?limit=50&offset=0': quote }); await page.goto('/bonds')
  const rows = page.locator('.quotes-table tbody tr')
  await expect(rows).toHaveCount(10)
  await expect(page.getByRole('heading', { name: '已采集债券资料' })).toHaveCount(0)
  expect(requests.some(r => r.includes('/bonds/market-data/'))).toBe(false)
  await page.getByLabel('债券报价分页').getByRole('button', { name: '下一页' }).click(); await expect(rows).toHaveCount(5)
  await page.getByLabel('债券报价类型', { exact: true }).selectOption('CDB')
  await page.getByLabel('债券剩余期限', { exact: true }).selectOption('ONE_TO_THREE'); await expect(rows).toHaveCount(5)
  const header = page.locator('.quotes-table').getByRole('columnheader', { name: /客户买入 YTM/ })
  await expect(header).toHaveAttribute('aria-sort', 'none')
  await header.getByRole('button').click(); await expect(header).toHaveAttribute('aria-sort', 'ascending')
  await expect(rows.first()).toContainText('TEST06')
  await header.getByRole('button').focus(); await page.keyboard.press('Enter')
  await expect(header).toHaveAttribute('aria-sort', 'descending'); await expect(rows.first()).toContainText('TEST05')
  await expect(page.locator('.quotes-table').getByRole('columnheader', { name: /客户卖出/ })).toHaveCount(0)
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await page.getByRole('group', { name: '债券报价筛选' }).scrollIntoViewIfNeeded()
    await page.screenshot({ path: info.outputPath(`bonds-filters-${width}.png`) })
    if (width === 390) {
      await header.scrollIntoViewIfNeeded()
      await page.screenshot({ path: info.outputPath('bonds-buy-ytm-390.png') })
    }
  }
})
