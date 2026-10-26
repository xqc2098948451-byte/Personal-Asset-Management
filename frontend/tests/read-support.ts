import type { Page } from '@playwright/test'
import { expect } from '@playwright/test'
import { clone, wire } from './fixtures/read'

export async function installReads(page: Page, overrides: Record<string, unknown> = {}) {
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
export async function assertViewport(page: Page, width: number, height = 950) {
  await page.setViewportSize({ width, height })
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual([0, 0])
}
