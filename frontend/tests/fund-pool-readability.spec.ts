import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'

test('ten fund rows, CNY share limits and no candidate column', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page); await page.goto('/equity')
  await page.getByRole('tab', { name: '基金池', exact: true }).click()
  const active = page.locator('[data-fund-pool]:visible')
  const table = active.locator('.pool-table'), rows = table.locator('tbody tr')
  await expect(rows).toHaveCount(10)
  await expect(table.getByRole('columnheader', { name: /候选净值/ })).toHaveCount(0)
  await expect(table).not.toContainText(/主基金 \d{6}|CURRENCY_AMOUNT/)
  // The S&P fixture contains 14 CNY shares and seven USD shares outside this pool.
  await page.getByRole('button', { name: '下一页', exact: true }).click()
  await expect(rows).toHaveCount(4)
  await expect(page.getByRole('button', { name: '下一页', exact: true })).toBeDisabled()
  await page.getByRole('button', { name: '纳斯达克100', exact: true }).click()
  await active.getByLabel('基金池申购状态').selectOption('LIMITED')
  await expect(active.getByText(/第 1 页/)).toBeVisible()
  await expect(rows).toHaveCount(10)
  await expect(rows.filter({ has: page.getByRole('rowheader', { name: /000834/ }) })).toContainText('申购限额：100元（人民币）')
  await expect(table).not.toContainText(/012751|美元/)
  await expect(table).not.toContainText(/主基金 \d{6}|CURRENCY_AMOUNT/)
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await active.getByLabel('基金池份额', { exact: true }).scrollIntoViewIfNeeded()
    await page.screenshot({ path: info.outputPath(`fund-rows-${width}.png`), fullPage: true })
  }
  expect(errors).toEqual([])
})
