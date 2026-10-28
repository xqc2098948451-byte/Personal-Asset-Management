import { expect, test } from '@playwright/test'
import { installReads, assertViewport, expandSections } from './read-support'
import { clone, wire } from './fixtures/read'

test('WU036 current risk, responsive tables, keyboard selection and resolved isolation', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page, { '/api/v1/risk/': wire.risk_cases[0],
    '/api/v1/risk/?current_or_resolved=resolved&limit=50&offset=0': wire.assets.resolved }); await page.goto('/risk'); await expandSections(page, ["投资风险与数据状态","当前红色事项","当前黄色事项","信息事项","未知与不可评估","数据问题"])
  await expect(page.getByRole('status', { name: '投资风险：需人工检查', exact: true })).toBeVisible()
  await expect(page.getByText(/部分覆盖/)).toBeVisible()
  for (const width of [1440, 1280, 620, 390]) {
    await assertViewport(page, width)
    await page.screenshot({ path: info.outputPath(`risk-current-${width}.png`), fullPage: true })
  }
  const resolved = page.getByRole('button', { name: '已解除事项', exact: true })
  await resolved.focus(); await page.keyboard.press('Enter')
  await expect(page.getByText('已解除事项：暂无记录。', { exact: true })).toBeVisible()
  await expect(page.locator('[data-count="RED"]')).toHaveCount(0)
  await page.getByRole('button', { name: '当前事项', exact: true }).click()
  await expect(page.locator('[data-count="RED"]')).toContainText('1')
  await page.keyboard.press('Tab')
  await page.getByRole('button', { name: '重新读取', exact: true }).focus()
  expect(await page.getByRole('button', { name: '重新读取', exact: true }).evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe('none')
  expect(errors).toEqual([])
})
test('WU036 known yellow remains visible with unknown aggregate and conflict data', async ({ page }, info) => {
  const root = clone(wire.risk_cases[1]!); root.data.data_status = 'CONFLICT'
  await installReads(page, { '/api/v1/risk/': root }); await page.goto('/risk'); await expandSections(page, ["投资风险与数据状态","当前红色事项","当前黄色事项","信息事项","未知与不可评估","数据问题"])
  await expect(page.getByRole('status', { name: '投资风险：无法可靠评估', exact: true })).toBeVisible()
  await expect(page.getByRole('status', { name: '数据状态：数据冲突', exact: true }).first()).toBeVisible()
  await expect(page.locator('[data-count="YELLOW"]')).toContainText('1')
  await expect(page.getByText(/已知最严重风险：需关注/)).toBeVisible()
  await page.screenshot({ path: info.outputPath('risk-yellow-unknown-conflict.png'), fullPage: true })
})
test('WU036 resolved history distinguishes market recovery and strategy change with pagination', async ({ page }, info) => {
  const finding = clone(wire.risk_cases[0]!.data.known_findings[0]!)
  const root = clone(wire.assets.resolved)
  root.pagination.count = 51
  Object.assign(root.data, { resolved_findings: ['MARKET_RECOVERED', 'STRATEGY_SUPERSEDED'].map((resolution_reason, index) => ({
    id: `event-${index}`, previous_finding_id: finding.finding_id, previous_assessment_id: 'old-assessment', previous_run_id: 'old-run',
    previous_strategy_version_id: 'old-strategy', rule_id: finding.rule_id, rule_version: finding.rule_version,
    module: finding.module, scope: finding.scope, finding, resolution_reason,
    resolved_at: '2026-10-13T09:30:00+08:00', created_at: '2026-10-13T09:30:00+08:00',
    new_assessment_id: 'new-assessment', new_run_id: 'new-run', new_strategy_version_id: 'new-strategy',
    valuation_date: '2026-10-13', calculated_at: '2026-10-13T08:00:00+08:00',
  })) })
  const next = clone(wire.assets.resolved); next.pagination.offset = 50; next.pagination.count = 51
  await installReads(page, { '/api/v1/risk/?current_or_resolved=resolved&limit=50&offset=0': root,
    '/api/v1/risk/?current_or_resolved=resolved&limit=50&offset=50': next })
  await page.goto('/risk'); await page.getByRole('button', { name: '已解除事项', exact: true }).click()
  await expect(page.getByRole('heading', { name: /市场状态恢复/ })).toBeVisible()
  await expect(page.getByRole('heading', { name: /策略版本替代/ })).toBeVisible()
  await expect(page.getByText('old-strategy / old-run', { exact: true }).first()).toBeVisible()
  await page.screenshot({ path: info.outputPath('risk-resolved-reasons.png'), fullPage: true })
  await page.getByRole('button', { name: '下一页已解除事项', exact: true }).click()
  await expect(page.getByText('已解除事项：暂无记录。', { exact: true })).toBeVisible()
})
test('WU036 failed reads show a retry and no fabricated investment status', async ({ page }, info) => {
  await installReads(page, { '/api/v1/risk/': new Error('synthetic-unavailable') }); await page.goto('/risk')
  await expect(page.getByRole('alert')).toContainText('不可用')
  await expect(page.getByRole('button', { name: '重试读取', exact: true })).toBeVisible()
  await expect(page.getByRole('status', { name: /^投资风险：/ })).toHaveCount(0)
  await page.screenshot({ path: info.outputPath('risk-error.png'), fullPage: true })
})
test('WU036 loading state remains explicit until a real response arrives', async ({ page }, info) => {
  await installReads(page)
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/v1/risk/', async route => { await pending; await route.fulfill({ json: wire.risk_cases[0] }) })
  await page.goto('/risk'); await expect(page.getByText('正在读取资料…', { exact: true })).toBeVisible()
  await page.screenshot({ path: info.outputPath('risk-loading.png'), fullPage: true })
  release(); await expandSections(page, ['投资风险与数据状态'])
  await expect(page.getByRole('status', { name: '投资风险：需人工检查', exact: true })).toBeVisible()
})
