import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { clone, wire } from './fixtures/read'
import { fixturePreview } from '../src/features/manual/manual-fixtures'
import type { ManualCandidate, ManualContext } from '../src/features/manual/types'

test('WU035 monthly facts, three-category history, keyboard focus and responsive viewports', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page); await page.goto('/cash')
  await expect(page.getByRole('heading', { name: '账户 / 存放明细', exact: true })).toBeVisible()
  await expect(page.getByRole('img', { name: /现金月度历史/ })).toBeVisible()
  await expect(page.getByText(/EXPENSE_MISSING/)).toBeVisible()
  for (const width of [1440, 1280, 620, 390]) {
    await assertViewport(page, width); await page.screenshot({ path: info.outputPath(`cash-${width}.png`), fullPage: true })
  }
  const retry = page.getByRole('button', { name: '重新读取', exact: true }); await retry.focus()
  expect(await retry.evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe('none'); expect(errors).toEqual([])
})

test('WU035 history failure retains current monthly cash facts and provides a retry', async ({ page }, info) => {
  await installReads(page, { '/api/v1/history/': new Error('synthetic unavailable') }); await page.goto('/cash')
  await expect(page.getByRole('alert')).toContainText('历史暂不可用')
  await expect(page.getByText('3000', { exact: true }).first()).toBeVisible()
  await page.screenshot({ path: info.outputPath('cash-history-error.png'), fullPage: true })
})

test('WU035 loading, ordinary permission denial and empty cash states preserve page recovery', async ({ page }, info) => {
  let empty = false
  await installReads(page)
  await page.route('**/api/v1/cash/', async route => {
    if (!empty) { await new Promise(resolve => setTimeout(resolve, 300)); await route.fulfill({ status: 403, json: { code: 'PERMISSION_DENIED' } }); return }
    const cash = clone(wire.assets.cash); cash.data.categories = []; cash.data.confirmation_date = []
    await route.fulfill({ json: cash })
  })
  await page.goto('/cash'); await expect(page.getByText('正在读取资料…', { exact: true })).toBeVisible()
  await page.screenshot({ path: info.outputPath('cash-loading.png'), fullPage: true })
  await expect(page.getByRole('alert')).toContainText('PERMISSION_DENIED')
  expect(new URL(page.url()).pathname).toBe('/cash')
  await expect(page.locator('[data-metric-value]')).toHaveCount(0)
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
  await page.screenshot({ path: info.outputPath('cash-forbidden.png'), fullPage: true })
  empty = true; await page.getByRole('button', { name: '重试读取', exact: true }).click()
  await expect(page.getByText('暂无已确认现金明细。', { exact: true })).toBeVisible()
  expect(new URL(page.url()).pathname).toBe('/cash')
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
  await page.screenshot({ path: info.outputPath('cash-empty.png'), fullPage: true })
})

for (const code of ['OWNER_REQUIRED', 'SESSION_EXPIRED'] as const) {
  test(`WU035 ${code} redirects an existing cash view to login and clears financial fields`, async ({ page }) => {
    let denied = false
    await installReads(page)
    await page.route('**/api/v1/cash/', route => denied
      ? route.fulfill({ status: 403, json: { code } })
      : route.fulfill({ json: wire.assets.cash }))
    await page.goto('/cash')
    await expect(page.getByRole('heading', { name: '账户 / 存放明细', exact: true })).toBeVisible()
    await expect(page.getByText('3000', { exact: true }).first()).toBeVisible()
    expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])

    denied = true
    await page.getByRole('button', { name: '重新读取', exact: true }).click()
    await expect.poll(() => new URL(page.url()).pathname).toBe('/auth/login')
    expect(new URL(page.url()).searchParams.get('next')).toBe('/cash')
    await expect(page.getByRole('button', { name: '登录', exact: true })).toBeVisible()
    await expect(page.locator('[data-metric-value]')).toHaveCount(0)
    await expect(page.getByLabel('现金分类与存放明细', { exact: true })).toHaveCount(0)
    await expect(page.getByLabel('现金逐月原件与策略', { exact: true })).toHaveCount(0)
    await expect(page.getByRole('img', { name: /现金月度历史/ })).toHaveCount(0)
    await expect(page.getByText('3000', { exact: true })).toHaveCount(0)
    await expect(page.getByText(wire.assets.cash.data.categories[0]!.position_id, { exact: true })).toHaveCount(0)
    if (code === 'SESSION_EXPIRED') await expect(page.getByRole('status')).toContainText('登录已过期')
    expect(await page.evaluate(() => ({ local: Object.entries(localStorage), session: Object.entries(sessionStorage) }))).toEqual({ local: [], session: [] })
  })
}

test('WU035 real drawer previews cash old/new and requires high-impact confirmation without changing history', async ({ page }) => {
  const row = wire.assets.cash.data.categories[1]!, id = row.position_id
  const context = { schema_version: 1, module: 'cash', period: '2026-09', data_generation: 6,
    base_revisions: { [id]: { cash_revision: row.revision_id } }, last_confirmation: null, previous_period: null,
    previous_period_facts: [], carry_forward_candidates: [{ position_id: id, confirmation_id: row.confirmation_id, draft_only: true }],
    cash_positions: [{ position_id: id, revision_id: row.revision_id, confirmation_id: row.confirmation_id, as_of_date: row.as_of_date,
      module: 'cash', cash_kind: 'PENDING_ALLOCATION', currency: 'CNY', amount: { value: row.amount, unit: 'CNY', scale: 2 }, intended_asset: null }] } as unknown as ManualContext
  let commits = 0, reads = 0
  await installReads(page)
  await page.route('**/api/v1/cash/', route => { reads++; return route.fulfill({ json: wire.assets.cash }) })
  await page.route('**/api/v1/manual-confirmations/**', async route => {
    const url = new URL(route.request().url())
    if (url.pathname.includes('/context/')) { expect(url.searchParams.get('period')).toBe('2026-09'); await route.fulfill({ json: { data: context } }); return }
    const body = route.request().postDataJSON()
    if (url.pathname.endsWith('/preview/')) {
      const candidate = body.candidate as ManualCandidate; expect(candidate.as_of).toBe('2026-09-30')
      await route.fulfill({ json: { data: { ...body, ...fixturePreview(candidate, context), preview_id: id, content_hash: 'a'.repeat(64), preview_binding: 'synthetic.binding', challenge: 'synthetic.challenge', expires_at: Math.floor(Date.now() / 1000) + 600, high_impact: [{ position_id: id, reason: 'CASH_AMOUNT_CHANGE_REVIEW_REQUIRED' }] } } }); return
    }
    commits++; expect(body.candidate.module).toBe('cash')
    await route.fulfill({ status: 201, json: { data: { id, module: 'cash', period: '2026-09', as_of_date: '2026-09-30', confirmed_at: '2026-10-01T08:00:00Z', preview_id: id, content_hash: 'a'.repeat(64), published_generation: 7 } } })
  })
  await page.goto('/cash'); await expect(page.getByRole('img', { name: /现金月度历史/ })).toBeVisible()
  const historyBefore = await page.getByLabel('现金逐月原件与策略', { exact: true }).textContent()
  await page.getByLabel('确认月份', { exact: true }).fill('2026-09'); await page.getByLabel('事实日期', { exact: true }).fill('2026-09-30')
  await page.getByRole('button', { name: '人工确认', exact: true }).click(); await page.getByRole('button', { name: '编辑事实', exact: true }).click()
  await page.getByLabel('现金金额（元）', { exact: true }).fill('1200'); await page.getByLabel('计划用途', { exact: true }).selectOption('gold')
  await page.getByRole('button', { name: '预览变更', exact: true }).click(); await page.getByRole('button', { name: '确认保存', exact: true }).click()
  await expect(page.getByRole('button', { name: '我已核对，确认此修改', exact: true })).toBeVisible(); expect(commits).toBe(0)
  await page.getByRole('button', { name: '我已核对，确认此修改', exact: true }).click()
  await expect(page.getByText('人工确认已保存。', { exact: true })).toBeVisible(); await expect.poll(() => reads).toBe(2)
  expect(await page.getByLabel('现金逐月原件与策略', { exact: true }).textContent()).toBe(historyBefore)
})
