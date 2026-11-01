import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'

test('overview omits technical disclosure and unknown-field badges while keeping unavailable values and dates', async ({ page }, info) => {
  await installReads(page); await page.goto('/overview')
  await expect(page.getByRole('heading', { name: '战略配置', exact: true })).toBeVisible()
  await expect(page.locator('summary').filter({ hasText: /估值与策略口径|^数据依据$|^目标假设与口径$|^技术依据$/ })).toHaveCount(0)
  await expect(page.getByText('字段状态未提供', { exact: false })).toHaveCount(0)
  await expect(page.locator('.metric-value .status-explanation').first()).toContainText('无法可靠评估')
  await expect(page.locator('.metric-value .data-date').filter({ hasText: '2026-10-12' }).first()).toBeVisible()
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await page.screenshot({ path: info.outputPath(`overview-clean-${width}.png`), fullPage: false })
  }
  await page.goto('/risk')
  await expect(page.locator('.run-context')).toBeAttached()
  await expect(page.locator('summary').filter({ hasText: /^技术依据$/ }).first()).toBeAttached()
})

test('WU031 real rendering, missing data, chart gaps, focus and responsive viewports', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page); await page.goto('/overview')
  await expect(page.getByRole('heading', { name: '战略配置', exact: true })).toBeVisible()
  await expect(page.getByText('目标已关闭', { exact: true })).toBeVisible()
  await expect(page.getByRole('img', { name: /总资产月度变化/ })).toBeVisible()
  for (const width of [1440, 1280, 620, 390]) {
    await assertViewport(page, width)
    await page.screenshot({ path: info.outputPath(`overview-${width}.png`), fullPage: true })
  }
  await page.getByLabel('现金口径', { exact: true }).focus()
  expect(await page.getByLabel('现金口径', { exact: true }).evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe('none')
  expect(errors).toEqual([])
})
test('overview keeps stale asset data without showing risk assessment details', async ({ page }) => {
  const root = clone(wire.assets.overview); Object.assign(root.data, wire.risk_cases[0]!.data); root.data.data_status = 'STALE'
  root.data.personal_total.data_status = 'STALE'
  await installReads(page, { '/api/v1/overview/': root }); await page.goto('/overview')
  await expect(page.getByRole('heading', { name: '战略配置', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: '投资风险与数据状态', exact: true })).toHaveCount(0)
  await expect(page.getByRole('heading', { name: '当前待关注事项', exact: true })).toHaveCount(0)
  await expect(page.locator('.findings-table')).toHaveCount(0)
  await expect(page.getByRole('status', { name: /^投资风险：/ })).toHaveCount(0)
  await expect(page.locator('.metric-value .data-status [data-state="STALE"]').first()).toBeVisible()
})
