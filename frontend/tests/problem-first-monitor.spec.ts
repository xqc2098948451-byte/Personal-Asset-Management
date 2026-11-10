import { test, expect } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'

function fixtures(failure = true) {
  const health = clone(wire.assets.health), risk = clone(wire.assets.risk)
  Object.assign(health.data.scheduler, { status: 'HEALTHY', reason: null })
  Object.assign(health.data.collectors, { sources: [], jobs: [], confirmed_collection: null, lanes: failure ? [{
    lane: 'fund-nav', name: '基金净值', status: 'FAILED', reason: 'SOURCE_FETCH_FAILED', scheduled_slot: '2026-11-08T02:00:00Z',
    next_slot: '2026-11-09T02:00:00Z', checked_at: '2026-11-08T02:01:00Z', business_date: '2026-11-05',
  }] : [{ lane: 'fund-nav', name: '基金净值', status: 'UNCHANGED', reason: null, scheduled_slot: null,
    next_slot: '2026-11-09T02:00:00Z', checked_at: '2026-11-08T02:01:00Z', business_date: '2026-11-05' }] })
  Object.assign(health.data, { runtime_observation: { status: 'HEALTHY', reason: null, sampled_at: '2026-11-08T02:01:00Z',
    max_age_seconds: 660, stop_requested: false, units: ['pam-web.service', 'pam-caddy.service', 'pam-scheduler.service'].map(unit => ({ unit, active: true, failed: false, restarts: 0 })),
    tls_alive: 'ALIVE', tls_not_after: '2026-12-01T00:00:00Z', memory_bytes: 104857600, memory_limit_bytes: 536870912,
    free_disk_bytes: 8000000000, quota_verified: true, database_integrity: 'PASSED',
    backup: { copy_scope: 'LOCAL_ONLY', daily_status: 'CURRENT', restore_status: 'VERIFIED', last_encrypted_restore_at: '2026-11-08T01:00:00Z', personal_points: 7, error_category: null } } })
  Object.assign(risk.data, { data_issues: [], unknown_rules: [] })
  return { '/api/v1/system/health/': health, '/api/v1/risk/': risk,
    '/api/v1/system/fund-checks/': { schema_version: 'system-read-v1', data: { rule_status: 'USER_RULE_UNVERIFIED', rows: [], upcoming: [] } },
    '/api/v1/calendars/': { schema_version: 'trading-calendars-read-v1', data: { evaluated_at: '2026-11-08T02:00:00Z', groups: [],
      updates: { status: 'ACTIVE', reason: 'CALENDAR_PUBLISHED', runtime: null, store: null },
      subscription_constraints: { status: 'UNKNOWN', reason: 'FUND_STATUS_AND_AMOUNT_LIMITS_REQUIRED' },
      nav_disclosure: { status: 'NOT_ASSESSED', reason: 'DISABLED_BY_OWNER' } } } }
}

test('problem-first layout folds details, preserves disclosure on reread, and fits desktop and mobile', async ({ page }, info) => {
  const errors: string[] = [], writes: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('request', request => { if (request.url().includes('/api/v1/') && request.method() !== 'GET') writes.push(request.method()) })
  await installReads(page, fixtures()); await page.goto('/settings')
  await expect(page.locator('[data-problem-root="fund-nav"]')).toHaveCount(1)
  await expect(page.locator('details[open]')).toHaveCount(0)
  for (const width of [1440, 1024, 736, 390, 320]) {
    await assertViewport(page, width)
    await page.screenshot({ path: info.outputPath(`monitor-${width}.png`), fullPage: true })
  }
  const issue = page.locator('[data-problem-root="fund-nav"]')
  expect(await page.locator('[data-current-problems]').evaluate(element => element === element.parentElement?.firstElementChild)).toBe(true)
  await expect(page.locator('[data-current-problems] [data-monitor-refresh]')).toBeVisible()
  await issue.locator(':scope > summary').focus(); await page.keyboard.press('Enter')
  await expect(issue).toHaveAttribute('open', '')
  await expect(issue.getByText('2026-11-05', { exact: true })).toBeVisible()
  await page.locator('[data-monitor-refresh]').click()
  await expect(page.locator('[data-monitor-refresh]')).toBeEnabled()
  await expect(issue).toHaveAttribute('open', '')
  await assertViewport(page, 390)
  await page.screenshot({ path: info.outputPath('monitor-open-mobile.png'), fullPage: true })
  expect(errors).toEqual([]); expect(writes).toEqual([])
})

test('failed reread cannot keep the previous normal headline', async ({ page }) => {
  await installReads(page, fixtures(false)); await page.goto('/settings')
  await expect(page.locator('[data-monitor-summary]')).toContainText('当前已核实的项目运行正常')
  await page.route('**/api/v1/system/health/', route => route.fulfill({ status: 503, json: { code: 'SYSTEM_HEALTH_UNAVAILABLE' } }))
  await page.locator('[data-monitor-refresh]').click()
  await expect(page.locator('[data-monitor-summary]')).toContainText('当前运行状态无法判断')
  await expect(page.locator('[data-current-problems]')).toContainText('健康资料读取失败')
})

test('older failures remain above newer missing documents on the first screen', async ({ page }, info) => {
  const reads = fixtures()
  reads['/api/v1/system/health/'].data.runtime_observation.backup.daily_status = 'FAILED'
  reads['/api/v1/system/health/'].data.collectors.lanes.push({
    lane: 'fund-fees', name: '基金资料概要', status: 'PENDING', reason: 'COVERAGE_INCOMPLETE',
    scheduled_slot: null, next_slot: '2026-11-11T02:00:00Z', checked_at: '2026-11-10T02:00:00Z', business_date: null,
  })
  await installReads(page, reads); await page.goto('/settings')
  const issues = page.locator('[data-current-problems] [data-problem-root]')
  await expect(issues).toHaveCount(3)
  expect(await issues.evaluateAll(elements => elements.map(element => element.getAttribute('data-problem-root'))))
    .toEqual(['backup', 'fund-nav', 'fund-fees'])
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    const first = issues.first()
    expect((await first.boundingBox())!.y).toBeLessThan(500)
    await page.screenshot({ path: info.outputPath(`issue-priority-${width}.png`), fullPage: true })
  }
})
