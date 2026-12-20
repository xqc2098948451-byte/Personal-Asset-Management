import { expect, test } from '@playwright/test'
import { installReads, assertViewport, fullPageOptions } from './read-support'
import { clone, wire } from './fixtures/read'

// Measure the visible panels. The trend heading itself is visually hidden.
const overviewLayouts = [
  { width: 941, height: 871 },
  { width: 1440, height: 1000 },
  ...[320, 360, 390, 430, 650].map(width => ({ width, height: 844 })),
  { width: 981, height: 900 },
  { width: 651, height: 390 },
  { width: 900, height: 450 },
]

for (const layout of overviewLayouts) {
  test(`approved overview geometry at ${layout.width}px`, async ({ page }, info) => {
    const overview = clone(wire.assets.overview)
    const amount = { ...overview.data.personal_total, state: 'EVALUATED', value: '204500.00', not_evaluated_reason: null }
    Object.assign(overview.data, { personal_total: amount, net_assets: { ...amount, metric_key: 'financial.net_assets', value: '195500.00' } })
    const day = { total_assets: '204500', net_worth: '195500', debt_principal: '9000', equity: '110000', bond: '58000', gold: '20000', cash: '16500' }
    Object.assign(overview.data, {
      pending_investment: { ...amount, metric_key: 'cashflow.pending_investment', value: '1600' },
      previous_day_delta: { ...day, business_date: '2026-10-11', total_assets: '580', net_worth: '580' },
      daily_series: [202300,203800,203100,204200,203920,204500].map((total, i) => ({
        ...day, business_date: '2026-10-' + String(7+i).padStart(2, '0'), total_assets: String(total), net_worth: String(total-9000),
      })),
    })
    await page.setViewportSize({ width: layout.width, height: layout.height })
    const goal = clone(wire.assets.goals)
    goal.data.assumptions.enabled = true
    Object.assign(goal.data.completion, { state: 'EVALUATED', value: '0.391', not_evaluated_reason: null })
    Object.assign(goal.data.target_assets, { state: 'EVALUATED', value: '500000', not_evaluated_reason: null })
    const ranges: Record<string, unknown> = {}
    for (const [key, weight, lower, upper] of [
      ['equity', 0.55, '0.50', '0.60'], ['bond', 0.29, '0.25', '0.35'],
      ['gold', 0.10, '0.08', '0.12'], ['cash', 0.06, '0.04', '0.08'],
    ] as const) {
      const field = key === 'cash' ? 'cash_total' : key
      Object.assign(overview.data[field], { state: 'EVALUATED', value: String(Math.round(weight * 200000)), not_evaluated_reason: null })
      Object.assign(overview.data.top_level_weights[key], { state: 'EVALUATED', value: String(weight), not_evaluated_reason: null })
      ranges[key] = { lower, upper, lower_tolerance: null, upper_tolerance: null }
    }
    Object.assign(overview.data, { target_ranges: ranges })
    Object.assign(overview.data.strategic_base, { state: 'EVALUATED', value: '200000', not_evaluated_reason: null })
    await installReads(page, { '/api/v1/overview/': overview, '/api/v1/goals/': goal })
    await page.goto('/overview')
    const heading = (name: string) => page.getByRole('heading', { name, exact: true })
    const trend = heading('资产走势')
    await expect(trend).toBeVisible()
    const pageTitle = page.getByRole('heading', { name: '资产总览', level: 1 })
    await expect(pageTitle).toHaveCSS('width', '1px')
    await expect(pageTitle).toHaveCSS('height', '1px')
    const trendBox = (await page.locator('.trend-panel').boundingBox())!
    const hero = page.locator('.overview-net')
    await expect(hero.locator('strong')).toHaveCSS('font-size', layout.width <= 650 ? '22px' : '28px')
    await expect(hero).toContainText('195,500.00')
    await expect(hero).toContainText('在途资金')
    await expect(page.locator('.overview-mobile-tools, .overview-breakdown, .issue-list a, .issue-toggle')).toHaveCount(0)
    await expect(page.locator('.allocation-card')).toHaveCount(4)
    await expect(page.locator('.target-track b')).toHaveCount(4)
    await expect(page.getByRole('progressbar', { name: '长期目标完成度' })).toHaveAttribute('value', '0.391')
    await expect(page.locator('.balance-foot > div')).toHaveCount(3)
    const allocationBox = (await page.locator('.allocation-panel').boundingBox())!
    const bounds = (await hero.boundingBox())!
    expect(trendBox.y).toBeGreaterThanOrEqual(bounds.y + bounds.height - 1)
    if (layout.width >= 981) expect(bounds.height).toBeLessThan(60)
    const chart = page.getByRole('img', { name: /资产走势/ })
    await expect(chart).toBeVisible()
    const chartBox = (await chart.boundingBox())!
    expect(Math.abs(chartBox.height - (layout.width <= 650 ? 125 : 184))).toBeLessThan(3)
    expect(allocationBox.y).toBeGreaterThan(trendBox.y + trendBox.height)
    const attention = (await page.getByRole('region', { name: '资产与偿债提示' }).boundingBox())!
    const goalBox = (await page.getByRole('region', { name: '长期目标', exact: true }).boundingBox())!
    await expect(page.locator('.issue-list article')).toHaveCount(4)
    await expect(page.locator('.issue-list').getByText('查看依据')).toHaveCount(0)
    await expect(heading('长期目标进度')).toBeVisible()
    let previous = allocationBox
    for (const panel of [attention, goalBox]) {
      expect(panel.y).toBeGreaterThan(previous.y + previous.height)
      expect(panel.x).toBe(allocationBox.x)
      expect(panel.width).toBe(allocationBox.width)
      previous = panel
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(layout.width)
    await expect(page.getByRole('button', { name: /近\s*6\s*月/ })).toHaveAttribute('aria-pressed', 'true')
    await page.screenshot({ path: info.outputPath(`overview-${layout.width}.png`), ...fullPageOptions, animations: 'disabled' })
  })
}

test('overview shows a concise attention card and omits source dates', async ({ page }, info) => {
  await installReads(page); await page.goto('/overview')
  await expect(page.getByRole('heading', { name: '资产配置', level: 2, exact: true })).toBeVisible()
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
  await expect(page.getByRole('heading', { name: '资产配置', level: 2, exact: true })).toBeVisible()
  await expect(page.getByText('目标已关闭', { exact: true })).toBeVisible()
  await expect(page.getByRole('img', { name: /资产走势/ })).toBeVisible()
  for (const width of [1440, 1280, 620, 390]) {
    await assertViewport(page, width)
    if (width === 390) {
      const nav = page.locator('.mobile-nav')
      await expect(nav).toHaveCSS('position', 'fixed')
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
      await expect(nav).toBeInViewport({ ratio: 1 })
      expect(await page.evaluate(() => document.querySelector('.overview-page')!.getBoundingClientRect().bottom <= document.querySelector('.mobile-nav')!.getBoundingClientRect().top)).toBe(true)
      await page.evaluate(() => window.scrollTo(0, 0))
    }
    await page.screenshot({ path: info.outputPath(`overview-${width}.png`), ...fullPageOptions })
  }
  await page.getByRole('button', { name: '使用以来' }).focus()
  expect(await page.getByRole('button', { name: '使用以来' }).evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe('none')
  expect(errors).toEqual([])
})
test('overview keeps stale asset data without showing risk assessment details', async ({ page }) => {
  const root = clone(wire.assets.overview); Object.assign(root.data, wire.risk_cases[0]!.data); root.data.data_status = 'STALE'
  root.data.personal_total.data_status = 'STALE'
  await installReads(page, { '/api/v1/overview/': root }); await page.goto('/overview')
  await expect(page.getByRole('heading', { name: '资产配置', level: 2, exact: true })).toBeVisible()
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
  const trigger = page.getByRole('button', { name: /风险记录 ›/ })
  await trigger.click()
  const groups = dialog.locator('summary').filter({ hasText: /subject-\d · 申购约束待核验 · 1 项/ })
  await expect(groups).toHaveCount(7)
  await expect(dialog.getByRole('button', { name: '关闭' })).toHaveCount(1)
  await page.screenshot({ path: test.info().outputPath('risk-390.png') })
  for (const summary of await groups.all()) await summary.click()
  await expect(dialog.locator('li')).toHaveCount(7)
  expect(paths.some(url => url.includes('current_or_resolved=resolved'))).toBe(false)
  await dialog.getByText('已解除').click()
  await expect.poll(() => paths.some(url => url.includes('current_or_resolved=resolved'))).toBe(true)
  await expect(dialog.locator('summary span')).toHaveText('2026-10-12 · 策略版本替代 · 2 项')
  await expect(dialog.locator('details')).not.toHaveAttribute('open')
  await page.mouse.click(1, 1)
  await expect(trigger).toBeFocused()
  const holdings = page.getByRole('button', { name: '全资产持仓 ›' })
  const count = () => paths.filter(url => url.endsWith('/equity/')).length
  await expect.poll(count).toBe(1)
  await holdings.click()
  await expect(dialog.locator('.asset-card-list')).toBeVisible()
  expect(count()).toBe(2)
  await expect(dialog.getByRole('button', { name: '关闭' })).toHaveCount(1)
  await page.screenshot({ path: test.info().outputPath('holdings-390.png') })
  await dialog.locator('.asset-card-list summary').first().click()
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
