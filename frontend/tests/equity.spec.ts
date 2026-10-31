import { test, expect } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
test('WU032 five sections, fund-pool scope switching, manual confirmation and viewports', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page); await page.goto('/equity')
  for (const section of ['总览', '持仓基金', '定投状态', '基金池', '执行约束']) await expect(page.getByRole('heading', { name: section, exact: true })).toBeVisible()
  await expect(page.getByText(/当前资料：S&P 500/)).toBeVisible()
  await page.getByRole('button', { name: '纳斯达克100', exact: true }).click()
  await expect(page.getByText(/当前资料：Nasdaq 100/)).toBeVisible()
  await expect(page.getByRole('table').filter({ has: page.getByRole('columnheader', { name: '官方直销资格', exact: true }) })).toBeVisible()
  for (let i = 0; i < 5; i++) await page.getByRole('button', { name: '下一页', exact: true }).click()
  for (const code of ['040047', '040048']) {
    const row = page.getByRole('row').filter({ has: page.getByRole('rowheader', { name: new RegExp(`^${code}`) }) })
    await expect(row).toContainText('不合格')
    await expect(row).toContainText('官方个人投资者直销资格排除')
    await expect(row).toContainText('V1 规则默认')
  }
  for (const width of [1440, 1280, 620, 390]) { await assertViewport(page, width); await page.screenshot({ path: info.outputPath(`equity-${width}.png`), fullPage: true }) }
  await page.getByRole('button', { name: '人工确认', exact: true }).click()
  await expect(page.getByRole('dialog', { name: '股票 · 人工确认' })).toBeVisible()
  await expect(page.getByText('读取确认资料失败。草稿保留在本标签页内存，请稍后重试。')).toBeVisible()
  expect(errors).toEqual([])
})
