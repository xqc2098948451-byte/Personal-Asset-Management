import { expect, test } from '@playwright/test'
import { installReads } from './read-support'
import { clone, wire } from './fixtures/read'

test('expired backend projection keeps old diagnostics but cannot claim current health; STOP stays visible', async ({ page }) => {
  const health = clone(wire.assets.health)
  Object.assign(health.data, { runtime_observation: { status: 'DEGRADED', reason: 'STOP_REQUESTED',
    sampled_at: new Date().toISOString(), max_age_seconds: 660, units: [], tls_alive: 'UNKNOWN', tls_not_after: null,
    memory_bytes: null, memory_limit_bytes: null, free_disk_bytes: null, quota_verified: null,
    stop_requested: true, database_integrity: 'UNKNOWN', backup: null } })
  const body = { ...health, display_snapshot: { schema_version: 1, scope: 'SYSTEM', state: 'STALE',
    generated_at: '2026-11-10T10:00:00Z', valid_until: '2026-11-10T10:00:30Z', version: 'synthetic', reason: 'DISPLAY_REFRESH_PENDING' } }
  await installReads(page, { '/api/v1/system/health/': body })
  await page.goto('/settings')
  await expect(page.locator('[data-snapshot-stale]')).toContainText('上次记录仅供参考')
  await expect(page.locator('[data-current-problems]')).toContainText('保护性停止')
  await expect(page.locator('[data-monitor-summary]')).toContainText('当前运行状态无法判断')
  const runtime = page.locator('[data-support]').filter({ hasText: '网页与 HTTPS' })
  await page.locator('[data-monitor-diagnostics] > summary').click()
  await runtime.locator(':scope > summary').click()
  await expect(runtime).toContainText('停止状态未知')
  await expect(runtime.locator('[data-old-snapshot]')).toBeVisible()
  await page.screenshot({ path: test.info().outputPath('expired-projection-stop.png'), fullPage: true })
})

test('legacy cold response ages out without another GET and a fresh snapshot recovers silently', async ({ page }) => {
  await page.clock.install()
  await installReads(page)
  let release!: () => void, hold = false
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/v1/system/health/', async route => {
    if (hold) await pending
    const now = await page.evaluate(() => Date.now()).catch(() => Date.now())
    const body = hold ? { ...clone(wire.assets.health), display_snapshot: { schema_version: 1, scope: 'SYSTEM', state: 'CURRENT',
      generated_at: new Date(now).toISOString(), valid_until: new Date(now + 30_000).toISOString(), version: 'recovered', reason: null } } : clone(wire.assets.health)
    await route.fulfill({ json: body }).catch(() => {})
  })
  await page.goto('/settings')
  await expect(page.locator('[data-monitor-refresh]')).toHaveText('重新读取')
  await expect(page.locator('[data-snapshot-stale]')).toHaveCount(0)
  hold = true
  await page.clock.fastForward(61_000)
  await expect(page.locator('[data-snapshot-stale]')).toBeVisible()
  await page.screenshot({ path: test.info().outputPath('legacy-aged-out.png'), fullPage: true })
  release()
  await page.clock.fastForward(31_000)
  await page.getByRole('button', { name: '重新读取', exact: true }).click()
  await expect(page.locator('[data-snapshot-stale]')).toHaveCount(0)
})
