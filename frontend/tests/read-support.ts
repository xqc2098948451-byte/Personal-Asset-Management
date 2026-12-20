import type { Page } from '@playwright/test'
import { expect, test } from '@playwright/test'
import { clone, wire } from './fixtures/read'

export async function installReads(page: Page, overrides: Record<string, unknown> = {}) {
  await test.info().attach('visual-environment', { contentType: 'application/json', body: JSON.stringify({
    browser: page.context().browser()?.version(), node: process.version, platform: process.platform,
    fixture_mode: 'isolated authorized synthetic backend DTO fixtures', initial_viewport: page.viewportSize(),
  }) })
  await page.route('**/auth/session/', route => route.fulfill({ json: { authenticated: true } }))
  await page.route('**/auth/csrf/', route => route.fulfill({ json: { csrfToken: 'synthetic-read-tests' } }))
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url()), name = url.pathname.replace('/api/v1/', '').replace(/\/$/, '')
    const aliases: Record<string, string> = { 'equity/fund-pool': 'pool', 'bonds/quotes': 'quotes', 'bonds/cashflows': 'cashflows',
      'system/health': 'health', 'system/settings': 'settings' }
    let value: unknown = (wire.assets as Record<string, unknown>)[aliases[name] ?? name]
    if (name === 'risk' && url.searchParams.get('current_or_resolved') === 'resolved') value = wire.assets.resolved
    if (name === 'history') value = wire.history.list
    if (name.startsWith('history/snapshots/')) value = url.searchParams.get('mode') === 'ORIGINAL' ? wire.history.snapshot_original : wire.history.snapshot_corrected
    if (name.startsWith('history/reports/')) value = url.searchParams.get('mode') === 'ORIGINAL' ? wire.history.report_original : wire.history.report_corrected
    value = overrides[url.pathname + url.search] ?? overrides[url.pathname] ?? value
    if (name === 'equity/fund-pool' && value) {
      const pool = clone(value) as typeof wire.assets.pool
      const bucket = url.searchParams.get('bucket'), limit = Number(url.searchParams.get('limit') ?? 50), offset = Number(url.searchParams.get('offset') ?? 0)
      const members = pool.data.members.filter(row => !bucket || row.target_index === bucket)
      pool.data.members = members.slice(offset, offset + limit); pool.pagination = { limit, offset, count: members.length }; value = pool
    }
    if (value === undefined) { await route.fulfill({ status: 404, json: { code: 'NOT_FOUND' } }); return }
    if (value instanceof Error) { await route.fulfill({ status: 503, json: { code: 'READ_UNAVAILABLE' } }); return }
    await route.fulfill({ json: value })
  })
}
export async function expandSections(page: Page, titles: readonly string[]) {
  for (const title of titles) {
    const section = page.locator('details.collapsible-section').filter({ has: page.getByRole('heading', { name: title, exact: true }) })
    const summary = section.locator(':scope > summary')
    await expect(summary).toBeVisible()
    if (!(await section.evaluate(element => element.hasAttribute('open')))) await summary.click()
  }
}
export async function assertViewport(page: Page, width: number, height = 950) {
  await page.setViewportSize({ width, height })
  try {
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  } catch {
    const layout = await page.evaluate(() => [...document.querySelectorAll('body,.workspace,#main-content,.read-page,.read-page>section,.read-page>details,.read-page p,.read-actions')]
      .map(el => ({ element: `${el.tagName}.${el.className}`, right: Math.round(el.getBoundingClientRect().right), width: el.clientWidth, scroll: el.scrollWidth }))
      .filter(row => row.right > innerWidth || row.scroll > row.width + 2).slice(0, 16))
    throw new Error(`Page overflow at ${width}px: ${JSON.stringify(layout)}`)
  }
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
  await page.screenshot({ path: test.info().outputPath(`viewport-${width}.png`), animations: 'disabled' })
}

// Expand the desktop scroll container for a document capture. On mobile the
// fixed navigation belongs at the end of the captured document, once.
export const fullPageOptions = {
  fullPage: true,
  style: `
    @media(min-width:651px) {
      .app-shell, .workspace { height:auto !important; overflow:visible !important; }
    }
    @media(max-width:650px) {
      .app-shell .mobile-nav { position:absolute !important; bottom:0 !important; }
    }`,
}
