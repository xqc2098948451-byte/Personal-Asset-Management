import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import strategyContract from './fixtures/strategy-contract.json' with { type: 'json' }

const settingsSections = ['系统健康', '数据源状态', '人工确认状态', '维护与备份']
const riskSections = ['投资风险与数据状态', '当前红色事项', '当前黄色事项', '信息事项', '未知与不可评估', '数据问题']
const strategySections = ['顶层配置区间', '股票子类区间', '债券控制', '现金口径', '数据新鲜度', '目标与规划假设', '再平衡']
async function install(page: Page) {
  await installReads(page)
  await page.route('**/api/v1/strategies/**', route => route.fulfill({ json:
    new URL(route.request().url()).pathname.endsWith('/current/') ? strategyContract.current : strategyContract.history }))
}
function section(page: Page, name: string) {
  return page.locator('details.collapsible-section').filter({ has: page.getByRole('heading', { name, exact: true }) })
}

test('all nine business pages omit the decorative title block and retain their operations', async ({ page }) => {
  await install(page)
  for (const route of ['overview', 'equity', 'bonds', 'gold', 'cash', 'strategy', 'risk', 'history', 'settings']) {
    await page.goto('/' + route)
    await expect(page.locator('nav a[aria-current="page"]')).toHaveCount(1)
    await expect(page.locator('#main-content h1, #main-content .eyebrow')).toHaveCount(0)
    await expect(page.getByRole('button', { name: /^(重新读取|查询当前版本并保留草稿)$/ })).toHaveCount(0)
  }
})

for (const [route, titles] of [['settings', settingsSections], ['risk', riskSections]] as const) {
  test(`${route}: requested sections start closed, toggle by keyboard, retain content and do not write`, async ({ page }) => {
    const writes: string[] = []
    page.on('request', request => { if (request.url().includes('/api/v1/') && request.method() !== 'GET') writes.push(request.url()) })
    await install(page); await page.goto('/' + route)
    for (const title of titles) {
      const fold = section(page, title), toggle = fold.locator(':scope > summary')
      await expect(toggle).toBeVisible()
      await expect(fold).not.toHaveAttribute('open')
      await toggle.focus(); await page.keyboard.press('Enter')
      await expect(fold).toHaveAttribute('open', '')
      await expect(fold.locator(':scope > :not(summary)').first()).toBeVisible()
      await page.keyboard.press('Space')
      await expect(fold).not.toHaveAttribute('open')
    }
    await assertViewport(page, 390)
    expect(writes).toEqual([])
  })
}

test('strategy: all seven groups retain 75 fields and drafts survive collapse/reopen', async ({ page }) => {
  const writes: string[] = []
  page.on('request', request => { if (request.url().includes('/api/v1/') && request.method() !== 'GET') writes.push(request.url()) })
  await install(page); await page.goto('/strategy')
  await expect(page.locator('[data-strategy-field]')).toHaveCount(75)
  for (const title of strategySections) {
    const fold = section(page, title)
    await expect(fold.locator(':scope > summary')).toBeVisible()
    await expect(fold).not.toHaveAttribute('open')
  }
  const top = section(page, '顶层配置区间'), toggle = top.locator(':scope > summary')
  await toggle.click()
  const upper = page.getByLabel('股票 上限 (%)', { exact: true })
  await upper.fill('60')
  await toggle.click(); await expect(upper).toBeHidden()
  await toggle.click(); await expect(upper).toHaveValue('60')
  const preview = page.getByRole('button', { name: '预览变更', exact: true })
  await expect(preview).toBeVisible()
  await upper.fill('invalid')
  await preview.click()
  await expect(page.locator('[data-validation-summary]')).toBeVisible()
  await toggle.click()
  await expect(top.getByText('有字段需核对', { exact: true })).toBeVisible()
  await toggle.click(); await upper.fill('60')
  await expect(top.getByText('有字段需核对', { exact: true })).toHaveCount(0)
  await expect(upper).toBeVisible()
  await expect(preview).toBeEnabled()
  await assertViewport(page, 390)
  expect(writes).toEqual([])
})
