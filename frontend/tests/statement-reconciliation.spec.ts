import { expect, test } from '@playwright/test'
import { installReads } from './read-support'

for (const width of [1440, 390]) {
  test('fund holdings keep manual entry without statement preview at ' + width + 'px', async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await installReads(page)
    for (const path of ['/equity', '/gold']) {
      await page.goto(path)
      await expect(page.locator('[data-panel="holdings"] .entry-toolbar .add-entry')).toBeEnabled()
      await expect(page.getByRole('button', { name: '官方对账单' })).toHaveCount(0)
      await expect(page.getByRole('dialog', { name: '官方对账单' })).toHaveCount(0)
    }
  })
}
