import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'
import goldPool from '../../backend/tests/fixtures/gold-fund-pool-v1.json' with { type: 'json' }

for (const [route, code, name] of [
  ['equity', '017641', '摩根标普500指数(QDII)人民币A'],
  ['gold', '000307', '易方达黄金ETF联接A'],
] as const) {
  test(`${route} holding names and two-decimal floating return`, async ({ page }) => {
    const data = clone(route === 'equity' ? wire.assets.equity : wire.assets.gold)
    const rows = 'holdings' in data.data ? data.data.holdings : data.data.funds
    const row = rows[0]!
    row.asset_code = code
    Object.assign(row.unrealized_return, { value: '-0.0382777777777777777777777777777777', state: 'EVALUATED', not_evaluated_reason: null })
    Object.assign(data.data.unrealized_return, { value: '0.0406326530612244897959183673469', state: 'EVALUATED', not_evaluated_reason: null })
    const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
    await installReads(page, { [`/api/v1/${route}/`]: data, '/api/v1/gold/fund-pool/?kind=quarter': goldPool }); await page.goto(`/${route}`)
    const table = page.locator('.holdings-table')
    await expect(table.getByRole('rowheader').first()).toContainText(code)
    await expect(table.getByRole('rowheader').first()).toContainText(name)
    await expect(table.getByRole('columnheader', { name: '浮动收益率' })).toBeVisible()
    await expect(table.locator('tbody tr').first().getByRole('cell', { name: '-3.83 %', exact: true })).toBeVisible()
    const summary = page.locator('.metric-value').filter({ has: page.getByText('浮动收益率', { exact: true }) })
    if (route === 'equity') await expect(summary.locator('[data-metric-value]')).toHaveText('4.06')
    else await expect(summary).toHaveCount(0)
    for (const width of [1440, 390]) {
      await assertViewport(page, width)
      await table.scrollIntoViewIfNeeded()
      await expect(table.getByRole('rowheader').first()).toContainText(name)
    }
    expect(errors).toEqual([])
  })
}
