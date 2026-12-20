import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { assertViewport, installReads, fullPageOptions } from './read-support'
import { clone, wire } from './fixtures/read'

async function historyRoutes(page: Page, options: { firstCommitUnavailable?: boolean; rejectCommit?: string; chainPages?: boolean } = {}) {
  await installReads(page)
  const writes: Array<{ path: string; key: string | undefined; body: unknown }> = []
  let attempts = 0
  await page.route('**/api/v1/history/**', async route => {
    const request = route.request(), url = new URL(request.url()), snapshot = url.pathname.includes('/snapshots/')
    if (url.pathname.endsWith('/preview/')) {
      await route.fulfill({ json: snapshot ? wire.history.snapshot_preview : wire.history.report_preview }); return
    }
    if (url.pathname.endsWith('/commit/')) {
      writes.push({ path: url.pathname, key: request.headers()['idempotency-key'], body: request.postDataJSON() })
      if (options.firstCommitUnavailable && attempts++ === 0) { await route.fulfill({ status: 503, json: { code: 'PERSISTENCE_BUSY' } }); return }
      if (options.rejectCommit) { await route.fulfill({ status: 409, json: { code: options.rejectCommit } }); return }
      const result = clone(snapshot ? wire.history.snapshot_commit : wire.history.report_commit)
      result.replayed = !!options.firstCommitUnavailable
      await route.fulfill({ status: 201, json: result }); return
    }
    if (url.pathname === '/api/v1/history/') { await route.fulfill({ json: wire.history.list }); return }
    let detail = clone(snapshot ? (url.searchParams.get('mode') === 'ORIGINAL' ? wire.history.snapshot_original : wire.history.snapshot_corrected)
      : url.pathname.includes(wire.history.annual_original.data.artifact_id) ? wire.history.annual_original
        : url.searchParams.get('mode') === 'ORIGINAL' ? wire.history.report_original : wire.history.report_corrected)
    if (snapshot && options.chainPages) {
      detail = clone(wire.history.snapshot_corrected); detail.data.mode = 'ORIGINAL'; detail.data.effective_hash = detail.data.original_hash
      detail.data.effective = clone(wire.history.snapshot_original.data.effective)
      const offset = Number(url.searchParams.get('amendment_offset') ?? 0)
      detail.data.amendment_pagination = { limit: 50, offset, count: 51 }
      detail.data.amendment_chain = [{ ...wire.history.snapshot_corrected.data.amendment_chain[0]!, reason: offset === 50 ? '更正链第二页来源' : '更正链第一页来源' }]
    }
    await route.fulfill({ json: detail })
  })
  return writes
}
async function selectMonthly(page: Page) {
  await page.getByRole('button', { name: '月度报告', exact: true }).click()
  await expect(page.locator('.report-host')).toBeVisible()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await openOriginalEvidence(page)
  await expect(page.locator('[data-effective-hash]')).toHaveText(wire.history.snapshot_original.data.original_hash)
}
async function openOriginalEvidence(page: Page) {
  const summary = page.locator('.technical-details > summary')
  await expect(summary).toBeVisible()
  if (!(await summary.evaluate(el => el.parentElement!.hasAttribute('open')))) await summary.click()
}
async function previewSnapshot(page: Page) {
  await page.locator('[name="revision-0"]').fill(wire.history.snapshot_request.corrections[0]!.revision_id)
  await page.locator('[name="correction-reason"]').fill(wire.history.snapshot_request.reason)
  await page.getByRole('button', { name: '预览更正', exact: true }).click()
  await expect(page.getByRole('heading', { name: /更正预览/ })).toBeVisible()
}

test('period report keeps composition, comparison, and the frozen total together in both themes', async ({ page }, info) => {
  const snapshot = clone(wire.history.snapshot_original)
  Object.assign(snapshot.data, { period_review: {
    opening_period: '2026-09', closing_period: '2026-10', opening_date: '2026-09-30', closing_date: '2026-10-31',
    opening_hash: null, movement_after: '2026-09-30', cash_movements: null, unexplained_cash_change: null, liabilities: null,
    daily_series: [80000,82300,81300,83000,82500,85000].map((net,i) => ({
      business_date: '2026-10-' + (26+i), net_worth: String(net), total_assets: String(net+15000),
      debt_principal: '15000', equity: String(net-40000), bond: '25000', gold: '10000', cash: '20000',
    })),
    assets: [
      { scope: 'equity', opening: '42000', closing: '45000', change: '3000' },
      { scope: 'bond', opening: '27000', closing: '25000', change: '-2000' },
      { scope: 'gold', opening: '10000', closing: '10000', change: '0' },
      { scope: 'cash', opening: '17000', closing: '20000', change: '3000' },
    ].map(row => ({ ...row, strategy_weight: null, target: null, status: null })),
    totals: { gross: { closing: '100000', change: '4000' }, net: { closing: '85000', change: '5000' } },
  } })
  await installReads(page, { [`/api/v1/history/snapshots/${snapshot.data.artifact_id}/`]: snapshot })
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.goto('/history')
  const dialog = page.getByRole('region', { name: '2026-10 · 月度报告' })
  const plot = dialog.getByRole('img', { name: /四类资产构成图/ })
  const assets = dialog.getByRole('list', { name: '期末资产明细' })
  for (const theme of ['light', 'dark'] as const) {
    if (theme === 'dark') await page.getByTitle('切换为深色', { exact: true }).click()
    await page.locator('[data-artifact]').click()
    await expect(dialog.locator('[aria-label="日度资产走势"] svg').first()).toBeVisible()
    await expect(plot.locator('span')).toHaveCount(4)
    await expect(plot.locator('pattern')).toHaveCount(0)
    await expect(dialog.locator('.donut-total')).toHaveCount(0)
    await expect(dialog.locator('.report-balances')).toContainText('85,000.00')
    await expect(dialog.locator('.report-balances .delta-badge')).toContainText('↑ +5,000.00 元')
    await expect(assets.getByRole('listitem')).toHaveCount(4)
    await expect(assets.getByRole('listitem').nth(1)).toContainText('25.00%')
    await expect(assets.getByRole('listitem').nth(1)).toContainText('↓ -2,000.00')
    await expect(assets.locator('i').first()).toHaveCSS('background-color', theme === 'light' ? 'rgb(79, 70, 229)' : 'rgb(129, 140, 248)')
    await expect(dialog.getByRole('img', { name: /期末资产比较/ }).locator('svg')).toBeVisible()
    expect(await dialog.locator('.attribution .bridge-summary').evaluate(el=>getComputedStyle(el).gridTemplateColumns.split(' ').length)).toBe(5)
    const ring = (await plot.boundingBox())!
    expect(ring.y).toBeLessThan((await assets.boundingBox())!.y)
    await expect(dialog.locator('.bridge-summary dt')).toHaveText(['股票','债券','黄金','净收支与其它','合计'])
    const title = (await dialog.locator('#history-report-title').boundingBox())!
    const metadata = (await dialog.locator('.report-meta').boundingBox())!
    expect(metadata.x).toBeGreaterThan(title.x + title.width)
    await dialog.screenshot({ path: info.outputPath(`period-report-${theme}.png`), animations: 'disabled' })
    await expect(dialog).toHaveCSS('background-color', theme === 'light' ? 'rgb(255, 255, 255)' : 'rgb(18, 21, 28)')
    for (const width of [1440, 768, 390, 320]) {
      await page.setViewportSize({ width, height: 844 })
      if (theme === 'light' && [390, 1440].includes(width)) {
        await page.screenshot({ path: info.outputPath(`report-${width}.png`), ...fullPageOptions })
      }
      await expect.poll(() => dialog.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    }
    await page.setViewportSize({ width: 1280, height: 900 })
    await expect(page.getByRole('dialog')).toHaveCount(0)
  }
  await page.setViewportSize({ width: 390, height: 844 })
  const tops = await dialog.locator('.bridge-summary > div').evaluateAll(items=>items.map(el=>el.getBoundingClientRect().top))
  expect(tops).toHaveLength(5)
  expect(new Set(tops).size).toBe(3)
  expect(tops).toEqual([...tops].sort((a,b) => a-b))
  expect((await plot.boundingBox())!.y + (await plot.boundingBox())!.height).toBeLessThan((await assets.boundingBox())!.y)
  expect(await dialog.evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true)
})

test('WU037 immutable history, original/corrected modes, null gaps, keyboard and four widths', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await historyRoutes(page); await page.goto('/history'); await selectMonthly(page)
  await expect(page.getByText('历史策略版本', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '已更正视图', exact: true }).click()
  await expect(page.locator('[data-effective-hash]')).toHaveText(wire.history.snapshot_corrected.data.effective_hash)
  await openOriginalEvidence(page)
  await page.getByRole('button', { name: '原件', exact: true }).click()
  await expect(page.locator('[data-effective-hash]')).toHaveText(wire.history.snapshot_original.data.original_hash)
  for (const width of [1440, 1280, 620, 390]) {
    await assertViewport(page, width)
    await page.screenshot({ path: info.outputPath(`history-${width}.png`), ...fullPageOptions })
  }
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await page.getByRole('button', { name: '半年度报告', exact: true }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByRole('region', { name: '2026-05 至 2026-10 · 半年度报告', exact: true })).toBeVisible()
  await expect(page.getByRole('img', { name: /月末资产走势/ }).locator('svg')).toBeVisible()
  await openOriginalEvidence(page)
  await expect(page.getByText('2026-05：缺月，无历史快照；图表保留空段。', { exact: true })).toBeVisible()
  await page.mouse.click(2, 2)
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await page.getByRole('button', { name: '年度报告', exact: true }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByRole('region', { name: '2025-11 至 2026-10 · 年度报告', exact: true })).toBeVisible()
  await openOriginalEvidence(page)
  await expect(page.getByText('应有 12 月', { exact: false })).toBeVisible()
  const original = page.getByRole('button', { name: '原件', exact: true }); await original.focus(); await page.keyboard.press('Enter')
  expect(await original.evaluate(el => getComputedStyle(el).outlineStyle)).not.toBe('none')
  expect(errors).toEqual([])
})

test('WU037 snapshot preview, explicit confirmation, ambiguous response and exact recovery', async ({ page }, info) => {
  const writes = await historyRoutes(page, { firstCommitUnavailable: true })
  let logoutRequests = 0
  await page.route('**/auth/logout/', async route => { logoutRequests++; await route.fulfill({ json: { authenticated: false } }) })
  await page.goto('/history'); await selectMonthly(page); await previewSnapshot(page)
  expect(writes).toHaveLength(0)
  await page.locator('[name="confirm-correction"]').check(); await page.getByRole('button', { name: '确认保存更正', exact: true }).click()
  await expect(page.getByRole('button', { name: '使用原请求重试', exact: true })).toBeEnabled()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.getByRole('button', { name: '年度报告', exact: true })).toBeDisabled()
  await page.getByRole('button', { name: '退出登录', exact: true }).click()
  await expect(page).toHaveURL(/\/history$/); expect(logoutRequests).toBe(0)
  await expect(page.getByRole('alert').filter({ hasText: /原请求/ }).first()).toBeVisible()
  await page.screenshot({ path: info.outputPath('history-unresolved.png'), ...fullPageOptions })
  await page.getByRole('button', { name: '使用原请求重试', exact: true }).click()
  await expect(page.getByText('已恢复原成功回执；更正已保存。', { exact: true })).toBeVisible()
  expect(writes).toHaveLength(2); expect(writes[1]).toEqual(writes[0]); expect(writes[0]!.key).toMatch(/^history-/)
  expect(Object.keys(writes[0]!.body as object).sort()).toEqual(['correction_request', 'preview'])
  expect(await page.locator('body').innerText()).not.toContain(wire.history.snapshot_preview.data.challenge)
  await assertViewport(page, 390)
  await page.getByRole('button', { name: '更多', exact: true }).click()
  await page.getByRole('button', { name: '退出登录', exact: true }).click()
  await expect(page).toHaveURL(/\/login(?:\?|$)/); expect(logoutRequests).toBe(1)
})

test('WU037 report preview and confirmed amendment keep source references', async ({ page }, info) => {
  const writes = await historyRoutes(page); await page.goto('/history')
  await page.getByRole('button', { name: '半年度报告', exact: true }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await openOriginalEvidence(page)
  await page.locator('[name="snapshot-amendment-0"]').fill(wire.history.report_request.snapshot_amendment_ids[0]!)
  await page.locator('[name="correction-reason"]').fill(wire.history.report_request.reason)
  await page.getByRole('button', { name: '预览更正', exact: true }).click()
  await expect(page.getByRole('heading', { name: /更正预览/ })).toBeVisible()
  await page.screenshot({ path: info.outputPath('history-report-preview.png'), ...fullPageOptions })
  await page.locator('[name="confirm-correction"]').check(); await page.getByRole('button', { name: '确认保存更正', exact: true }).click()
  await expect(page.getByText('更正已保存；原件保持不变。', { exact: true })).toBeVisible()
  expect(writes).toHaveLength(1); expect((writes[0]!.body as { correction_request: unknown }).correction_request).toEqual(wire.history.report_request)
})

test('WU037 expired preview 409 gives an honest rejection', async ({ page }) => {
  const writes = await historyRoutes(page, { rejectCommit: 'PREVIEW_EXPIRED' }); await page.goto('/history'); await selectMonthly(page); await previewSnapshot(page)
  await page.locator('[name="confirm-correction"]').check(); await page.getByRole('button', { name: '确认保存更正', exact: true }).click()
  await expect(page.getByRole('alert').filter({ hasText: 'PREVIEW_EXPIRED' })).toBeVisible(); expect(writes).toHaveLength(1)
})

test('WU037 correction chain uses its own pagination and keyboard controls', async ({ page }) => {
  await historyRoutes(page, { chainPages: true }); await page.goto('/history'); await selectMonthly(page)
  const next = page.getByRole('button', { name: '下一页更正链', exact: true }); await next.focus(); await page.keyboard.press('Enter')
  await expect(page.getByText('更正链第二页来源', { exact: false })).toBeVisible()
  await expect(page.getByRole('button', { name: '上一页更正链', exact: true })).toBeEnabled()
})

test('WU037 expired session preserves editing sources and requires a fresh validated preview after login', async ({ page }, info) => {
  await historyRoutes(page)
  let previews = 0, detailReads = 0
  page.on('request', request => { if (request.method() === 'GET' && request.url().includes('/history/snapshots/')) detailReads++ })
  await page.route('**/api/v1/history/snapshots/*/amendments/preview/', async route => {
    previews++
    if (previews === 1) await route.fulfill({ status: 403, json: { code: 'SESSION_EXPIRED' } })
    else await route.fulfill({ json: wire.history.snapshot_preview })
  })
  await page.route('**/auth/login/', route => route.fulfill({ json: { authenticated: true } }))
  await page.goto('/history'); await selectMonthly(page)
  await page.locator('[name="revision-0"]').fill(wire.history.snapshot_request.corrections[0]!.revision_id)
  await page.locator('[name="correction-reason"]').fill(wire.history.snapshot_request.reason)
  await page.getByRole('button', { name: '预览更正', exact: true }).click()
  await expect(page).toHaveURL(/\/login(?:\?|$)/)
  await page.getByLabel('账户', { exact: true }).fill('owner')
  await page.getByLabel('密码', { exact: true }).fill('synthetic-history-only')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page).toHaveURL(/\/history$/)
  await expect(page.locator('[name="revision-0"]')).toHaveValue(wire.history.snapshot_request.corrections[0]!.revision_id)
  await expect(page.locator('[name="correction-reason"]')).toHaveValue(wire.history.snapshot_request.reason)
  await expect(page.getByText(/已恢复未提交更正草稿/)).toBeVisible()
  await expect(page.locator('[data-commit]')).toHaveCount(0)
  expect(previews).toBe(1); expect(detailReads).toBeGreaterThanOrEqual(2)
  await page.screenshot({ path: info.outputPath('history-edit-draft-restored.png'), ...fullPageOptions })
  await page.getByRole('button', { name: '预览更正', exact: true }).click()
  await expect(page.getByRole('heading', { name: /更正预览/ })).toBeVisible(); expect(previews).toBe(2)
  await assertViewport(page, 390)
})

test('ledger export warns before download and keeps both formats together', async ({page}) => {
  await page.addInitScript(()=>localStorage.setItem('pam-privacy-mode','on'))
  await historyRoutes(page)
  await page.goto('/history')
  const bar = page.locator('.ledger-export')
  await expect(bar).toBeHidden()
  await page.getByRole('button',{name:'导出账本'}).click()
  await expect(page.getByRole('dialog', { name: '导出账本' })).toBeVisible()
  await expect(bar.getByText(/导出文件仍包含真实金额/)).toBeVisible()
  await bar.getByLabel('导出范围').selectOption('cashflow')
  for (const width of [1280,390,320]) {
    await page.setViewportSize({width,height:800})
    if (width !== 320) await page.screenshot({ path: test.info().outputPath(`export-${width}.png`) })
    const buttons = bar.getByRole('button')
    await expect(buttons).toHaveText(['导出 JSON','导出 CSV'])
    expect((await buttons.first().boundingBox())!.y).toBe((await buttons.last().boundingBox())!.y)
    expect(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  }
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: '导出账本' })).toBeFocused()
})
