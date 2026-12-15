import { expect, test } from '@playwright/test'
import { installReads, assertViewport } from './read-support'

test('horizontal index selection retains filter and names on desktop/mobile', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', e => errors.push(e.message))
  await installReads(page); await page.goto('/equity')
  await page.getByRole('tab', { name: '基金池' }).click()
  const pool = page.getByRole('group', { name: '基金池指数范围' })
  const sp = pool.getByRole('button', { name: '标普500', exact: true }), nasdaq = pool.getByRole('button', { name: '纳斯达克100', exact: true })
  await expect(sp).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByLabel('基金池限额信息')).toHaveCount(0)
  await page.getByRole('combobox', { name: '基金池申购状态' }).selectOption('LIMITED'); await nasdaq.click()
  await expect(nasdaq).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByLabel('基金池限额信息')).toHaveCount(0)
  await expect(page.getByRole('combobox', { name: '基金池申购状态' })).toHaveValue('LIMITED')
  await page.getByRole('combobox', { name: '基金池申购状态' }).selectOption('ALL')
  await expect(page.getByRole('rowheader', { name: /000834/ })).toContainText('大成纳斯达克100ETF联接(QDII)A')
  await expect(page.getByRole('columnheader', { name: '估值输入关系' })).toHaveCount(0)
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    const a = (await sp.boundingBox())!, b = (await nasdaq.boundingBox())!
    expect(Math.abs(a.y - b.y)).toBeLessThan(2)
    await page.screenshot({ path: info.outputPath(`fund-pool-${width}.png`), fullPage: true })
  }
  await sp.focus(); await page.keyboard.press('Enter'); await expect(sp).toHaveAttribute('aria-pressed', 'true')
  expect(errors).toEqual([])
})

test('risk analysis remains centralized while asset metrics and valuation dates remain', async ({ page }) => {
  const riskReads: string[] = []
  page.on('request', request => {
    if (new URL(request.url()).pathname === '/api/v1/risk/') riskReads.push(new URL(page.url()).pathname)
  })
  await installReads(page)
  for (const path of ['equity', 'bonds', 'gold', 'cash']) {
    await page.goto(`/${path}`)
    if (path === 'equity' || path === 'gold') {
      await expect(page.getByRole('list', { name: '基金持仓明细' }).getByRole('listitem').first()).toBeVisible()
    } else {
      await expect(page.locator('[data-metric-value]').first()).toBeVisible()
    }
    await expect(page.getByRole('status', { name: /^投资风险：/ })).toHaveCount(0)
    if (path === 'bonds') await expect(page.getByText(/^流动性：/)).toHaveCount(0)
  }
  expect(riskReads).toEqual(['/equity', '/gold'])
  await page.goto('/overview')
  await expect(page.getByRole('status', { name: /^投资风险：/ })).toHaveCount(0)
  await page.goto('/risk')
  await expect(page).toHaveURL(/\/overview$/)
  await expect(page.getByRole('region', { name: '资产与偿债提示' })).toBeVisible()
})
