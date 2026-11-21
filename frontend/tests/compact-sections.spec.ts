import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import strategyContract from './fixtures/strategy-contract.json' with { type: 'json' }

async function install(page: Page) {
  await installReads(page)
  await page.route('**/api/v1/strategies/**', route => route.fulfill({ json:
    new URL(route.request().url()).pathname.endsWith('/current/') ? strategyContract.current : strategyContract.history }))
}
test('eight business pages omit the decorative title block and retain their operations', async ({ page }) => {
  await install(page)
  for (const route of ['overview', 'equity', 'bonds', 'gold', 'cash', 'strategy', 'history', 'settings']) {
    await page.goto('/' + route)
    await expect(page.locator('nav a[aria-current="page"]')).toHaveCount(1)
    await expect(page.locator('#main-content .eyebrow')).toHaveCount(0)
    for (const title of await page.locator('#main-content h1').all()) {
      expect((await title.boundingBox())!.height).toBeLessThanOrEqual(32)
    }
    if (route === 'settings') await expect(page.locator('[data-monitor-refresh]')).toHaveCount(1)
    else await expect(page.getByRole('button', { name: /^(重新读取|查询当前版本并保留草稿)$/ })).toHaveCount(0)
  }
})

test('monitor issue evidence toggles with the keyboard without writing account data', async ({ page }) => {
  const writes: string[] = []
  page.on('request', request => { if (request.url().includes('/api/v1/') && request.method() !== 'GET') writes.push(request.url()) })
  await install(page)
  await page.goto('/settings')
  const shortcut = page.locator('[data-open-problems]')
  await shortcut.press('Enter')
  const issue = page.locator('[data-problem-root="runtime-observation"]')
  const toggle = issue.locator(':scope > summary')
  await expect(issue).not.toHaveAttribute('open')
  await toggle.press('Enter')
  await expect(issue).toHaveAttribute('open', '')
  const evidence = issue.locator('details').filter({ has: page.locator('summary', { hasText: '技术依据' }) })
  await evidence.locator('summary').press('Enter')
  await expect(evidence).toContainText('OBSERVATION_PROFILE_UNVERIFIED')
  await evidence.locator('summary').press('Space')
  await expect(evidence).not.toHaveAttribute('open')
  await toggle.press('Space')
  await expect(issue).not.toHaveAttribute('open')
  await page.keyboard.press('Escape')
  await expect(shortcut).toBeFocused()
  await assertViewport(page, 390)
  expect(writes).toEqual([])
})

test('strategy: a draft survives collapse and remains unpublished until batch save', async ({ page }) => {
  const writes: string[] = []
  page.on('request', request => { if (request.url().includes('/api/v1/') && request.method() !== 'GET') writes.push(request.url()) })
  await install(page); await page.goto('/strategy')
  await expect(page.locator('[data-strategy-field]')).toHaveCount(55)
  const top = page.locator('details.top-group'), toggle = top.locator(':scope > summary')
  await expect(top).toHaveAttribute('open', '')
  const field = page.locator('[data-strategy-field="allocation.equity.upper"]')
  await field.getByRole('button').click()
  await field.locator('input').fill('60')
  await field.locator('input').press('Enter')
  await expect(page.getByRole('button', { name: '保存并应用全部修改' })).toBeVisible()
  await toggle.click(); await expect(top).not.toHaveAttribute('open', '')
  await toggle.click(); await expect(field.getByRole('button')).toContainText('60')
  await expect(page.getByRole('button', { name: '保存并应用全部修改' })).toBeVisible()
  expect(writes).toEqual([])
})
