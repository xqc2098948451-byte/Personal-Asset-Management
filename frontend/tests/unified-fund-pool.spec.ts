import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { researchBody, returnsBody } from './fixtures/dividend'
import comparisons from '../src/features/fund-returns/fixtures/accepted-response.json' with { type: 'json' }
import { summaryFixture } from '../src/features/fund-fees/summary-fixtures'

for (const width of [1440, 390]) test(`unified pool direction, filters and sortable columns at ${width}px`, async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page, { '/api/v1/fund-purchase-monitor/': {
    schema_version: 'purchase-monitor-v1', data: { business_date: '2026-11-23', shares: [] },
  } })
  await page.route('**/api/v1/equity/fund-returns/**', route => {
    const q = new URL(route.request().url()).searchParams
    const data = comparisons.find(row => row.data.index === q.get('index') && row.data.period === (q.get('kind') === 'year' ? '2025Y' : '2026Q3'))
    return route.fulfill({ json: data })
  })
  await page.route('**/api/v1/fund-product-summary/**', route => {
    const code = new URL(route.request().url()).searchParams.get('code')!
    return route.fulfill({ json: { schema_version: 'fund-product-summary-v1', data: { code, summary: { ...summaryFixture(), code }, issue: null } } })
  })
  await page.route('**/api/v1/equity/dividend-research/**', route => route.fulfill({ json: researchBody() }))
  await page.route('**/api/v1/equity/dividend-returns/**', route => {
    const q = new URL(route.request().url()).searchParams
    return route.fulfill({ json: returnsBody(q.get('mode')!, q.get('kind')!) })
  })
  await page.goto('/equity')
  await page.getByRole('tab', { name: '基金池', exact: true }).click()
  await assertViewport(page, width)
  const pool = page.locator('.unified-fund-pool'), table = pool.locator('table')
  const benchmark = pool.locator('.fund-pool-benchmark > p')
  await expect(benchmark).toHaveText([/VOO/, /^综合费率按年展示/])
  await expect(pool.locator('.fund-pool-note')).toHaveCount(0)
  await expect(pool.locator('.fund-pool-benchmark')).toHaveCSS('font-size', '12px')
  await expect(table.locator('thead th')).toHaveCount(5)
  await expect(pool.getByRole('group', { name: '基金池筛选', exact: true })).toHaveCount(1)
  await expect(pool).not.toContainText('官方直销资格')
  await pool.getByLabel('基金池偏差数据').selectOption('year')
  await expect(pool.locator('.fund-pool-filter-summary')).toContainText('2025')
  await pool.getByRole('button', { name: '纳斯达克100', exact: true }).click()
  await expect(pool.locator('.fund-pool-benchmark')).toContainText('QQQM')
  await expect(pool.locator('.fund-pool-benchmark')).toHaveCSS('font-size', '12px')
  await expect(pool.getByLabel('基金池偏差数据')).toHaveValue('year')
  await pool.screenshot({ path: info.outputPath(`us-pool-${width}.png`) })
  await pool.getByRole('button', { name: 'A股红利', exact: true }).click()
  await expect(benchmark).toHaveText([/H00922/, /^综合费率按年展示/])
  await expect(pool.locator('.fund-pool-benchmark')).toHaveCSS('font-size', '12px')
  await expect(table.locator('thead th')).toHaveCount(5)
  await expect(table.getByRole('columnheader', { name: /跟踪偏差/ })).toHaveCount(0)
  await expect(table.locator('tbody tr').first()).toContainText('+3.36')
  await pool.getByRole('button', { name: '按相对收益升序排序', exact: true }).click()
  await expect(table.locator('tbody th').first()).toContainText('000003')
  await pool.getByLabel('红利编制规则组').selectOption('高股息＋低波')
  await expect(table.locator('tbody tr')).toHaveCount(2)
  await expect(table.getByRole('columnheader', { name: /相对收益/ })).toBeVisible()
  await pool.getByLabel('红利编制规则组').selectOption('ALL')
  await pool.getByLabel('红利跟踪指数').selectOption('000001')
  await expect(table.getByRole('columnheader', { name: /相对收益/ })).toHaveCount(0)
  await expect(table.locator('tbody tr').first()).toContainText('+1.45')
  await pool.getByRole('button', { name: '按跟踪偏差升序排序', exact: true }).click()
  await expect(table.locator('tbody th').first()).toContainText('000003')
  await pool.getByLabel('红利跟踪指数').selectOption('ALL')
  await expect(table.getByRole('columnheader', { name: /跟踪偏差/ })).toHaveCount(0)
  await expect(table.locator('tbody tr').first()).toContainText('+3.36')
  await expect(pool.getByLabel('基金池申购状态')).toBeVisible()
  await assertViewport(page, width)
  await pool.screenshot({ path: info.outputPath(`dividend-pool-${width}.png`) })
  expect(errors).toEqual([])
})
