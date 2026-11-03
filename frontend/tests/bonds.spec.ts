import { test, expect } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { quotedBonds } from './fixtures/bond-quotes'
import { clone, wire } from './fixtures/read'

test('WU033 bond sections, exact bidirectional quotes and responsive wide-table display', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page, { '/api/v1/bonds/quotes/?limit=50&offset=0': quotedBonds() }); await page.goto('/bonds')
  for (const section of ['总览', '持仓债券', '农行债市宝行情', '期限结构', '现金流']) await expect(page.getByRole('heading', { name: section, exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: '再平衡检查', exact: true })).toHaveCount(0)
  await expect(page.locator('[data-price-side="CLIENT_BUY"]')).toContainText('101.25')
  await expect(page.locator('[data-price-side="CLIENT_SELL"]')).toContainText('99.125')
  await expect(page.getByText(/现金流输入不足/).first()).toBeVisible()
  for (const width of [1440, 1280, 620, 390]) { await assertViewport(page, width); await page.screenshot({ path: info.outputPath(`bonds-${width}.png`), fullPage: true }) }
  await page.getByRole('heading', { name: '持仓债券', exact: true }).locator('..').getByRole('button', { name: '添加', exact: true }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('dialog', { name: '债券 · 添加持仓' })).toBeVisible()
  expect(errors).toEqual([])
})
test('WU033 independently unavailable sell price and missing source do not create a quote', async ({ page }) => {
  const quote = quotedBonds(); quote.data[0]!.client_sell_price.value = null
  quote.data[0]!.client_sell_price.availability = 'MISSING'; quote.data[0]!.client_sell_price.not_evaluated_reason = 'ACCEPTED_QUOTE_SIDE_UNAVAILABLE'
  await installReads(page, { '/api/v1/bonds/quotes/?limit=50&offset=0': quote }); await page.goto('/bonds')
  await expect(page.locator('[data-price-side="CLIENT_SELL"]')).toContainText('未提供')
  await expect(page.locator('[data-price-side="CLIENT_SELL"]')).not.toContainText('101.25')
  await expect(page.getByRole('button', { name: /买入|卖出/ })).toHaveCount(0)
})

test('contractual cashflows form a date timeline on narrow screens', async ({ page }, info) => {
  const cashflows = clone(wire.assets.cashflows)
  const amount = { ...clone(wire.assets.bonds.data.market_value), value: '89.00', state: 'EVALUATED', not_evaluated_reason: null }
  const entry = (date: string, instrument_code: string) => ({ date, instrument_code, amount, date_basis: 'CONTRACTUAL_DATE_ESTIMATE', received: false })
  const response = { ...cashflows, data: { ...cashflows.data, cashflows: [
    entry('2028-05-15', '250420'), entry('2027-05-15', '250420'), entry('2027-05-15', '250421'),
  ] } }
  await installReads(page, { '/api/v1/bonds/cashflows/?limit=50&offset=0': response }); await page.goto('/bonds')
  const timeline = page.locator('ol[aria-label="未来合同现金流时间轴"]')
  await expect(timeline.locator('time')).toHaveText(['2027-05-15', '2028-05-15'])
  await expect(timeline.locator('ul').first().locator('li')).toHaveCount(2)
  await assertViewport(page, 390)
  await timeline.screenshot({ path: info.outputPath('cashflow-timeline-390.png') })
})
