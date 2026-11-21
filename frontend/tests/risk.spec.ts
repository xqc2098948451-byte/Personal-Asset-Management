import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'

test('retired risk route opens overview attention', async ({ page }) => {
  await installReads(page)
  await page.goto('/risk')
  await expect(page).toHaveURL(/\/overview$/)
  await expect(page.getByRole('heading', { name: '需要关注', exact: true })).toBeVisible()
  await expect(page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: '风险提示' })).toHaveCount(0)
})

test('system monitor retains the check date on current source problems and keeps details collapsed', async ({ page }, info) => {
  const health = clone(wire.assets.health)
  Object.assign(health.data.collectors.sources[0], {
    status: 'FAILED', reason: 'SOURCE_CAPTURE_FAILED', last_attempt_at: '2026-11-02T09:00:00+08:00',
  })
  await installReads(page, { '/api/v1/system/health/': health })
  await page.goto('/settings')
  await expect(page.getByRole('heading', { name: '系统监控', exact: true })).toBeVisible()
  await page.locator('[data-open-problems]').click()
  const source = page.locator('[data-problem-root]').filter({ hasText: '来源采集失败' }).first()
  await expect(source).toBeVisible()
  await expect(source).not.toHaveAttribute('open', '')
  await source.locator(':scope > summary').click()
  await expect(source).toContainText('来源采集失败')
  await expect(source.locator(':scope > summary')).toContainText('2026-11-02')
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await page.screenshot({ path: info.outputPath(`monitor-${width}.png`), fullPage: false })
  }
})
