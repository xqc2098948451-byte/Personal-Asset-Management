import { test, expect } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
test('holding actions remain visible and numeric headings align with values', async ({ page }) => {
  await installReads(page); await page.goto('/equity')
  const holdings = page.locator('.holdings-table')
  await holdings.scrollIntoViewIfNeeded()
  await expect(holdings.locator('tbody tr').first().getByRole('button', { name: '校对' })).toBeInViewport()
  for (const header of ['份额', '总成本', '当前市值', '浮动盈亏', '浮动收益率']) {
    const cell = holdings.getByRole('columnheader', { name: header, exact: true })
    expect(await cell.evaluate(element => getComputedStyle(element).textAlign)).toBe('right')
  }
  await page.getByRole('tab', { name: '定投计划' }).click()
  const plans = page.getByLabel('当前定投计划')
  await expect(plans.getByRole('columnheader')).toHaveText(['基金', '频率', '每期金额', '状态'])
  const firstPlan = plans.locator('tbody tr').first()
  await firstPlan.locator('summary').click()
  await expect(firstPlan).toContainText('生效日期 2026-10-12')
  await expect(firstPlan.getByRole('button', { name: '修改' })).toBeVisible()
  const amount = page.getByRole('columnheader', { name: /金额/ })
  expect(await amount.evaluate(element => getComputedStyle(element).textAlign)).toBe('right')
  const frequency = page.getByRole('columnheader', { name: '频率', exact: true })
  expect(await frequency.evaluate(element => getComputedStyle(element).textAlign)).toBe('left')
})
test('WU032 four sections, fund-pool scope switching, manual confirmation and viewports', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page); await page.goto('/equity')
  for (const section of ['总览', '持仓基金', '定投状态', '基金池']) await expect(page.getByRole('heading', { name: section, exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: '执行约束', exact: true })).toHaveCount(0)
  await expect(page.getByText(/当前资料：S&P 500/)).toBeVisible()
  await page.getByRole('group', { name: '基金池指数范围' }).getByRole('button', { name: '纳斯达克100', exact: true }).click()
  await expect(page.getByText(/当前资料：Nasdaq 100/)).toBeVisible()
  await expect(page.getByRole('table').filter({ has: page.getByRole('columnheader', { name: '官方直销资格', exact: true }) })).toBeVisible()
  for (let i = 0; i < 5; i++) await page.getByRole('heading', { name: '基金池', exact: true }).locator('..').getByRole('button', { name: '下一页', exact: true }).click()
  for (const code of ['040047', '040048']) {
    const row = page.getByRole('row').filter({ has: page.getByRole('rowheader', { name: new RegExp(`^${code}`) }) })
    await expect(row).toContainText('不合格')
    await expect(row).toContainText('官方个人投资者直销资格排除')
    await expect(row).toContainText('V1 规则默认')
  }
  for (const width of [1440, 1280, 620, 390]) { await assertViewport(page, width); await page.screenshot({ path: info.outputPath(`equity-${width}.png`), fullPage: true }) }
  await page.getByRole('heading', { name: '持仓基金', exact: true }).locator('..').getByRole('button', { name: '添加', exact: true }).click()
  await expect(page.getByRole('dialog', { name: '股票 · 添加持仓' })).toBeVisible()
  await expect(page.getByText('读取确认资料失败。草稿保留在本标签页内存，请稍后重试。')).toBeVisible()
  expect(errors).toEqual([])
})
