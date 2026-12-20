import { expect, test } from '@playwright/test'
import sample from '../../backend/tests/fixtures/gold-fund-pool-v1.json' with { type: 'json' }
import { installReads, assertViewport } from './read-support'

test('signed gold deviation sorting uses mixed values before pagination at desktop and mobile widths', async ({ page }, info) => {
  await installReads(page)
  const data = structuredClone(sample)
  data.rows = data.rows.slice(0, 13)
  const values = ['0.20', '-0.10', '0.30', '-0.43', '0.50', '-0.60', '0.70', '-0.80', '0.90', '-1.00', '-9.00', '8.00', null]
  data.rows.forEach((row, index) => {
    for (const column of [row.comparison.report, row.comparison.common]) Object.assign(column,
      { deviation_pp: values[index], status: values[index] === null ? 'PENDING' : 'AVAILABLE' })
  })
  await page.route('**/api/v1/gold/fund-pool/**', route => route.fulfill({ json: data }))
  await page.setViewportSize({width:1440,height:900})
  await page.goto('/gold')
  await page.getByRole('tab', { name: '基金池' }).click()
  const pool = page.locator('.gold-fund-pool')
  const common = pool.getByRole('button', { name: /Au99.99相对收益/ })
  const report = pool.getByRole('button', { name: /报告基准偏差/ })
  await expect(pool.locator('tbody tr').first()).toContainText('008701')
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    const rows = pool.locator(width === 390 ? '.asset-list-card' : 'tbody tr')
    await expect(report).toHaveCount(0)
    await pool.getByRole('button', { name: '下一页' }).click()
    await expect(pool.getByText('第 2 / 2 页', { exact: true })).toBeVisible()
    for (const sort of [common, report]) {
      await sort.click()
      if (width === 390) await expect(sort).toHaveAccessibleName(/当前升序/)
      else await expect(pool.getByRole('columnheader', { name: sort === common ? /Au99.99相对收益/ : /报告基准偏差/ })).toHaveAttribute('aria-sort', 'ascending')
      await expect(rows.first()).toContainText('008143')
      await pool.getByRole('button', { name: '下一页' }).click()
      await expect(rows.last()).toContainText('008702')
      await sort.click()
      await expect(rows.first()).toContainText('008701')
      if (sort === common) {
        await pool.getByRole('button', { name: '国内黄金', exact: true }).click()
        await expect(common).toHaveCount(0)
        await expect(rows.first()).toContainText('000217')
      }
    }
    await pool.getByRole('button', { name: '全部', exact: true }).click()
    await expect(common).toBeVisible()
    await page.screenshot({ path: info.outputPath(`gold-signed-sort-${width}.png`), fullPage: true })
  }
})

test('gold pool bounded desktop/mobile reading, category filtering and period switch', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', e => errors.push(e.message))
  await installReads(page)
  await page.route('**/api/v1/gold/fund-pool/**', async route => {
    const data = structuredClone(sample)
    if (new URL(route.request().url()).searchParams.get('kind') === 'annual') {
      data.selected_kind = 'annual'
      for (const row of data.rows) {
        row.comparison.period = null as never
        row.comparison.nav_return_pct = null
        row.comparison.publication_date = null
        for (const column of [row.comparison.report, row.comparison.common]) Object.assign(column, { status: 'PENDING', deviation_pp: null, benchmark_return_pct: null, source: null, reason: 'NO_COMPLETE_PERIOD_REPORT' })
        Object.assign(row.comparison.report, { benchmark_name: null, benchmark_version: null, benchmark_changed: null, benchmark_change_note: null })
        row.comparison.common.endpoints = null
      }
    }
    await route.fulfill({ json: data })
  })
  await page.setViewportSize({width:1440,height:900})
  await page.goto('/gold')
  await page.getByRole('tab', { name: '基金池' }).click()
  const pool = page.locator('.gold-fund-pool')
  const commonSort = pool.getByRole('columnheader', { name: /Au99.99相对收益/ }).getByRole('button')
  await expect(pool.locator('tbody tr')).toHaveCount(10)
  await pool.getByRole('button', { name: '下一页' }).click()
  await expect(pool.getByText('第 2 / 5 页', { exact: true })).toBeVisible()
  await pool.getByRole('button', { name: '上一页' }).click()
  await expect(pool.locator('tbody tr').first()).toContainText('161116')
  await commonSort.click()
  await expect(pool.locator('tbody tr').first()).toContainText('007976')
  for (const width of [1440, 390]) {
    await assertViewport(page, width)
    await pool.getByRole('button', { name: '黄金QDII', exact: true }).click()
    const rows = pool.locator(width === 390 ? '.asset-list-card' : 'tbody tr')
    await expect(rows).toHaveCount(7)
    const row = sample.rows.find(item => item.code === '007976')!
    const shown = rows.filter({ hasText: '007976' })
    await expect(shown).not.toContainText(row.comparison.report.benchmark_name!)
    await expect(pool.getByRole('link', { name: '报告原文' })).toHaveCount(0)
    const value = shown.locator(width === 390 ? '.asset-list-figure' : 'td.numeric').last()
    await expect(value).toContainText(row.comparison.report.deviation_pp)
    if (width === 390) await expect(value).toContainText('百分点')
    else await expect(value).not.toContainText('个百分点')
    await expect(pool.getByRole('button', { name: '查看费率' })).toHaveCount(0)
    await pool.scrollIntoViewIfNeeded()
    await page.screenshot({ path: info.outputPath(`gold-pool-${width}.png`), fullPage: true })
    if (width === 390) {
      await shown.locator('summary').click()
      await expect(shown.locator('.asset-list-detail')).toBeVisible()
      await page.screenshot({ path: info.outputPath('gold-pool-390-comparisons.png'), fullPage: true })
      await shown.locator('summary').click()
    }
    await pool.getByRole('button', { name: '全部', exact: true }).click()
  }
  await pool.getByLabel('黄金报告期').selectOption('annual')
  await expect(pool.getByText('暂无已取得的完整年度报告', { exact: true })).toBeVisible()
  await expect(pool).not.toContainText('-8.47')
  await page.screenshot({ path: info.outputPath('gold-pool-annual-empty-390.png'), fullPage: true })
  expect(errors).toEqual([])
})
