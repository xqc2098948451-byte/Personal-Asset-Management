import { expect, test } from '@playwright/test'
import gold from '../../backend/tests/fixtures/gold-fund-pool-v1.json' with { type: 'json' }
import { researchBody, returnsBody } from './fixtures/dividend'
import { installReads } from './read-support'

const event = { operation: 'PURCHASE', effective_date: '2026-11-23', end_date: null, limit: '10000000',
  inclusive: true, customer: 'ALL', channel: 'ALL', aggregation: 'DAILY_ACCOUNT_SHARE',
  document_id: '1622638', published_on: '2026-11-20' }
const row = (code: string, effect?: string) => ({
  code, reason: null, checked_at: '2026-11-22T16:03:00Z', check_status: 'CHECKED',
  events: effect ? [{ ...event, effect, ...(effect === 'SUSPENDED' ? {
    limit: null, inclusive: null, aggregation: null,
  } : {}) }] : [],
})
const monitor = (shares: ReturnType<typeof row>[]) => ({
  schema_version: 'purchase-monitor-v1', data: { business_date: '2026-11-23', shares },
})

test('dividend purchase status filters the table while preserving limits and notice details', async ({ page }) => {
  const reads: string[] = []
  page.on('request', request => {
    const url = new URL(request.url())
    if (url.pathname.endsWith('/fund-purchase-monitor/')) reads.push(url.searchParams.get('pool')!)
  })
  await installReads(page, {
    '/api/v1/equity/dividend-research/': researchBody(),
    '/api/v1/equity/dividend-returns/?kind=quarter&mode=TRACKED_TOTAL_RETURN': returnsBody(),
    '/api/v1/equity/dividend-returns/?kind=quarter&mode=COMMON_TOTAL_RETURN': returnsBody('COMMON_TOTAL_RETURN'),
    '/api/v1/fund-purchase-monitor/?pool=equity': monitor([row('000001', 'LIMITED'), row('000003', 'LIMIT_REMOVED')]),
  })
  await page.goto('/equity')
  await page.getByRole('tab', { name: '基金池', exact: true }).click()
  expect(reads).toEqual([])
  await page.getByRole('button', { name: 'A股红利', exact: true }).click()
  const pool = page.locator('[data-fund-pool="dividend"]')
  await expect(pool.getByRole('columnheader', { name: '当前申购状态 / 限额' })).toBeVisible()
  await expect(pool.getByLabel('基金池限额信息')).toHaveCount(0)
  const limited = pool.locator('tbody tr').filter({ hasText: '000001' }).locator('.purchase-column')
  await expect(limited).toContainText('限额申购')
  await expect(limited).toContainText('单日单个基金账户累计')
  await expect(limited).toContainText('10,000,000元（人民币）')
  await expect(limited).toContainText('公告目录复核 2026-11-23')
  await limited.getByText('公告详情', { exact: true }).click()
  await expect(limited.getByText(/公告 2026-11-20 · 编号 1622638/)).toBeVisible()
  await pool.getByLabel('基金池申购状态').selectOption('LIMITED')
  await expect(pool.locator('tbody tr')).toHaveCount(1)
  await expect(limited).toBeVisible()
  await pool.getByLabel('基金池申购状态').selectOption('UNKNOWN')
  await expect(pool.locator('tbody tr').filter({ hasText: '000003' })).toContainText('该项限额已解除')
  await pool.getByRole('button', { name: '清除筛选' }).click()
  await expect(pool.getByLabel('基金池申购状态')).toHaveValue('ALL')
  await expect(limited).toBeVisible()
  await expect(page.locator('details.purchase-monitor')).toHaveCount(0)
  expect(reads).toEqual(['equity'])
})

test('gold purchase status combines with group selection and keeps missing evidence visible', async ({ page }) => {
  await installReads(page, {
    '/api/v1/gold/fund-pool/': gold,
    '/api/v1/fund-purchase-monitor/?pool=gold': monitor([row('007976', 'SUSPENDED'), row('000307')]),
  })
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/gold')
  await page.getByRole('tab', { name: '基金池', exact: true }).click()
  const pool = page.locator('.gold-fund-pool')
  await expect(pool.getByRole('columnheader', { name: '当前申购状态 / 限额' })).toBeVisible()
  await expect(pool.getByLabel('基金池限额信息')).toHaveCount(0)
  await expect(pool.getByLabel('黄金份额类别')).toHaveCount(0)
  await expect(pool.getByRole('searchbox', { name: '搜索黄金基金' })).toBeVisible()
  await expect(pool.getByLabel('黄金报告期')).toBeVisible()
  await pool.getByRole('button', { name: '黄金QDII', exact: true }).click()
  await pool.getByLabel('基金池申购状态').selectOption('SUSPENDED')
  await expect(pool.locator('tbody .purchase-column')).toHaveCount(1)
  await expect(pool.locator('tbody tr').filter({ hasText: '007976' }).locator('.purchase-column')).toContainText('暂停')
  const domestic = pool.getByRole('button', { name: '国内黄金', exact: true })
  await domestic.click()
  await expect(pool.getByText('没有符合条件的基金。')).toBeVisible()
  await pool.getByRole('button', { name: '清除筛选' }).click()
  await expect(domestic).toHaveAttribute('aria-pressed', 'true')
  await expect(pool.getByLabel('基金池申购状态')).toHaveValue('ALL')
  await expect(pool.locator('tbody tr').filter({ hasText: '000307' }).locator('.purchase-column')).toContainText('待核验')
  await expect(page.locator('details.purchase-monitor')).toHaveCount(0)
})
