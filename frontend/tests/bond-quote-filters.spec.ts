import { expect, test } from '@playwright/test'
import { assertViewport, installReads } from './read-support'
import { quotedBonds } from './fixtures/bond-quotes'
import { clone } from './fixtures/read'

test('quotes have local filters, sortable buy YTM and DV01 headers, and ten rows', async ({ page }, info) => {
  const quote = quotedBonds(), base = clone(quote.data[0]!)
  quote.data = Array.from({ length: 15 }, (_, i) => ({ ...clone(base), instrument_code: `TEST${i.toString().padStart(2, '0')}`,
    type: i < 5 ? 'TREASURY' : 'CDB', remaining_maturity: i < 10 ? '2.0000' : '9.5000',
    client_buy_ytm: { ...clone(base.client_buy_ytm), value: i === 14 ? null : `0.0${i % 3 + 1}`,
      dv01_per_100: i === 14 ? null : `0.${i.toString().padStart(2, '0')}` } }))
  quote.pagination.count = 15
  const requests: string[] = []
  page.on('request', r => { if (r.url().includes('/api/v1/')) requests.push(r.url()) })
  await installReads(page, { '/api/v1/bonds/quotes/?limit=50&offset=0': quote }); await page.goto('/bonds')
  await page.getByRole('tab', { name: '行情', exact: true }).click()
  await expect(page.getByText('农业银行 · 债市宝', { exact: true })).toHaveCount(0)
  await expect(page.locator('.quote-meta')).toContainText('本页报价业务日')
  const rows = page.locator('.quotes-table tbody tr')
  await expect(rows).toHaveCount(10)
  await expect(page.getByRole('heading', { name: '已采集债券资料' })).toHaveCount(0)
  expect(requests.some(r => r.includes('/bonds/market-data/'))).toBe(false)
  await page.getByLabel('债券报价分页').getByRole('button', { name: '下一页' }).click(); await expect(rows).toHaveCount(5)
  const types = page.getByRole('group', { name: '债券报价类型', exact: true })
  const terms = page.getByRole('group', { name: '债券剩余期限', exact: true })
  await types.getByRole('button', { name: '国家开发银行债' }).click()
  await terms.getByRole('button', { name: '1年以上至3年' }).click(); await expect(rows).toHaveCount(5)
  const header = page.locator('.quotes-table').getByRole('columnheader', { name: /客户买入 YTM/ })
  await expect(header).toHaveAttribute('aria-sort', 'none')
  await header.getByRole('button').click(); await expect(header).toHaveAttribute('aria-sort', 'ascending')
  await expect(rows.first()).toContainText('TEST06')
  await header.getByRole('button').focus(); await page.keyboard.press('Enter')
  await expect(header).toHaveAttribute('aria-sort', 'descending'); await expect(rows.first()).toContainText('TEST05')
  const dv01Header = page.locator('.quotes-table').getByRole('columnheader', { name: /DV01/ })
  await dv01Header.getByRole('button').click()
  await expect(dv01Header).toHaveAttribute('aria-sort', 'ascending')
  await expect(header).toHaveAttribute('aria-sort', 'none')
  await expect(rows.first()).toContainText('TEST05')
  await dv01Header.getByRole('button').focus(); await page.keyboard.press('Space')
  await expect(dv01Header).toHaveAttribute('aria-sort', 'descending')
  await expect(rows.first()).toContainText('TEST09')
  await expect(page.locator('.quotes-table').getByRole('columnheader', { name: /客户卖出/ })).toHaveCount(0)
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await page.getByRole('group', { name: '债券报价筛选' }).scrollIntoViewIfNeeded()
    if (width === 1440) {
      for (const column of [2,3,10]) {
        const cell = rows.first().locator('td:nth-child(' + column + ')')
        await expect(cell).toHaveCSS('white-space','nowrap')
        expect(await cell.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
      }
    }
    const typeRow = (await types.boundingBox())!, termRow = (await terms.boundingBox())!
    expect(termRow.y).toBeGreaterThanOrEqual(typeRow.y + typeRow.height)
    expect(Math.abs(typeRow.x - termRow.x)).toBeLessThan(1)
    for (const row of [types, terms]) {
      const offsets = await row.getByRole('button').evaluateAll(buttons => buttons.map(button => button.getBoundingClientRect().top))
      expect(new Set(offsets).size).toBe(1)
    }
    await page.screenshot({ path: info.outputPath(`bonds-filters-${width}.png`) })
    if (width === 390) {
      expect(await terms.evaluate(el => el.scrollWidth)).toBeGreaterThan(await terms.evaluate(el => el.clientWidth))
      const scroll = page.getByLabel('债券公开报价', { exact: true })
      const nameHeader = scroll.getByRole('columnheader', { name: '名称 / 代码' })
      await expect(nameHeader).toBeVisible()
      // Narrow quote rows are two-column cards. Sorting stays in the existing header.
      expect(await scroll.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
      await expect(rows.first()).toHaveCSS('display', 'grid')
      await expect(page.getByLabel('债券指标排序')).toHaveCount(0)
      await expect(dv01Header).toBeInViewport()
      await dv01Header.getByRole('button').click()
      await expect(dv01Header).toHaveAttribute('aria-sort', 'ascending')
      await expect(rows.first()).toContainText('TEST05')
      await page.screenshot({ path: info.outputPath('bonds-dv01-390.png') })
      await dv01Header.getByRole('button').click()
      await expect(rows.first()).toContainText('TEST09')
      const codeSort = nameHeader.getByRole('button', { name: '按债券代码排序' })
      await expect(codeSort).toBeVisible()
      await codeSort.click()
      await expect(nameHeader).toHaveAttribute('aria-sort', 'ascending')
      await expect(dv01Header).toHaveAttribute('aria-sort', 'none')
      await expect(rows.first()).toContainText('TEST05')
    }
  }
})
