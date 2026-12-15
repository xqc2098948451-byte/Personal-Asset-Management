import { expect, test } from '@playwright/test'
import { installReads } from './read-support'
import strategyContract from './fixtures/strategy-contract.json' with { type: 'json' }

test('eight pages update through GET without reload controls, preserving open sections', async ({ page }, info) => {
  await installReads(page, { '/api/v1/bonds/market-data/': { schema_version: 'bond-market-read-v1', observed_at: '2026-10-31T02:00:00Z', data: { contracts: [], quote_count: 0, sources: [] } } })
  await page.route('**/api/v1/strategies/**', route => route.fulfill({ json:
    new URL(route.request().url()).pathname.endsWith('/current/') ? strategyContract.current : strategyContract.history }))
  const reads = new Map<string, number>(), writes: string[] = []
  page.on('request', request => {
    const path = new URL(request.url()).pathname
    if (!path.startsWith('/api/v1/')) return
    if (request.method() !== 'GET') writes.push(path)
    else reads.set(path, (reads.get(path) ?? 0) + 1)
  })
  await page.clock.install()
  for (const [view, endpoint] of Object.entries({ overview: 'overview', equity: 'equity', bonds: 'bonds', gold: 'gold',
    cash: 'cash', strategy: 'strategies/current', history: 'history', settings: 'system/health' })) {
    await page.goto('/' + view)
    const path = '/api/v1/' + endpoint + '/'
    await expect.poll(() => reads.get(path) ?? 0).toBeGreaterThan(0)
    await expect(page.locator('#main-content')).not.toContainText('正在读取资料…')
    await expect(page.getByRole('button', { name: /^重新读取/ })).toHaveCount(0)
    const fold = page.locator('details.collapsible-section').first()
    if (await fold.count()) await fold.locator(':scope > summary').click()
    const before = reads.get(path) ?? 0
    await page.clock.fastForward(61_000)
    await expect.poll(() => reads.get(path) ?? 0).toBeGreaterThan(before)
    if (await fold.count()) await expect(fold).toHaveAttribute('open')
  }
  expect(writes).toEqual([])
  await page.screenshot({ path: info.outputPath('automatic-settings-desktop.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({ path: info.outputPath('automatic-settings-mobile.png'), fullPage: true })
})

test('strategy draft survives timer updates', async ({ page }) => {
  await installReads(page)
  let reads = 0
  await page.route('**/api/v1/strategies/**', route => {
    reads++
    return route.fulfill({ json: new URL(route.request().url()).pathname.endsWith('/current/') ? strategyContract.current : strategyContract.history })
  })
  await page.clock.install(); await page.goto('/strategy')
  const input = page.locator('[data-strategy-field="allocation.equity.lower"] input')
  await expect(input).toHaveValue('55')
  const before = reads
  // A lower bound above the upper bound blocks both autosave and background replacement.
  await input.fill('99')
  await input.press('Enter')
  await expect(page.locator('.strategy-status')).toContainText('需检查输入')
  await page.clock.fastForward(61_000)
  await expect(input).toHaveValue('99')
  expect(reads).toBe(before)
  await input.fill('55')
  await input.press('Enter')
  await page.clock.fastForward(61_000)
  await expect.poll(() => reads).toBeGreaterThan(before)
  await expect(input).toHaveValue('55')
})
