import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'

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
  await page.getByRole('button', { name: '重新读取', exact: true }).focus()
  expect(await page.getByRole('button', { name: '重新读取', exact: true }).evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe('none')
  expect(errors).toEqual([])
})
test('WU031 reliable RED retains unknown coverage and independent stale data', async ({ page }) => {
  const root = clone(wire.assets.overview); Object.assign(root.data, wire.risk_cases[0]!.data); root.data.data_status = 'STALE'
  await installReads(page, { '/api/v1/overview/': root }); await page.goto('/overview')
  await expect(page.getByRole('status', { name: '投资风险：需人工检查', exact: true })).toBeVisible()
  await expect(page.getByRole('status', { name: '数据状态：数据陈旧', exact: true }).first()).toBeVisible()
  await expect(page.getByText(/部分覆盖/).first()).toBeVisible()
})
