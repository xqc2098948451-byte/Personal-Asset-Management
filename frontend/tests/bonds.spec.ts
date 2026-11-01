import { test, expect } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { quotedBonds } from './fixtures/bond-quotes'

test('WU033 all sections, exact bidirectional quotes and responsive wide-table display', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page, { '/api/v1/bonds/quotes/?limit=50&offset=0': quotedBonds() }); await page.goto('/bonds')
  for (const section of ['总览', '持仓债券', '农行债市宝行情', '期限结构', '现金流', '再平衡检查']) await expect(page.getByRole('heading', { name: section, exact: true })).toBeVisible()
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
