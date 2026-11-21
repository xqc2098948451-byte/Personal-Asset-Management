import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'

test('monthly fund checks stay collapsed, show independent forecasts and never mutate account facts', async ({ page }) => {
  const unknown = (reported: string | null) => ({ expected: null, reported, difference: null, status: 'NOT_EVALUATED' })
  const data = { rule_status: 'USER_RULE_UNVERIFIED', upcoming: [{ plan_id: 'synthetic-plan', fund_code: '017641', module: 'equity', amount: '100',
    fee_status: 'FEE_UNCONFIRMED', confirmation: { application_date: '2026-11-02', expected_confirmation_date: '2026-11-04', waiting_open_days: 2, reason: null } }],
    rows: [{ id: 'synthetic-month', fund_code: '017641', module: 'equity', period: '2026-11', as_of_date: '2026-11-04',
      comparison: { units: unknown('600'), total_cost: { expected: '1100.75', reported: '1200', difference: '99.25', status: 'DIFFERENCE' },
        market_value: unknown('1180'), unrealized_pl: unknown('-20'), unrealized_return: unknown('-0.01666667') },
      prediction: { reasons: ['FEE_UNCONFIRMED'], applications: [] } }] }
  const mutations: string[] = [], errors: string[] = [], checks: string[] = []
  page.on('request', request => { if (request.url().includes('/api/v1/') && request.method() !== 'GET') mutations.push(request.method()) })
  page.on('request', request => { if (request.url().endsWith('/api/v1/system/fund-checks/')) checks.push(request.url()) })
  page.on('pageerror', error => errors.push(error.message))
  await installReads(page, { '/api/v1/system/fund-checks/': { schema_version: 'system-read-v1', data } })
  await page.goto('/settings')
  await page.getByRole('tab', { name: '基金与数据源' }).click()
  const forecast = page.getByRole('tabpanel').getByRole('row').filter({ hasText: '017641' })
  await expect(forecast).toContainText('2026-11-02')
  await expect(forecast).toContainText('2026-11-04')
  await page.locator('[data-open-problems]').click()
  const section = page.locator('[data-problem-root="check:synthetic-month"]')
  await expect(section).not.toHaveAttribute('open')
  await section.locator(':scope > summary').press('Enter')
  await expect(section).toHaveAttribute('open')
  await expect(section.getByText('99.25 元', { exact: true })).toBeVisible()
  await expect(section.getByText('2026-11-04', { exact: true })).toBeVisible()
  await expect(section.getByText(/实际渠道申购费用尚未核实/)).toBeVisible()
  await page.getByRole('button', { name: '重新读取', exact: true }).click()
  await expect.poll(() => checks.length).toBe(2)
  for (const width of [1440, 390]) await assertViewport(page, width)
  expect(mutations).toEqual([])
  expect(errors).toEqual([])
})
