import { test, expect } from '@playwright/test'
import { installReads } from './read-support'
import { quotedBonds } from './fixtures/bond-quotes'
import { clone, wire } from './fixtures/read'

test('persisted public risk metrics and captured contractual cashflows are visible', async ({ page }) => {
  const quotes = quotedBonds()
  quotes.data[0]!.client_buy_ytm = { ...quotes.data[0]!.client_buy_ytm, value: '0.021', status: 'EVALUATED', reason: null,
    ...{ modified_duration: '3.4567', dv01_per_100: '0.034567' } }
  quotes.data[0]!.client_sell_ytm = { ...quotes.data[0]!.client_sell_ytm, value: '0.031', status: 'EVALUATED', reason: null,
    ...{ modified_duration: '8.7654', dv01_per_100: '0.087654' } }
  const flows = clone(wire.assets.cashflows)
  flows.pagination.count = 1
  const amount = { ...clone(wire.assets.bonds.data.market_value), value: '123.45', state: 'EVALUATED', not_evaluated_reason: null }
  Object.assign(flows.data, { cashflows: [{ instrument_code: '999000', date: '2027-01-25', amount, date_basis: 'CONTRACTUAL_DATE_ESTIMATE', received: false }],
    status: 'EVALUATED', coverage: 'FULL', reason: 'CONTRACTUAL_DATE_ESTIMATE' })
  await installReads(page, { '/api/v1/bonds/quotes/?limit=50&offset=0': quotes, '/api/v1/bonds/cashflows/?limit=50&offset=0': flows })
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/bonds')
  await page.getByRole('tab', { name: '现金流' }).click()
  await expect(page.getByRole('tabpanel', { name: '现金流' }).getByLabel('未来合同现金流时间轴')).toContainText('123.45')
  await page.getByRole('tab', { name: '行情' }).click()
  const table = page.getByRole('table').filter({ has: page.getByRole('columnheader', { name: '修正久期（年）', exact: true }) })
  await expect(table).toContainText('3.46')
  await expect(table).toContainText('0.03')
  await expect(table).not.toContainText('8.77')
  await expect(page.getByText(/当前报价缺少可计算YTM的完整合同资料/)).toHaveCount(0)
})
