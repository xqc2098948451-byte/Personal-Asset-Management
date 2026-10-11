import { expect, test } from '@playwright/test'

test('the production build mounts only an empty skeleton', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  const response = await page.goto('/')
  expect(response?.status()).toBe(200)
  await expect(page.locator('#app > main')).toBeAttached()
  await expect(page.locator('body')).toHaveText('')
  await expect(page.locator('nav, a, button, input, form')).toHaveCount(0)
  expect(errors).toEqual([])
})
