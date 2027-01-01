import { expect, test } from '@playwright/test'

test('the production build protects the shell and exposes only the login form to anonymous users', async ({ page }) => {
  await page.setViewportSize({ width: 941, height: 871 })
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  await page.route('**/auth/session/', route => route.fulfill({ status: 403,
    contentType: 'application/json', body: '{"code":"AUTH_REQUIRED"}' }))
  const response = await page.goto('/')
  expect(response?.status()).toBe(200)
  await expect(page).toHaveURL(/\/login(?:\?|$)/)
  await expect(page.getByRole('heading', { name: '登录', exact: true })).toBeAttached()
  await expect(page.locator('nav')).toHaveCount(0)
  await expect(page.getByLabel('账户')).toBeVisible()
  await expect(page.getByLabel('密码', { exact: true })).toHaveAttribute('type', 'password')
  await expect(page.getByRole('button', { name: '登录', exact: true })).toBeVisible()
  await expect(page.locator('form')).toHaveCount(1)
  const panel = page.locator('section[aria-labelledby=login-title]')
  await expect(panel).toBeVisible()
  const box = await panel.boundingBox()
  expect(box?.width).toBeGreaterThanOrEqual(320)
  expect(box?.width).toBeLessThanOrEqual(420)
  await expect(page.getByText('PERSONAL ASSETS', { exact: true })).toHaveCount(0)
  expect(errors).toEqual([])
})
