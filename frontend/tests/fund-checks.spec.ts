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

test('asset pages expose only their own schedules and preserved comparisons without writing', async ({ page }) => {
  const mutations: string[] = [], errors: string[] = []
  page.on('request', request => { if (request.url().includes('/api/v1/') && request.method() !== 'GET') mutations.push(request.method()) })
  page.on('pageerror', error => errors.push(error.message))
  await installReads(page, { '/api/v1/system/fund-checks/': checks })
  await page.goto('/equity')
  const records = page.getByRole('region', { name: '持仓校对记录' })
  const record = records.locator('details').filter({ has: page.locator('summary').filter({ hasText: '017641' }) })
  await record.locator(':scope > summary').press('Enter')
  await expect(record.getByText('99.25 元', { exact: true })).toBeVisible()
  await expect(record.getByText(/实际渠道申购费用尚未核实/)).toBeVisible()
  await expect(record.getByText(/2026-11-05 11:15:00/)).toBeVisible()
  for (const width of [1440, 390]) await assertViewport(page, width)
  await page.getByRole('tab', { name: '定投计划' }).click()
  const forecast = page.getByRole('region', { name: '预计定投安排' }).getByRole('row').filter({ hasText: '017641' })
  for (const fact of ['2026-11-02', '2026-11-04', '100.00 元', '申购费用未知']) await expect(forecast).toContainText(fact)
  await assertViewport(page, 390)
  await page.goto('/gold')
  await expect(page.getByRole('region', { name: '持仓校对记录' })).toContainText('暂无持仓校对记录')
  await page.getByRole('tab', { name: '定投计划' }).click()
  await expect(page.getByRole('region', { name: '预计定投安排' })).toContainText('暂无预计定投')
  expect(mutations).toEqual([])
  expect(errors).toEqual([])
})
