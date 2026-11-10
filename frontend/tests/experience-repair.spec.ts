import { expect, test } from '@playwright/test'
import { installReads } from './read-support'
import contract from './fixtures/strategy-contract.json' with { type: 'json' }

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
  await expect(page.getByLabel('用户名')).toBeVisible()
  expect(credentialGets).toEqual([])
})
