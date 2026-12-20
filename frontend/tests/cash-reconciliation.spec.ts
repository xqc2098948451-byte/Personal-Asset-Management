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
    await page.getByRole('tab', { name: '资金对账' }).click()
    const panel = page.getByRole('tabpanel', { name: '资金对账' })
    await expect(panel).toContainText('现金总账 · 通过')
    await expect(panel).toContainText('工资依据 · 待核验')
    for (const label of ['模拟投资', '绑定定投扣款', '持仓在途输入']) await expect(panel.getByText(label, { exact: true })).toBeVisible()
    await expect(panel).toContainText('90071992547409.93')
    const rows = panel.locator('tbody tr')
    await expect(rows).toHaveCount(20)
    expect(await panel.locator('.table-scroll').evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
    await panel.getByRole('button', { name: '下一页' }).click()
    await expect(rows).toHaveCount(1)
    await expect(rows).toContainText('模拟申购')
    await panel.getByLabel('流水分类').selectOption('external')
    await expect(rows).toHaveCount(20)
    await expect(panel.getByRole('button', { name: '上一页' })).toBeDisabled()
    await assertViewport(page, width)
    await page.goto('/overview')
    await page.getByRole('button', { name: /全资产持仓/ }).click()
    await page.getByText('相关页面与资金操作').click()
    const jump = page.getByRole('link', { name: '偿债覆盖', exact: true }).first()
    await expect(jump).toHaveAttribute('href', '/cash?tab=liabilities&date=' + date + '#repayment-timeline')
    await assertViewport(page, width)
    await jump.click()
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
    await page.getByRole('tab', { name: '资金对账' }).click()
    await expect(panel).toContainText('A001 · ****')
    await expect(panel).not.toContainText('90071992547409.93')
    expect(await page.evaluate(() => ({ ...localStorage, ...sessionStorage }))).toEqual({ 'pam-privacy-mode': 'on' })
    expect(errors).toEqual([])
  })
}
