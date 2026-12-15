import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'
import goldPool from '../../backend/tests/fixtures/gold-fund-pool-v1.json' with { type: 'json' }

for (const [route, code, name] of [
  ['equity', '017641', '摩根标普500指数(QDII)人民币A'],
  ['gold', '000307', '易方达黄金ETF联接A'],
] as const) {
  test(`${route} holding names and two-decimal floating return`, async ({ page }, info) => {
    const data = clone(route === 'equity' ? wire.assets.equity : wire.assets.gold)
    const rows = 'holdings' in data.data ? data.data.holdings : data.data.funds
    const row = rows[0]!
    row.asset_code = code
    Object.assign(row.unrealized_return, { value: '-0.0382777777777777777777777777777777', state: 'EVALUATED', not_evaluated_reason: null })
    Object.assign(data.data.unrealized_return, { value: '0.0406326530612244897959183673469', state: 'EVALUATED', not_evaluated_reason: null })
    const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
    await installReads(page, { [`/api/v1/${route}/`]: data, '/api/v1/gold/fund-pool/?kind=quarter': goldPool }); await page.goto(`/${route}`)
    const holdings = page.getByRole('list', { name: '基金持仓明细' })
    const identity = holdings.getByRole('listitem').first().locator('.holding-identity')
    await expect(identity).toContainText(code)
    await expect(identity).toContainText(name)
    const returns = holdings.getByText('浮动收益率', { exact: true }).first().locator('..').locator('dd')
    await expect(returns).toHaveText('-3.83 %')
    const summary = page.locator('.metric-value').filter({ has: page.getByText('浮动收益率', { exact: true }) })
    await expect(summary.locator('[data-metric-value]')).toHaveText('4.06')
    await expect(summary.locator('[data-metric-value]')).toHaveCSS('color', 'rgb(15, 118, 110)')
    const market = holdings.locator('.holding-market-value').first()
    for (const theme of ['light', 'dark']) {
      if (theme === 'dark') await page.getByRole('button', { name: '深色模式' }).click()
      await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
      await expect(market).toHaveCSS('font-size', route === 'equity' ? '15px' : '13px')
      await expect(market).toHaveCSS('font-weight', route === 'equity' ? '650' : '500')
      await expect(market).toHaveCSS('font-variant-numeric', 'tabular-nums')
      await holdings.screenshot({ path: info.outputPath(`${route}-holdings-${theme}.png`) })
    }
    await page.getByRole('button', { name: '深色模式' }).click()
    for (const width of [1440, 390]) {
      await assertViewport(page, width)
      await identity.scrollIntoViewIfNeeded()
      await expect(identity).toContainText(name)
    }
    expect(errors).toEqual([])
  })
}
