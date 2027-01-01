import { test, expect } from '@playwright/test'
import { assertViewport, installReads } from './read-support'
import { code, date, reads, reconciliation } from './fixtures/reconciliation'

for (const width of [1440, 390]) {
  test('资金对账和偿债跨页定位 ' + width, async ({ page }) => {
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    await page.setViewportSize({ width, height: 950 })
    await installReads(page, reads)
    await page.route('**/api/v1/cash/reconciliation/**', route => {
      const params = new URL(route.request().url()).searchParams
      return route.fulfill({ json: reconciliation(params.get('filter')!, Number(params.get('offset')), Number(params.get('limit'))) })
    })
    await page.goto('/cash')
    await expect(page.getByRole('tab', { name: '差异核对' })).toHaveCount(0)
    await expect(page.locator('#cash-tab-reconciliation')).toHaveCount(0)
    await assertViewport(page, width)
    await page.goto('/cash?tab=liabilities&date=' + date + '#repayment-timeline')
    const timeline = page.locator('#repayment-timeline')
    await expect(timeline.locator('.chart-canvas svg')).toBeVisible()
    await expect(timeline).toBeInViewport()
    await expect(timeline.locator('.selected')).toContainText('工资 1,234.56')
    if (width === 390) {
      expect(await timeline.locator('.selected td').evaluateAll(cells =>
        cells.map(cell => getComputedStyle(cell, '::before').content))).toEqual(['"期初"', '"还款后"', '"缺口"', '"日终"'])
    }
    await timeline.locator('.selected summary').click()
    await expect(timeline.locator('.selected details')).not.toHaveAttribute('open')
    await assertViewport(page, width)
    await page.goto('/bonds')
    await page.getByRole('tab', { name: '现金流' }).click()
    const link = page.getByRole('link', { name: '查看偿债覆盖' })
    await expect(link).toHaveAttribute('href', '/cash?tab=liabilities&date=' + date + '&bond=' + code + '#repayment-timeline')
    await assertViewport(page, width)
    await link.click()
    await expect(timeline.locator('.matched')).toBeVisible()
    expect(await timeline.locator('.sources').evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
    await expect(timeline.locator('.matched')).toContainText('已结算 10.00 · 净额 89.00')
    await assertViewport(page, width)
    expect(await page.evaluate(() => indexedDB.databases())).toEqual([])
    await page.keyboard.press('Control+Shift+P')
    await expect(timeline).toHaveCount(0)
    await expect(page.getByRole('tabpanel', { name: '偿债覆盖' })).toContainText('未偿本金 ****')
    expect(await page.evaluate(() => ({ ...localStorage, ...sessionStorage }))).toEqual({ 'pam-privacy-mode': 'on' })
    expect(errors).toEqual([])
  })
}
