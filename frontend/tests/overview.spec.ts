import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'

// Measured in the approved interactive overview, in CSS pixels at device scale 1.
const overviewLayouts = [
  { width: 941, height: 871, contentX: 200, trendY: 220, allocationX: 628 },
  { width: 1440, height: 1000, contentX: 247, trendY: 238, allocationX: 923 },
  { width: 390, height: 844, contentX: 62, trendY: 258, allocationX: 62 },
]

for (const layout of overviewLayouts) {
  test(`approved overview geometry at ${layout.width}px`, async ({ page }, info) => {
    const overview = clone(wire.assets.overview)
    const amount = { ...overview.data.personal_total, state: 'EVALUATED', value: '204500.00', not_evaluated_reason: null }
    Object.assign(overview.data, { personal_total: amount, net_assets: { ...amount, metric_key: 'financial.net_assets', value: '195500.00' } })
    await page.setViewportSize({ width: layout.width, height: layout.height })
    await installReads(page, { '/api/v1/overview/': overview })
    await page.goto('/overview')
    const heading = (name: string) => page.getByRole('heading', { name, exact: true })
    const trend = heading('资产走势')
    await expect(trend).toBeVisible()
    const pageTitle = page.getByRole('heading', { name: '资产总览', level: 1 })
    await expect(pageTitle).toHaveCSS('width', '1px')
    await expect(pageTitle).toHaveCSS('height', '1px')
    const trendBox = (await trend.boundingBox())!
    const allocationBox = (await heading('战略配置').boundingBox())!
    expect(Math.abs(trendBox.x - layout.contentX)).toBeLessThan(3)
    expect(Math.abs(trendBox.y - layout.trendY)).toBeLessThan(16)
    expect(Math.abs(allocationBox.x - layout.allocationX)).toBeLessThan(3)

    const chart = page.getByRole('img', { name: /资产走势/ })
    await expect(chart).toBeVisible()
    const chartBox = (await chart.boundingBox())!
    expect(Math.abs(chartBox.height - 204)).toBeLessThan(3)
    if (layout.width === 390) {
      expect(allocationBox.y).toBeGreaterThanOrEqual(chartBox.y + chartBox.height)
    } else {
      expect(Math.abs(trendBox.y - allocationBox.y)).toBeLessThan(10)
    }
    const attention = (await page.getByRole('region', { name: '资产与偿债提示' }).boundingBox())!
    const goal = (await heading('长期目标进度').boundingBox())!
    expect(attention.y).toBeGreaterThan(allocationBox.y + allocationBox.height)
    expect(goal.y).toBeGreaterThan(attention.y)
    if (layout.width > 390) expect(goal.y).toBeLessThan(layout.height)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(layout.width)
    await expect(page.getByRole('button', { name: '近 6 月' })).toHaveAttribute('aria-pressed', 'true')
    await page.screenshot({ path: info.outputPath(`overview-${layout.width}.png`), animations: 'disabled' })
  })
}

test('overview shows a concise attention card and omits source dates', async ({ page }, info) => {
  await installReads(page); await page.goto('/overview')
  await expect(page.getByRole('heading', { name: '战略配置', exact: true })).toBeVisible()
  await expect(page.locator('summary').filter({ hasText: /估值与策略口径|^数据依据$|^目标假设与口径$|^技术依据$/ })).toHaveCount(0)
  await expect(page.getByText('字段状态未提供', { exact: false })).toHaveCount(0)
  await expect(page.getByText('缺少同批偿债预测', { exact: false })).toBeVisible()
  await expect(page.getByRole('heading', { name: '需要关注', exact: true })).toHaveCount(0)
  await expect(page.getByRole('region', { name: '资产与偿债提示' })).toBeVisible()
  await expect(page.locator('.metric-value .data-date')).toHaveCount(0)
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await page.screenshot({ path: info.outputPath(`overview-clean-${width}.png`), fullPage: false })
  }
  await page.goto('/risk')
  await expect(page).toHaveURL(/\/overview$/)
})

test('WU031 real rendering, missing data, chart gaps, focus and responsive viewports', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page); await page.goto('/overview')
  await expect(page.getByRole('heading', { name: '战略配置', exact: true })).toBeVisible()
  await expect(page.getByText('目标已关闭', { exact: true })).toBeVisible()
  await expect(page.getByRole('img', { name: /资产走势/ })).toBeVisible()
  for (const width of [1440, 1280, 620, 390]) {
    await assertViewport(page, width)
    await page.screenshot({ path: info.outputPath(`overview-${width}.png`), fullPage: true })
  }
  await page.getByRole('button', { name: '使用以来' }).focus()
  expect(await page.getByRole('button', { name: '使用以来' }).evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe('none')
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
  await expect(page.getByRole('region', { name: '资产与偿债提示' })).toBeVisible()
  await expect(page.locator('.metric-value .data-status')).toHaveCount(0)
})
