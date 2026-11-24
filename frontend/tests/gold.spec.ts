import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'
import { fixturePreview } from '../src/features/manual/manual-fixtures'
import type { ManualCandidate, ManualContext } from '../src/features/manual/types'

test('gold sale sheets close from the backdrop and restore entries without a financial write', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  const row = wire.assets.gold.data.funds[0]!
  await installReads(page, {
    '/api/v1/manual-confirmations/context/': { data: { schema_version: 1, module: 'gold', data_generation: 6,
      holdings: [{ holding_id: row.holding_id, fund_code: row.asset_code, units: { value: '12.50', unit: 'fund_units', scale: 6 } }] } },
    '/api/v1/cash/calibration-context/': { data_generation: 6, data: { cash_positions: [{ position_id: 'fixture-cash',
      revision_id: 'fixture-revision', storage_label: '合成入账账户', cash_kind: 'INVESTMENT', amount: { value: '100', unit: 'CNY', scale: 2 } }] } },
  })
  const writes: string[] = []
  await page.route('**/api/v1/manual-confirmations/**', async route => {
    if (route.request().method() === 'GET') { await route.fallback(); return }
    writes.push(route.request().url())
    await route.abort()
  })
  await page.goto('/gold')
  for (const name of ['减仓', '清仓并删除']) {
    const entry = page.getByRole('button', { name: `${name}，${row.asset_code}`, exact: true })
    await entry.click()
    const dialog = page.getByRole('dialog', { name, exact: true })
    await expect(dialog.locator('.el-drawer__header')).toHaveCount(0)
    const amount = dialog.getByLabel('净到账金额（元）', { exact: true })
    await amount.fill('123.45')
    if (name === '减仓') await dialog.getByLabel('交易份额', { exact: true }).fill('1.25')
    await dialog.getByLabel('资金去向', { exact: true }).selectOption('fixture-cash')
    await page.mouse.click(8, 100)
    await expect(dialog).toHaveCount(0)
    await expect(entry).toBeFocused()
    await entry.click()
    await expect(amount).toHaveValue('123.45')
    if (name === '减仓') await expect(dialog.getByLabel('交易份额', { exact: true })).toHaveValue('1.25')
    await expect(dialog.getByLabel('资金去向', { exact: true })).toHaveValue('fixture-cash')
    await page.keyboard.press('Escape')
    await expect(dialog).toHaveCount(0)
  }
  expect(writes).toEqual([])
})

test('WU034 gold holding metrics, missing valuation and responsive focus', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page); await page.goto('/gold')
  const holdings = page.getByRole('list', { name: '基金持仓明细' })
  await expect(holdings.getByRole('listitem').filter({ hasText: 'GOLD-HELD' })).toBeVisible()
  await expect(holdings.locator('.holding-market')).toContainText('基金净值缺失')
  for (const width of [1440, 1280, 620, 390]) {
    await assertViewport(page, width); await page.screenshot({ path: info.outputPath(`gold-${width}.png`), fullPage: true })
  }
  const add = page.getByRole('button', { name: '添加持仓', exact: true }); await add.focus()
  expect(await add.evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe('none')
  expect(errors).toEqual([])
})

test('gold DCA offers visible filters alongside its add action', async ({ page }) => {
  const gold = clone(wire.assets.gold)
  const plan = { ...wire.assets.equity.data.dca_plans[0]!, holding_id: gold.data.funds[0]!.holding_id,
    fund_code: gold.data.funds[0]!.asset_code, frequency_kind: 'MONTHLY' }
  Object.assign(gold.data, { dca_plans: [plan] })
  await page.setViewportSize({ width: 390, height: 844 })
  await installReads(page, { '/api/v1/gold/': gold }); await page.goto('/gold')
  await page.getByRole('tab', { name: '定投计划' }).click()
  const frequency = page.getByRole('group', { name: '定投频率筛选' })
  await expect(frequency).toBeVisible()
  await expect(page.getByRole('group', { name: '定投渠道筛选' })).toBeVisible()
  await expect(page.getByText('筛选定投计划', { exact: true })).toHaveCount(0)
  await frequency.getByRole('button', { name: '每日（自然日）', exact: true }).click()
  await expect(page.getByText('暂无符合筛选的定投计划。', { exact: true })).toBeVisible()
  await frequency.getByRole('button', { name: '每月', exact: true }).click()
  await expect(page.getByLabel('当前定投计划').getByRole('cell', { name: '每月', exact: true })).toBeVisible()
  await page.getByRole('button', { name: '添加定投', exact: false }).click()
  const add = page.getByRole('dialog', { name: '黄金 · 添加定投' })
  await expect(add).toBeVisible()
  await expect(add.getByRole('heading', { name: '黄金 · 添加定投', exact: true })).toHaveCount(0)
  await expect(add.getByRole('button', { name: 'Close this dialog' })).toHaveCount(0)
  await page.mouse.click(8, 100)
  await expect(add).toHaveCount(0)
  await assertViewport(page, 390)
})

test('WU034 stale NAV keeps its source date off the holding page without repeated risk analysis', async ({ page }, info) => {
  const gold = clone(wire.assets.gold), risk = clone(wire.assets.risk)
  gold.data.data_status = 'STALE'; Object.assign(gold.data.funds[0]!.nav, { value: '2.55', as_of_date: '2026-09-01', reason: null })
  Object.assign(risk.data, wire.risk_cases[1]!.data)
  await installReads(page, { '/api/v1/gold/': gold, '/api/v1/risk/': risk }); await page.goto('/gold')
  await expect(page.getByRole('status', { name: '数据状态：数据陈旧', exact: true })).toHaveCount(0)
  await expect(page.getByRole('status', { name: '投资风险：无法可靠评估', exact: true })).toHaveCount(0)
  await expect(page.getByText(/已知最严重风险：需关注/)).toHaveCount(0)
  await expect(page.getByText('2026-09-01', { exact: true })).toHaveCount(0)
  await page.screenshot({ path: info.outputPath('gold-stale.png'), fullPage: true })
})

test('WU034 error and empty responses provide explicit recovery states', async ({ page }, info) => {
  let mode = 'loading'
  await installReads(page)
  await page.route('**/api/v1/gold/', async route => {
    if (mode === 'loading') { await new Promise(resolve => setTimeout(resolve, 300)); await route.fulfill({ status: 503, json: { code: 'UNAVAILABLE' } }); return }
    const gold = clone(wire.assets.gold); gold.data.funds = []; gold.data.dca_plans = []; gold.data.last_confirmation = []
    await route.fulfill({ json: gold })
  })
  await page.goto('/gold'); await expect(page.getByText('正在读取资料…', { exact: true })).toBeVisible()
  await page.screenshot({ path: info.outputPath('gold-loading.png'), fullPage: true })
  await expect(page.getByRole('alert').first()).toBeVisible(); await page.screenshot({ path: info.outputPath('gold-error.png'), fullPage: true })
  mode = 'empty'; await page.getByRole('button', { name: '重试读取', exact: true }).click()
  await expect(page.getByText('暂无当前持仓。', { exact: true })).toBeVisible()
  await page.screenshot({ path: info.outputPath('gold-empty.png'), fullPage: true })
})

test('WU034 real manual drawer uses chosen month/day, previews and high-impact confirmation before save', async ({ page }, info) => {
  const row = wire.assets.gold.data.funds[0]!, id = row.holding_id
  const context = { schema_version: 1, module: 'gold', period: '2026-09', data_generation: 6,
    base_revisions: { [id]: { holding_revision: row.revision_id, dca_revision: null } }, last_confirmation: null,
    previous_period: null, previous_period_facts: [], carry_forward_candidates: [{ holding_id: id, confirmation_id: row.confirmation_id, draft_only: true, include_dca_available: false }],
    holdings: [{ holding_id: id, revision_id: row.revision_id, confirmation_id: row.confirmation_id, as_of_date: row.as_of_date, fund_code: row.asset_code,
      module: 'gold', archived: false, bucket: null, units: { value: row.units, unit: 'fund_units', scale: 6 }, total_cost: { value: row.total_cost, unit: 'CNY', scale: 2 }, in_transit: { kind: 'NONE' }, conflict_status: 'CLEAR' }], dca_plans: [] } as unknown as ManualContext
  let commits = 0, reads = 0
  await installReads(page)
  await page.route('**/api/v1/gold/', route => { reads++; return route.fulfill({ json: wire.assets.gold }) })
  await page.route('**/api/v1/manual-confirmations/**', async route => {
    const path = new URL(route.request().url()).pathname
    if (path.includes('/context/')) {
      const period = new URL(route.request().url()).searchParams.get('period')
      await route.fulfill({ json: { data: { ...context, period } } }); return
    }
    const body = route.request().postDataJSON()
    if (path.endsWith('/preview/')) {
      const candidate = body.candidate as ManualCandidate; expect(candidate.as_of).toBe('2026-09-30')
      await route.fulfill({ json: { data: { ...body, ...fixturePreview(candidate, context), preview_id: id, content_hash: 'a'.repeat(64), preview_binding: 'synthetic.binding', challenge: 'synthetic.challenge', expires_at: Math.floor(Date.now() / 1000) + 600, high_impact: [{ holding_id: id, reason: 'TOTAL_COST_CHANGE_REVIEW_REQUIRED' }] } } }); return
    }
    commits++; expect(body.candidate.module).toBe('gold')
    await route.fulfill({ status: 201, json: { data: { id, module: 'gold', period: '2026-09', as_of_date: '2026-09-30', confirmed_at: '2026-10-01T08:00:00Z', preview_id: id, content_hash: 'a'.repeat(64), published_generation: 7 } } })
  })
  await page.goto('/gold')
  await page.getByRole('button', { name: '校对，GOLD-HELD', exact: true }).click()
  await expect(page.getByRole('dialog', { name: '黄金 · 修改持仓' })).toBeVisible()
  await expect(page.getByRole('button', { name: '沿用为草稿', exact: true })).toHaveCount(0)
  await expect(page.getByRole('button', { name: '编辑定投计划', exact: true })).toHaveCount(0)
  await expect(page.getByRole('dialog', { name: '黄金 · 修改持仓' })).toHaveCSS('transform', 'none')
  await page.screenshot({ path: info.outputPath('gold-focused-holding-edit.png') })
  await page.getByLabel('确认月份', { exact: true }).fill('2026-09')
  await page.getByLabel('本模块事实截至日期', { exact: true }).fill('2026-09-30')
  expect(commits).toBe(0)
  await page.getByLabel('总成本（元）', { exact: true }).fill('200')
  await page.getByRole('button', { name: '预览变更', exact: true }).click(); await page.getByRole('button', { name: '确认保存', exact: true }).click()
  await expect(page.getByRole('button', { name: '我已核对，确认此修改', exact: true })).toBeVisible(); expect(commits).toBe(0)
  await page.getByRole('button', { name: '我已核对，确认此修改', exact: true }).click()
  await expect(page.getByText('人工确认已保存。', { exact: true })).toBeVisible(); await expect.poll(() => reads).toBe(2)
  await page.keyboard.press('Escape')
  await page.getByRole('heading', { name: '定投计划', exact: true }).locator('..').getByRole('button', { name: '添加', exact: true }).click()
  const dca = page.getByRole('dialog', { name: '黄金 · 添加定投' })
  await expect(dca.getByLabel('当前定投金额（元）', { exact: true })).toBeVisible()
  await expect(dca.getByLabel('已持有份额（份）', { exact: true })).toHaveCount(0)
  await expect(dca).toHaveCSS('transform', 'none')
  await page.screenshot({ path: info.outputPath('gold-focused-dca-add.png') })
})
