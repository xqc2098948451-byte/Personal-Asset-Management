import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'

// Measure the visible panels. The trend heading itself is visually hidden.
const overviewLayouts = [
  { width: 941, height: 871, columns: 2 },
  { width: 1440, height: 1000, columns: 4 },
  { width: 390, height: 844, columns: 1 },
  { width: 651, height: 390, columns: 2 },
  { width: 900, height: 450, columns: 2 },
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
    const trendBox = (await page.locator('.trend-panel').boundingBox())!
    await expect(page.locator('.overview-kpi .category-badge.tone-neutral svg')).toHaveCount(4)
    for (const key of ['equity', 'bond', 'gold', 'cash']) {
      await expect(page.locator(`.allocation-card.tone-${key} .category-badge svg`)).toHaveCount(1)
      await expect(page.locator(`.overview-breakdown .tone-${key} svg`)).toHaveCount(1)
    }
    const allocationBox = (await page.locator('.allocation-panel').boundingBox())!
    const balances = page.locator('.overview-balances')
    expect(await balances.evaluate(el => getComputedStyle(el).gridTemplateColumns.split(' ').length)).toBe(layout.columns)
    const net = (await page.locator('.overview-net').boundingBox())!
    const secondary = (await page.locator('.overview-kpi').nth(1).boundingBox())!
    if (layout.columns < 4) {
      expect(secondary.y).toBeGreaterThanOrEqual(net.y + net.height)
      expect(Math.abs(net.width - (await balances.boundingBox())!.width)).toBeLessThan(34)
      if (layout.width > 650) {
        const compact = layout.width <= 900 || (layout.width > layout.height && layout.height <= 540)
        await expect(page.locator('.sidebar')).toHaveCSS('width', compact ? '51px' : '176px')
      }
    } else {
      expect(secondary.y).toBe(net.y)
    }
    for (const amount of await page.locator('.overview-kpi .metric-main').all()) {
      await expect(amount).toHaveCSS('align-items', 'baseline')
      await expect(amount).toHaveCSS('white-space', 'nowrap')
      await expect(amount).toHaveCSS('font-variant-numeric', 'tabular-nums')
      expect(await amount.evaluate(el => el.scrollWidth <= el.parentElement!.clientWidth + 1)).toBe(true)
    }
    const chart = page.getByRole('img', { name: /资产走势/ })
    await expect(chart).toBeVisible()
    const chartBox = (await chart.boundingBox())!
    expect(Math.abs(chartBox.height - 204)).toBeLessThan(3)
    if (layout.columns < 4) {
      expect(trendBox.y).toBeGreaterThanOrEqual(allocationBox.y + allocationBox.height)
      expect(trendBox.x).toBe(allocationBox.x)
    } else {
      expect(Math.abs(trendBox.y - allocationBox.y)).toBeLessThan(10)
    }
    const attention = (await page.getByRole('region', { name: '资产与偿债提示' }).boundingBox())!
    const goal = (await heading('长期目标进度').boundingBox())!
    expect(attention.y).toBeGreaterThan(allocationBox.y + allocationBox.height)
    expect(goal.y).toBeGreaterThan(attention.y)
    if (layout.columns === 4) expect(goal.y).toBeLessThan(layout.height)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(layout.width)
    await expect(page.getByRole('button', { name: /近\s*6\s*月/ })).toHaveAttribute('aria-pressed', 'true')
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

test.describe('touch navigation', () => {
  test.use({ hasTouch: true })
  for (const width of [390, 800]) {
    test('restores overview scroll at ' + width, async ({ page }) => {
      await page.setViewportSize({ width, height: 450 })
      await installReads(page)
      await page.goto('/overview')
      await expect(page.locator('.overview-net')).toBeVisible()
      const nav = page.locator(width > 650 ? '.sidebar' : '.mobile-nav')
      const link = nav.locator('a[href="/equity"]')
      expect((await link.boundingBox())!.height).toBeGreaterThanOrEqual(44)
      const scroll = page.locator(width > 650 ? '.workspace' : 'html')
      await scroll.evaluate(el => { el.scrollTop = 280 })
      await link.click()
      await expect(page).toHaveURL(/\/equity$/)
      await expect.poll(() => scroll.evaluate(el => el.scrollTop)).toBe(0)
      await page.goBack()
      await expect(page.locator('.overview-net')).toBeVisible()
      await expect.poll(() => scroll.evaluate(el => el.scrollTop)).toBe(280)
    })
  }
})
