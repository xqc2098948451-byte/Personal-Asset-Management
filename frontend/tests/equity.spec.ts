import { test, expect } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
test('WU032 six sections, fund-pool scope switching, manual confirmation and viewports', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page); await page.goto('/equity')
  for (const section of ['总览', '持仓基金', '定投状态', '基金池', '执行约束', '风险分析']) await expect(page.getByRole('heading', { name: section, exact: true })).toBeVisible()
  await expect(page.getByText(/当前资料：S&P 500/)).toBeVisible()
  await page.getByLabel('基金池指数范围').selectOption('nasdaq100')
  await expect(page.getByText(/当前资料：Nasdaq 100/)).toBeVisible()
  await expect(page.getByRole('table').filter({ has: page.getByRole('columnheader', { name: '官方直销资格', exact: true }) })).toBeVisible()
  for (const width of [1440, 1280, 620, 390]) { await assertViewport(page, width); await page.screenshot({ path: info.outputPath(`equity-${width}.png`), fullPage: true }) }
  await page.getByRole('button', { name: '人工确认', exact: true }).click()
  await expect(page.getByRole('dialog', { name: '股票 · 人工确认' })).toBeVisible()
  await expect(page.getByText('读取确认资料失败。草稿保留在本标签页内存，请稍后重试。')).toBeVisible()
  expect(errors).toEqual([])
})
