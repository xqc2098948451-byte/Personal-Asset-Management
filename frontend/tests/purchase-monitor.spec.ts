import { expect, test } from '@playwright/test'
import { installReads } from './read-support'

test('purchase monitor separates disclosed rules from unknowns and opens on demand', async ({ page }) => {
  const reads: string[] = []
  page.on('request', request => {
    if (request.url().includes('/api/v1/fund-purchase-monitor/')) reads.push(request.method())
  })
  await installReads(page, { '/api/v1/fund-purchase-monitor/': {
    schema_version: 'purchase-monitor-v1', data: { business_date: '2026-11-23', shares: [
      { code: '021707', reason: null, check_status: 'CHECKED', checked_at: '2026-11-22T16:03:00Z', events: [
        { operation: 'PURCHASE', effect: 'LIMIT_REMOVED', effective_date: '2026-11-23', end_date: null,
          limit: '10000000', inclusive: true, customer: 'ALL', channel: 'ALL',
          aggregation: 'DAILY_ACCOUNT_SHARE', document_id: '1622638', published_on: '2026-11-20' },
      ] },
      { code: '000307', reason: 'NO_EFFECTIVE_PERSONAL_NOTICE', check_status: 'CHECKED', checked_at: null, events: [] },
    ] },
  } })
  await page.goto('/equity')
  await page.getByRole('tab', { name: '基金池', exact: true }).click()
  expect(reads).toEqual([])
  const panel = page.locator('details.purchase-monitor')
  await panel.locator('summary').click()
  await expect(panel).toContainText('该项限额已解除')
  await expect(panel).toContainText('未核实当前个人申购公告')
  await expect(panel).toContainText('2026-11-23 生效')
  await panel.getByLabel('基金代码').fill('000307')
  await expect(panel.locator('tbody tr')).toHaveCount(1)
  await expect(panel).not.toContainText('021707')
  expect(reads).toEqual(['GET'])
})
