import { expect, test } from '@playwright/test'
import { installReads } from './read-support'
import contract from './fixtures/strategy-contract.json' with { type: 'json' }

test('strategy panels, fields and summaries use their theme surfaces', async ({ page }) => {
  await installReads(page, {
    '/api/v1/strategies/current/': contract.current,
    '/api/v1/finance/state/': { data: null, business_date: '2026-10-26', data_generation: 0, expense_evidence: [] },
  })
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/strategy')
  const panels = page.locator('.strategy-content')
  await expect(panels).toHaveCount(4)
  for (const theme of ['light', 'dark'] as const) {
    if (theme === 'dark') await page.getByTitle('切换为深色', { exact: true }).click()
    await expect(page.locator('html')).toHaveAttribute('data-theme', theme)
    for (const tab of ['allocation', 'bond', 'goals', 'income'] as const) {
      await page.locator(`[data-strategy-tab="${tab}"]`).click()
      const panel = page.locator('.strategy-content:visible')
      const surface = theme === 'light' ? 'rgb(255, 255, 255)' : 'rgb(18, 21, 28)'
      const glass = theme === 'light' ? 'rgb(241, 244, 248)' : 'rgb(25, 29, 37)'
      const insetColor = tab === 'income' || tab === 'goals' ? glass : surface
      const card = tab === 'allocation' ? panel.locator(':scope > section').first() : panel
      await expect(card).toHaveCSS('background-color', surface)
      await expect(card).toHaveCSS('border-top-width', '1px')
      await expect(card).toHaveCSS('border-left-width', '1px')
      await expect(card).toHaveCSS('padding', tab === 'allocation' ? '16px 20px' : '22px')
      const inset = { allocation: '.strategy-field input', bond: '.strategy-field select', goals: '.goal-summary', income: '.income-summary' }[tab]
      await expect(panel.locator(inset).first()).toHaveCSS('background-color', insetColor)
      await expect(panel.locator(inset).first()).toHaveCSS('border-top-width', '1px')
    }
  }
})

test('overview and calculation parameters fit phone and tablet without document overflow', async ({ page }, info) => {
  await installReads(page, { '/api/v1/strategies/current/': contract.current,
    '/api/v1/strategies/': { data: [contract.current.data], pagination: { count: 1, limit: 20, offset: 0 } } })
  for (const route of ['overview', 'strategy']) {
    await page.goto('/' + route)
    await expect(page.locator('.common-card').first()).toBeVisible()
    if (route === 'strategy') await expect(page.locator('.strategy-status')).toContainText('参数已应用')
    for (const width of [390, 768]) {
      await page.setViewportSize({ width, height: 844 })
      await page.screenshot({ path: info.outputPath(`${route}-${width}.png`), fullPage: true })
      const layout = await page.evaluate(() => ({ width: innerWidth, scroll: document.documentElement.scrollWidth,
        outside: [...document.querySelectorAll('#main-content *')].filter(e => {
          const b = e.getBoundingClientRect(); return b.right > innerWidth && e.clientWidth > 0
        }).slice(0, 18).map(e => ({ tag: e.tagName, class: e.className, width: e.clientWidth, right: Math.round(e.getBoundingClientRect().right), overflow: getComputedStyle(e).overflowX, text: e.textContent?.slice(0, 35) })) }))
      expect(layout, JSON.stringify(layout)).toMatchObject({ width, scroll: width })
    }
  }
})

test('canonical login is a reloadable SPA document and does not GET the credential endpoint', async ({ page }) => {
  await page.route('**/auth/session/', r => r.fulfill({ status: 403, json: { code: 'AUTH_REQUIRED' } }))
  const credentialGets: string[] = []
  page.on('request', r => { if (new URL(r.url()).pathname.startsWith('/auth/login') && r.method() === 'GET') credentialGets.push(r.url()) })
  await page.goto('/equity')
  await expect(page).toHaveURL(/\/login\?next=/)
  await page.reload()
  await expect(page.getByLabel('账户')).toBeVisible()
  expect(credentialGets).toEqual([])
})
