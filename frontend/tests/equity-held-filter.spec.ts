import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'

test('stock held-fund local bucket filters and ten rows per page', async ({ page }, info) => {
  const equity = clone(wire.assets.equity), base = equity.data.holdings[0]!
  equity.data.holdings = Array.from({ length: 25 }, (_, i) => ({ ...clone(base), holding_id: `held-${i}`, asset_code: `HELD-${i.toString().padStart(2, '0')}`,
    classification: i < 12 ? 'sp500' : i < 19 ? 'nasdaq100' : 'china_low_vol_dividend' }))
  const reads: string[] = [], errors: string[] = []
  page.on('request', request => { if (new URL(request.url()).pathname === '/api/v1/equity/') reads.push(request.url()) })
  page.on('pageerror', e => errors.push(e.message))
  await installReads(page, { '/api/v1/equity/': equity }); await page.goto('/equity')
  const holdings = page.getByRole('list', { name: '基金持仓明细' }), rows = holdings.getByRole('listitem')
  const choices = page.getByRole('combobox', { name: '基金类别', exact: true }), paging = page.getByLabel('持仓基金分页')
  await expect(rows).toHaveCount(10)
  await expect(rows.first()).toContainText('HELD-00')
  await expect(holdings.getByRole('button', { name: /^归档，/ })).toHaveCount(0)
  const before = reads.length
  await paging.getByRole('button', { name: '下一页' }).click(); await expect(rows).toHaveCount(10)
  await expect(rows.first()).toContainText('HELD-10')
  await paging.getByRole('button', { name: '下一页' }).click(); await expect(rows).toHaveCount(5)
  await expect(paging.getByRole('button', { name: '下一页' })).toBeDisabled()
  await choices.selectOption({ label: '纳斯达克100' }); await expect(rows).toHaveCount(7)
  await expect(rows.first()).toContainText('HELD-12')
  await choices.selectOption({ label: 'A股红利' }); await expect(rows).toHaveCount(6)
  await choices.selectOption({ label: '标普500' }); await expect(rows).toHaveCount(10)
  await expect(paging).toContainText('第 1 页')
  expect(reads).toHaveLength(before)
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await expect(choices).toHaveValue('sp500')
    await choices.scrollIntoViewIfNeeded()
    await page.screenshot({ path: info.outputPath(`stock-holdings-${width}.png`) })
  }
  expect(errors).toEqual([])
})

test('gold retains its existing archive control', async ({ page }) => {
  const gold = clone(wire.assets.gold)
  Object.assign(gold.data.funds[0]!, { units: '0.000', total_cost: '0.00' })
  await installReads(page, { '/api/v1/gold/': gold }); await page.goto('/gold')
  const holdings = page.getByRole('list', { name: '基金持仓明细' })
  await holdings.getByRole('button', { name: '管理持仓，GOLD-HELD', exact: true }).click()
  const operations = page.getByRole('group', { name: '持仓操作' })
  await expect(operations.getByRole('button', { name: '归档', exact: true })).toBeVisible()
  await expect(operations.getByRole('button', { name: '减仓', exact: true })).toHaveCount(0)
})
