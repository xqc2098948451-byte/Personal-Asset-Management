import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'

// Measure the visible panels. The trend heading itself is visually hidden.
const overviewLayouts = [
  { width: 941, height: 871, columns: 2 },
  { width: 1440, height: 1000, columns: 4 },
  ...[320, 360, 390, 430, 650].map(width => ({ width, height: 844, columns: 2 })),
  { width: 981, height: 900, columns: 4 },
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
    if (layout.width <= 650) {
      const actions = page.locator('.hero-actions > *')
      await expect(actions).toHaveText(['余额校对', '支出校对', '更多'])
      const boxes = await actions.evaluateAll(items => items.map(el => el.getBoundingClientRect()))
      expect(boxes.every(box => box.height >= 44 && box.y === boxes[0]!.y)).toBe(true)
      const issue = page.locator('.issue-list article').first()
      const toggle = issue.getByRole('button')
      await expect(toggle).toHaveAttribute('aria-expanded', 'false')
      await toggle.click()
      await expect(toggle).toHaveAttribute('aria-expanded', 'true')
      await toggle.click()
      await page.evaluate(() => window.scrollTo(0, 0))
      expect((await page.locator('.overview-kpi').nth(2).boundingBox())!.y).toBe(secondary.y)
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
    expect(trendBox.y).toBeGreaterThan(allocationBox.y + allocationBox.height)
    expect(trendBox.x).toBe(allocationBox.x)
    expect(trendBox.width).toBe(allocationBox.width)
    const breakdown = (await page.locator('.overview-breakdown').boundingBox())!
    const attention = (await page.getByRole('region', { name: '资产与偿债提示' }).boundingBox())!
    const goal = (await page.getByRole('region', { name: '长期目标', exact: true }).boundingBox())!
    await expect(heading('长期目标进度')).toBeVisible()
    let previous = trendBox
    for (const panel of [breakdown, attention, goal]) {
      expect(panel.y).toBeGreaterThan(previous.y + previous.height)
      expect(panel.x).toBe(allocationBox.x)
      expect(panel.width).toBe(allocationBox.width)
      previous = panel
    }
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

test('overview dialogs defer history and holdings, restore focus and adapt to width', async ({ page }) => {
  const paths: string[] = []
  page.on('request', request => paths.push(request.url()))
  const risk = clone(wire.assets.risk)
  const sample = risk.data.unknown_rules[0]!
  risk.data.unknown_rules = Array.from({ length: 7 }, (_, i) => ({
    ...sample, reason: 'PURCHASE_CONSTRAINT_MISSING', definition: { ...sample.definition, scope: 'subject-' + i },
  }))
  const resolved = clone(wire.assets.resolved)
  const records = ['one', 'two'].map(id => ({
    id, finding: sample, resolution_reason: 'STRATEGY_SUPERSEDED', resolved_at: '2026-10-12T08:00:00Z',
    previous_finding_id: id, previous_assessment_id: id, previous_run_id: id, previous_strategy_version_id: id,
    ...sample.definition, created_at: '2026-10-10', new_assessment_id: id, new_run_id: id,
    new_strategy_version_id: id, valuation_date: '2026-10-12', calculated_at: '2026-10-12',
  }))
  Object.assign(resolved.data, { resolved_findings: records })
  resolved.pagination.count = records.length
  await installReads(page, { '/api/v1/risk/?current_or_resolved=current': risk,
    '/api/v1/risk/?current_or_resolved=resolved': resolved })
  await page.setViewportSize({ width: 390, height: 800 })
  await page.goto('/overview')
  const dialog = page.getByRole('dialog')
  const more = page.locator('.hero-actions button')
  await more.click()
  await expect(dialog.getByRole('link')).toHaveText(['工资状态', '现金', '计算参数', '偿债覆盖'])
  await page.keyboard.press('Escape')
  await expect(more).toBeFocused()
  const trigger = page.getByRole('button', { name: /风险记录 ›/ })
  await trigger.click()
  await expect(dialog.getByText('申购约束待核验 · 7 项')).toBeVisible()
  await dialog.locator('summary').click()
  await expect(dialog.locator('li')).toHaveCount(7)
  expect(paths.some(url => url.includes('current_or_resolved=resolved'))).toBe(false)
  await dialog.getByText('已解除').click()
  await expect.poll(() => paths.some(url => url.includes('current_or_resolved=resolved'))).toBe(true)
  await expect(dialog.locator('summary')).toHaveText('2026-10-12 · 策略版本替代 · 2 项')
  await expect(dialog.locator('details')).not.toHaveAttribute('open')
  await page.mouse.click(1, 1)
  await expect(trigger).toBeFocused()
  const holdings = page.getByRole('button', { name: '投资持仓 ›' })
  const count = () => paths.filter(url => url.endsWith('/equity/')).length
  await expect.poll(count).toBe(1)
  await holdings.click()
  await expect(dialog.locator('.asset-card-list')).toBeVisible()
  expect(count()).toBe(2)
  await dialog.locator('summary').first().click()
  await expect(dialog.locator('details[open]')).toContainText('综合费率')
  await page.setViewportSize({ width: 799, height: 800 })
  await expect(dialog.locator('.asset-card-list')).toBeVisible()
  await page.setViewportSize({ width: 800, height: 800 })
  await expect(dialog.getByRole('columnheader')).toHaveCount(8)
  await dialog.getByText('关闭').click()
  await expect(holdings).toBeFocused()
})

test('performance chart follows the compact canvas and retains independent periods', async ({ page }) => {
  const overview = wire.assets.overview
  const metric = { ...overview.data.personal_total, state: 'EVALUATED', value: '0.02', unit: 'RATIO' }
  const performance = (window: string) => ({ ...overview, data: {
    window, convention: 'EOD_EXTERNAL_FLOW', twr: metric, annualized_mwr: metric, max_drawdown: metric,
    peak_date: '2026-01-01', trough_date: '2026-01-02', recovery_date: null, duration_days: 1, unrecovered_days: 1,
    start_date: '2026-01-01', end_date: '2026-01-02', benchmarks: [], unattributed_cash_change: '0.00',
    curve: [{ date: '2026-01-01', twr: '0' }, { date: '2026-01-02', twr: '-0.02' }],
  } })
  await installReads(page, { '/api/v1/performance/?window=ALL': performance('ALL'), '/api/v1/performance/?window=1M': performance('1M') })
  await page.goto('/overview')
  await page.getByRole('button', { name: '使用以来' }).click()
  const switcher = page.locator('.analysis-switch button')
  await switcher.last().click()
  await page.getByRole('button', { name: '1月', exact: true }).click()
  await expect(page.getByText('本区间暂无可比指数')).toBeVisible()
  await expect(page.getByText(/未归因现金变动/)).toHaveCount(0)
  await expect(page.locator('.performance .chart-panel h2')).toHaveCount(0)
  const canvas = page.getByRole('img', { name: /累计收益率/ })
  for (const width of [1280, 320]) {
    await page.setViewportSize({ width, height: 850 })
    const height = width === 320 ? 190 : 220
    await expect(canvas).toHaveCSS('height', height + 'px')
    await expect(canvas.locator('svg')).toHaveAttribute('height', String(height))
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
  }
  await switcher.first().click()
  await expect(page.getByRole('button', { name: '使用以来' })).toHaveAttribute('aria-pressed', 'true')
  await switcher.last().click()
  await expect(page.getByRole('button', { name: '1月', exact: true })).toHaveAttribute('aria-pressed', 'true')
})
