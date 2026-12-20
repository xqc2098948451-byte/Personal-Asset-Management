import { expect, test } from '@playwright/test'
import { installReads } from './read-support'
import { clone, wire } from './fixtures/read'
import returns from './fixtures/fund-returns-accepted-response.json' with { type: 'json' }
import goldPool from '../../backend/tests/fixtures/gold-fund-pool-v1.json' with { type: 'json' }

test('all five asset pages reuse recent reads on SPA return without a document reload', async ({ page }) => {
  const counts: Record<string, number> = {}
  let documents = 0
  await installReads(page, { '/api/v1/gold/fund-pool/?kind=quarter': goldPool })
  page.on('request', request => {
    const path = new URL(request.url()).pathname
    if (request.resourceType() === 'document') documents++
    counts[path] = (counts[path] ?? 0) + 1
  })
  await page.goto('/overview')
  await expect(page.locator('[data-metric-value]').first()).toBeVisible()
  for (const [path, label] of [['equity', '股票'], ['bonds', '债券'], ['gold', '黄金'], ['cash', '现金'], ['overview', '总览']]) {
    await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: label, exact: true }).click()
    await expect(page).toHaveURL(new RegExp(`/${path}$`))
    const content = () => page.locator(path === 'equity' || path === 'gold' ? '.holding-list' : '[data-metric-value]').first()
    await expect(content()).toBeVisible()
    const before = await content().textContent()
    const pivot = path === 'overview' ? 'equity' : 'overview'
    await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: path === 'overview' ? '股票' : '总览', exact: true }).click()
    await expect(page).toHaveURL(new RegExp(`/${pivot}$`))
    await expect(page.locator('.common-card').first()).toBeVisible()
    const reads = counts[`/api/v1/${path}/`]
    await page.getByRole('navigation', { name: '主导航' }).getByRole('link', { name: label, exact: true }).click()
    await expect(page).toHaveURL(new RegExp(`/${path}$`))
    await expect(content()).toHaveText(before!)
    expect(counts[`/api/v1/${path}/`]).toBe(reads)
  }
  expect(documents).toBe(1)
  await page.screenshot({ path: test.info().outputPath('asset-return.png'), fullPage: true })
})

test('gold report periods restore independently without a repeated request', async ({ page }) => {
  const annual = structuredClone(goldPool)
  annual.selected_kind = 'annual'
  annual.rows.forEach(row => { row.comparison.period = null as never })
  await installReads(page, { '/api/v1/gold/fund-pool/?kind=quarter': goldPool,
    '/api/v1/gold/fund-pool/?kind=annual': annual })
  const calls: string[] = []
  page.on('request', request => { if (request.url().includes('/gold/fund-pool/')) calls.push(request.url()) })
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/gold')
  await page.getByRole('tab', { name: '基金池', exact: true }).click()
  await expect(page.locator('.gold-fund-pool tbody tr').first()).toBeVisible()
  const quarter = await page.locator('.gold-fund-pool tbody').textContent()
  await page.getByLabel('黄金报告期', { exact: true }).selectOption('annual')
  await expect.poll(() => calls.length).toBe(2)
  await expect(page.getByText('正在读取资料…', { exact: true })).toHaveCount(0)
  await page.getByLabel('黄金报告期', { exact: true }).selectOption('quarter')
  await expect(page.locator('.gold-fund-pool tbody')).toHaveText(quarter!)
  expect(calls).toHaveLength(2)
})

test('US index and quarterly/annual selectors reuse their own results and keep numeric columns stable', async ({ page }) => {
  const calls: string[] = []
  await installReads(page)
  await page.route('**/api/v1/equity/fund-returns/**', route => {
    const url = new URL(route.request().url()), index = url.searchParams.get('index')
    const period = url.searchParams.get('kind') === 'year' ? '2025Y' : '2026Q3'
    calls.push(`${index}:${period}`)
    return route.fulfill({ json: returns.find(row => row.data.index === index && row.data.period === period) })
  })
  await page.goto('/equity')
  await page.getByRole('tab', { name: '基金池', exact: true }).click()
  await expect(page.locator('[data-fund-pool]:visible .pool-table tbody tr').first()).toBeVisible()
  await expect(page.locator('.fund-pool-filter-summary:visible')).toContainText('2026')
  const ranges = page.getByRole('group', { name: '基金池指数范围' })
  await ranges.getByRole('button', { name: '纳斯达克100', exact: true }).click()
  await expect(page.locator('.fund-pool-benchmark:visible')).toContainText('QQQM')
  await expect(page.locator('[data-fund-pool]:visible .pool-table tbody tr').first()).toBeVisible()
  await expect.poll(() => calls.length).toBe(2)
  await ranges.getByRole('button', { name: '标普500', exact: true }).click()
  await page.getByRole('combobox', { name: '基金池偏差数据', exact: true }).selectOption('year')
  await expect(page.locator('.fund-pool-filter-summary:visible')).toContainText('2025')
  const annual = await page.locator('td.pool-return-column:visible').first().textContent()
  await page.getByRole('combobox', { name: '基金池偏差数据', exact: true }).selectOption('quarter')
  await expect(page.locator('.fund-pool-filter-summary:visible')).toContainText('2026')
  await page.getByRole('combobox', { name: '基金池偏差数据', exact: true }).selectOption('year')
  await expect(page.locator('td.pool-return-column:visible').first()).toHaveText(annual!)
  expect(calls).toEqual(['SP500:2026Q3', 'NASDAQ100:2026Q3', 'SP500:2025Y'])
  await page.screenshot({ path: test.info().outputPath('pool-revisit.png'), fullPage: true })
})

test('cash keeps its values and selected filter through a timed-out background read and explicit recovery', async ({ page }) => {
  await page.clock.install()
  await installReads(page)
  let hang = false, finish!: () => void
  const pending = new Promise<void>(resolve => { finish = resolve })
  await page.route('**/api/v1/cash/', async route => {
    if (hang) await pending
    await route.fulfill({ json: clone(wire.assets.cash) }).catch(() => {})
  })
  await page.goto('/cash')
  const metric = page.locator('[data-metric-value]').first()
  await expect(metric).toBeVisible()
  const text = await metric.textContent()
  await page.getByText('现金日程', { exact: true }).click()
  const filter = page.getByRole('button', { name: '90天', exact: true })
  await filter.click()
  hang = true
  await page.clock.fastForward(60_001)
  await expect(metric).toHaveText(text!)
  await page.clock.fastForward(30_001)
  const alert = page.getByRole('alert').filter({ hasText: '资料读取超时' })
  await expect(alert).toContainText('保留上次成功视图')
  await expect(filter).toHaveAttribute('aria-pressed', 'true')
  await page.screenshot({ path: test.info().outputPath('cash-timeout-retained.png'), fullPage: true })
  hang = false; finish()
  await alert.getByRole('button', { name: '重试读取' }).click()
  await expect(alert).toHaveCount(0)
  await expect(metric).toHaveText(text!)
  await expect(filter).toHaveAttribute('aria-pressed', 'true')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({ path: test.info().outputPath('cash-recovered-mobile.png'), fullPage: true })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
})
