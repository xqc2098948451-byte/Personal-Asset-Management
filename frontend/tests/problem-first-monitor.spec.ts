import { test, expect } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'

const today = (failure = false) => ({ date: '2026-11-10', evaluated_at: '2026-11-10T09:00:00Z', phase: 'BEFORE',
  status: failure ? 'FAILED' : 'WAITING', window_start: '2026-11-10T10:00:00Z', window_end: '2026-11-10T10:15:00Z',
  next_start: '2026-11-10T10:00:00Z', continuing: failure, reason: null })
const confirmed = (running = false) => ({ status: running ? 'RUNNING' : 'PARTIAL', reason: running ? 'COLLECTION_RUNNING' : 'COLLECTION_COVERAGE_INCOMPLETE',
  sources: [{ source_id: 'SOURCE01', status: running ? 'RUNNING' : 'FAILED', reason: running ? null : 'SOURCE_FETCH_FAILED',
    scope: 'FUND_CNY_NAV', expected_count: 58, enabled: true, enabled_at: null,
    last_attempt_at: running ? '2026-11-10T10:00:00Z' : '2026-11-08T02:00:00Z', checked_at: running ? null : '2026-11-08T02:01:00Z',
    captured_at: null, last_outcome: running ? null : 'FAILED', business_dates: ['2026-11-05'], item_count: 58,
    counts: null, publication_count: 0, item_status_counts: null, timezone: 'Asia/Shanghai', active_start: null,
    active_end: null, min_interval_seconds: null, max_opportunities_per_day: null }] })
function fixtures(failure = true) {
  const health = clone(wire.assets.health), risk = clone(wire.assets.risk)
  Object.assign(health.data.scheduler, { status: 'HEALTHY', reason: null })
  Object.assign(health.data.collectors, { sources: [], jobs: [], confirmed_collection: failure ? confirmed() : null, lanes: failure ? [{
    lane: 'fund-nav', name: '基金净值', status: 'FAILED', reason: 'SOURCE_FETCH_FAILED', scheduled_slot: '2026-11-08T02:00:00Z',
    next_slot: '2026-11-09T02:00:00Z', checked_at: '2026-11-08T02:01:00Z', business_date: '2026-11-05', today: today(true),
  }] : [{ lane: 'fund-nav', name: '基金净值', status: 'UNCHANGED', reason: null, scheduled_slot: null,
    next_slot: '2026-11-09T02:00:00Z', checked_at: '2026-11-08T02:01:00Z', business_date: '2026-11-05', today: today() }] })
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

test('monitor summary opens the issue drawer and keeps disclosures open on reread', async ({ page }, info) => {
  const errors: string[] = [], writes: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('request', request => { if (request.url().includes('/api/v1/') && request.method() !== 'GET') writes.push(request.method()) })
  await installReads(page, fixtures()); await page.goto('/settings')
  await expect(page.locator('[data-problem-root="fund-nav"]')).toHaveCount(1)
  await expect(page.locator('[data-monitor-day]')).toContainText('2026-11-10')
  await expect(page.locator('[data-problem-root="fund-nav"] > summary')).toContainText('窗口外 · 待开始')
  await expect(page.locator('[data-problem-root="fund-nav"] > summary')).toContainText('持续未恢复')
  await expect(page.locator('.monitor-day')).toHaveCount(0)
  await expect(page.locator('details[open]')).toHaveCount(0)
  for (const width of [1440, 1024, 736, 390, 320]) {
    await assertViewport(page, width)
    await page.screenshot({ path: info.outputPath(`monitor-${width}.png`), fullPage: true })
  }
  const issue = page.locator('[data-problem-root="fund-nav"]')
  await page.locator('[data-open-problems]').click()
  await expect(page.getByRole('button', { name: '关闭异常详情' })).toBeFocused()
  await expect(page.locator('[data-current-problems] [data-monitor-refresh]')).toBeVisible()
  await issue.locator(':scope > summary').focus(); await page.keyboard.press('Enter')
  await expect(issue).toHaveAttribute('open', '')
  await expect(issue.getByText('2026-11-05', { exact: true })).toBeVisible()
  await page.locator('[data-monitor-refresh]').click()
  await expect(page.locator('[data-monitor-refresh]')).toBeEnabled()
  await expect(issue).toHaveAttribute('open', '')
  const running = fixtures()['/api/v1/system/health/']
  Object.assign(running.data.collectors, { confirmed_collection: confirmed(true) })
  Object.assign(running.data.collectors.lanes[0], { status: 'RUNNING', reason: null,
    scheduled_slot: '2026-11-10T10:00:00Z', checked_at: null,
    today: { ...today(true), phase: 'WITHIN', status: 'RUNNING', unresolved: {
      scheduled_slot: '2026-11-08T02:00:00Z', checked_at: '2026-11-08T02:01:00Z', reason: 'SOURCE_FETCH_FAILED' } } })
  await page.route('**/api/v1/system/health/', route => route.fulfill({ json: running }))
  await page.locator('[data-monitor-refresh]').click()
  await expect(page.locator('[data-monitor-refresh]')).toBeEnabled()
  await expect(issue).toHaveAttribute('open', '')
  await expect(issue.locator(':scope > summary')).toContainText('采集中')
  await expect(issue.locator(':scope > summary')).toContainText('持续未恢复')
  await expect(issue.locator(':scope > summary')).toContainText('2026-11-08 10:01:00')
  await assertViewport(page, 390)
  await page.screenshot({ path: info.outputPath('monitor-open-mobile.png'), fullPage: true })
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.locator('[data-open-problems]')).toBeFocused()
  expect(errors).toEqual([]); expect(writes).toEqual([])
})

test('failed reread cannot keep the previous normal headline', async ({ page }) => {
  await page.clock.install()
  await installReads(page, fixtures(false)); await page.goto('/settings')
  await expect(page.locator('[data-monitor-summary]')).toContainText('当前已核实的项目运行正常')
  await page.locator('[data-open-problems]').click()
  await expect(page.getByRole('dialog')).toContainText('当前没有需要关注的问题')
  await expect(page.locator('[data-monitor-refresh]')).toHaveCount(0)
  await page.route('**/api/v1/system/health/', route => route.fulfill({ status: 503, json: { code: 'SYSTEM_HEALTH_UNAVAILABLE' } }))
  await page.clock.fastForward(30_100)
  await expect(page.locator('[data-monitor-summary]')).toContainText('当前运行状态无法判断')
  await expect(page.locator('[data-current-problems]')).toContainText('健康资料读取失败')
})

test('the first-screen issue count opens older failures ahead of newer missing documents', async ({ page }, info) => {
  const reads = fixtures()
  reads['/api/v1/system/health/'].data.runtime_observation.backup.daily_status = 'FAILED'
  reads['/api/v1/system/health/'].data.collectors.lanes.push({
    lane: 'fund-fees', name: '基金资料概要', status: 'PENDING', reason: 'COVERAGE_INCOMPLETE',
    scheduled_slot: null, next_slot: '2026-11-11T02:00:00Z', checked_at: '2026-11-10T02:00:00Z', business_date: null, today: today(),
  })
  await installReads(page, reads); await page.goto('/settings')
  const issues = page.locator('[data-current-problems] [data-problem-root]')
  await expect(issues).toHaveCount(3)
  expect(await issues.evaluateAll(elements => elements.map(element => element.getAttribute('data-problem-root'))))
    .toEqual(['backup', 'fund-nav', 'fund-fees'])
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await page.evaluate(() => window.scrollTo(0, 0))
    const shortcut = page.locator('[data-open-problems]')
    await expect(shortcut).toBeInViewport()
    await shortcut.click()
    const first = issues.first()
    await expect(first.locator('summary').first()).toBeInViewport()
    await page.screenshot({ path: info.outputPath(`issue-priority-${width}.png`), fullPage: true })
    await page.getByRole('button', { name: '关闭异常详情' }).click()
  }
})

test('backup and restore evidence remains directly accessible after the collection list on narrow screens', async ({ page }, info) => {
  await installReads(page, fixtures())
  await page.goto('/settings')
  const monitor = page.locator('.monitor-page')
  await expect(monitor.locator(':scope > section')).toHaveCount(3)
  await expect(monitor.getByRole('tab', { includeHidden: true })).toHaveCount(0)
  await expect(monitor.locator('[data-monitor-diagnostics], #diagnostics-title')).toHaveCount(0)
  await expect(page.locator('[data-current-problems]')).toBeHidden()
  const backup = page.getByRole('region', { name: '数据备份' })
  await expect(backup.getByText('本轮已备份', { exact: true })).toBeVisible()
  await expect(backup.getByText('本机恢复已验证', { exact: true })).toBeVisible()
  await expect(backup).toContainText('最近加密恢复验证 2026-11-08 09:00:00')
  await expect(backup).toContainText('尚无交付凭证')
  for (const width of [971, 390, 320]) {
    await assertViewport(page, width)
    const switcher = monitor.getByRole('group', { name: '监控分区' })
    if (await switcher.isVisible()) await switcher.getByRole('button', { name: '数据备份' }).click()
    await backup.scrollIntoViewIfNeeded()
    await expect(backup).toBeInViewport()
    await backup.screenshot({ path: info.outputPath(`monitor-backup-${width}.png`) })
  }
})

test('backup overdue and unknown inspections remain distinct from historical success and missing inspection', async ({ page }) => {
  const reads = fixtures()
  const health = reads['/api/v1/system/health/']
  const recorded = '2026-11-08T01:00:00Z'
  Object.assign(health.data.backup_restore, {
    last_backup: { backup_id: 'fixture-backup', status: 'READY', started_at: recorded, finished_at: recorded,
      copy_scope: 'LOCAL_ONLY', independent_copy: 'NOT_DELIVERED', encrypted: true, error_category: null },
    restore_test: { test_id: 'fixture-restore', backup_id: 'fixture-backup', status: 'PASS',
      started_at: recorded, finished_at: recorded, error_category: null },
  })
  await installReads(page, reads)
  const inspection = health.data.runtime_observation.backup
  Object.assign(inspection, { daily_status: 'OVERDUE', restore_status: 'OVERDUE_IDENTITY_REQUIRED' })
  await page.goto('/settings')
  const backup = page.locator('[data-backup]')
  const labels = backup.locator('dl > div > dd:first-of-type')
  await expect(labels).toHaveText(['本轮备份已逾期', '恢复验证已逾期', '尚未交付'])
  await expect(backup).toContainText('最近备份记录 2026-11-08 09:00:00')
  await expect(backup).toContainText('最近测试记录 2026-11-08 09:00:00')
  await page.locator('[data-open-problems]').click()
  await expect(page.locator('[data-problem-root="backup"]').filter({ hasText: '已逾期' })).toHaveCount(2)

  Object.assign(inspection, { daily_status: 'UNKNOWN', restore_status: 'DUE_IDENTITY_REQUIRED' })
  await page.reload()
  await expect(labels).toHaveText(['本轮备份待核实', '恢复验证待执行', '尚未交付'])
  inspection.restore_status = 'UNKNOWN'
  await page.reload()
  await expect(labels.nth(1)).toHaveText('恢复验证待核实')

  Object.assign(health.data, { runtime_observation: undefined })
  await page.reload()
  await expect(labels).toHaveText(['已有本机备份', '本机恢复已验证', '尚未交付'])
})

test.describe('edge-to-edge monitor', () => {
  test.use({ hasTouch: true, viewport: { width: 740, height: 320 } })
  test('keeps the close control inside safe insets while issues scroll', async ({ page }) => {
    await installReads(page, fixtures())
    await page.goto('/settings')
    await page.addStyleTag({ content: ':root { --safe-area-inset-top: 28px; --safe-area-inset-right: 32px; --safe-area-inset-bottom: 16px; --safe-area-inset-left: 20px; }' })
    const open = page.locator('[data-open-problems]')
    await open.click()
    const dialog = page.locator('[data-current-problems]')
    const close = dialog.getByRole('button', { name: '关闭异常详情' })
    const before = (await close.boundingBox())!
    expect(before.height).toBeGreaterThanOrEqual(44)
    expect(before.y).toBeGreaterThanOrEqual(28)
    expect(before.x).toBeGreaterThanOrEqual(20)
    expect(before.x + before.width).toBeLessThanOrEqual(740 - 32)
    expect(before.y + before.height).toBeLessThanOrEqual(320 - 16)
    const body = dialog.locator('.issue-body')
    expect(await dialog.locator('.issue-heading').evaluate(el => {
      const style = getComputedStyle(el)
      return [parseFloat(style.paddingLeft) >= 36, parseFloat(style.paddingRight) >= 48]
    })).toEqual([true, true])
    expect(await body.evaluate(el => {
      const style = getComputedStyle(el)
      return [parseFloat(style.paddingRight) >= 48, parseFloat(style.paddingBottom) >= 32, parseFloat(style.paddingLeft) >= 36]
    })).toEqual([true, true, true])
    await body.locator('summary').first().click()
    expect(await body.evaluate(el => { el.scrollTop = el.scrollHeight; return el.scrollTop })).toBeGreaterThan(0)
    expect(await close.boundingBox()).toEqual(before)
    await page.keyboard.press('Escape')
    await expect(open).toBeFocused()
  })
})
