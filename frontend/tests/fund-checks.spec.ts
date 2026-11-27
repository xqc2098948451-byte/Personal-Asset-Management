import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'

const unknown = (reported: string | null) => ({ expected: null, reported, difference: null, status: 'NOT_EVALUATED' })
const checks = { schema_version: 'system-read-v1', data: { rule_status: 'USER_RULE_UNVERIFIED',
  upcoming: [{ plan_id: 'synthetic-plan', fund_code: '017641', module: 'equity', amount: '100', fee_status: 'FEE_UNCONFIRMED',
    confirmation: { application_date: '2026-11-02', expected_confirmation_date: '2026-11-04', waiting_open_days: 2, reason: null } }],
  rows: [{ id: 'synthetic-month', fund_code: '017641', module: 'equity', period: '2026-11', as_of_date: '2026-11-04',
    checked_at: '2026-11-05T03:15:00Z', comparison: { units: unknown('600'),
      total_cost: { expected: '1100.75', reported: '1200', difference: '99.25', status: 'DIFFERENCE' },
      market_value: unknown('1180'), unrealized_pl: unknown('-20'), unrealized_return: unknown('-0.01666667') },
    prediction: { reasons: ['FEE_UNCONFIRMED'], applications: [] } }] } }

test('asset pages hide standalone checks and retain their own schedules without writing', async ({ page }, info) => {
  const mutations: string[] = [], errors: string[] = []
  page.on('request', request => { if (request.url().includes('/api/v1/') && request.method() !== 'GET') mutations.push(request.method()) })
  page.on('pageerror', error => errors.push(error.message))
  await installReads(page, { '/api/v1/system/fund-checks/': checks })
  await page.goto('/equity')
  await expect(page.getByRole('region', { name: '持仓校对记录' })).toHaveCount(0)
  for (const width of [1440, 390]) await assertViewport(page, width)
  await page.getByRole('tab', { name: '定投计划' }).click()
  const schedule = page.getByRole('region', { name: '预计定投安排' })
  const forecast = schedule.getByRole('row').filter({ hasText: '017641' })
  for (const fact of ['2026-11-02', '2026-11-04', '100.00 元', '申购费用未知']) await expect(forecast).toContainText(fact)
  await page.setViewportSize({ width: 1440, height: 950 })
  await expect(schedule.locator('colgroup col')).toHaveCount(5)
  await expect(schedule.getByRole('columnheader', { name: '计划金额' })).toHaveCSS('padding-right', '14px')
  await expect(schedule.getByRole('columnheader', { name: '预计申请日' })).toHaveCSS('padding-left', '14px')
  for (const theme of ['light', 'dark']) {
    if (theme === 'dark') await page.getByRole('button', { name: '深色模式' }).click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
    for (const fact of ['100.00 元', '2026-11-02', '2026-11-04']) {
      const cell = forecast.getByRole('cell', { name: fact, exact: true })
      await expect(cell).toHaveCSS('font-variant-numeric', 'tabular-nums')
      expect(await cell.evaluate(el => getComputedStyle(el).fontFamily)).toContain('Bahnschrift')
    }
    await forecast.screenshot({ path: info.outputPath(`fund-checks-${theme}.png`) })
  }
  await page.getByRole('button', { name: '深色模式' }).click()
  await assertViewport(page, 390)
  await page.goto('/gold')
  await expect(page.getByRole('region', { name: '持仓校对记录' })).toHaveCount(0)
  await page.getByRole('tab', { name: '定投计划' }).click()
  await expect(page.getByRole('region', { name: '预计定投安排' })).toContainText('暂无预计定投')
  expect(mutations).toEqual([])
  expect(errors).toEqual([])
})
