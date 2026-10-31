import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'

test('ten fund rows, one code, readable currency limits and no candidate column', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  await installReads(page); await page.goto('/equity')
  const table = page.locator('.pool-table'), rows = table.locator('tbody tr')
  await expect(rows).toHaveCount(10)
  await expect(table.getByRole('columnheader', { name: /候选净值/ })).toHaveCount(0)
  await expect(table).not.toContainText(/主基金 \d{6}|CURRENCY_AMOUNT/)
  await page.getByRole('button', { name: '下一页', exact: true }).click(); await expect(rows).toHaveCount(10)
  await page.getByRole('button', { name: '下一页', exact: true }).click(); await expect(rows).toHaveCount(1)
  await expect(page.getByRole('button', { name: '下一页', exact: true })).toBeDisabled()
  await page.getByRole('button', { name: '纳斯达克100', exact: true }).click()
  await page.getByLabel('基金池申购状态').selectOption('LIMITED')
  await expect(page.getByText(/第 1 页/)).toBeVisible()
  await expect(rows).toHaveCount(10)
  await expect(rows.filter({ has: page.getByRole('rowheader', { name: /^000834/ }) })).toContainText('申购限额：100元（人民币）')
  await expect(rows.filter({ has: page.getByRole('rowheader', { name: /^012751/ }) })).toContainText('申购限额：1美元')
  await expect(table).not.toContainText(/主基金 \d{6}|CURRENCY_AMOUNT/)
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await table.scrollIntoViewIfNeeded()
    await page.screenshot({ path: info.outputPath(`fund-rows-${width}.png`), fullPage: true })
  }
  expect(errors).toEqual([])
})
