import { expect, test } from '@playwright/test'
import { wire } from './fixtures/read'
import { installReads, fullPageOptions } from './read-support'
import contract from './fixtures/strategy-contract.json' with { type: 'json' }
import configuration from './fixtures/strategy-v4.json' with { type: 'json' }

test('v4 strategy keeps receipt rows outside the core grid and tabs visible during edits', async ({ page }) => {
  const current = { ...contract.current, data: { ...contract.current.data, schema_version: 4, configuration } }
  const overview = { ...wire.assets.overview, strategy_version_id:current.data.id }
  const rows = Object.fromEntries(['equity','bond','gold','cash','sp500','nasdaq100','china_low_vol_dividend'].map(k => [k,{ weight:'0.1', boundary_gap:'2' }]))
  const state = { rows, personal_total:'100', strategic_base:'80', us_share:'0.6', over_cap:false, floor_shortfall:'0' }
  await installReads(page, {
    '/api/v1/overview/':overview,
    '/api/v1/portfolio/trial/':{ ...overview, data:{before:state, after:state, floor_delta:'0'} },
    '/api/v1/strategies/current/': current,
    '/api/v1/strategies/presets/': { data: { presets: { BALANCED: configuration } } },
    '/api/v1/strategies/': contract.history,
    '/api/v1/strategies/capital/': {
      ...overview,
      data: {
        assessment_id: 'fixture', current: true, phase: 'ACTIVE', downshift_mode: 'MANUAL', can_confirm: false,
        pending_savings: [{ event_key: 'receipt', amount_minor: 10000, kind: 'SALARY', label: '月薪', as_of_date: '2026-10-10' }],
        report: { tactical_reserved_minor: 0, tactical_frozen:true,
          plan:{ buy_minor:{equity:0,bond:123,gold:0}, q1_minor:{}, unallocated_minor:10 }, floor: { state: 'COVERED', tier1_minor: 200,
          tier2_minor: 600, cash_used_minor: 600, bond_used_minor: 0, tier1_gap_minor: 0, shortfall_minor: 0 } },
      },
    },
  })
  await page.goto('/strategy')
  await expect(page.locator('.strategy-sticky ~ .preset-bar')).toBeVisible()
  await expect(page.locator('.execution')).toHaveCount(0)
  for (const width of [320,390,768,1440]) {
    await page.setViewportSize({width,height:800})
    expect(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  }
  await page.setViewportSize({ width: 390, height: 844 })
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 844 })
    await page.screenshot({ path: test.info().outputPath(`strategy-${width}.png`), ...fullPageOptions })
  }
  const preset = page.getByRole('button', { name: '应用预设' })
  await preset.click()
  const preview = page.getByRole('dialog', { name: '预设变更预览' })
  await expect(preview).toBeVisible()
  await page.screenshot({ path: test.info().outputPath('preset-390.png') })
  expect(await preview.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  await page.keyboard.press('Escape')
  await expect(preview).toHaveCount(0)
  await expect(preset).toBeFocused()
  const group = page.locator('.allocation-group').first()
  await expect(group.locator('.midpoint strong')).toHaveText('100.0%')
  await expect(group.locator('tbody tr').first()).toHaveCSS('display', 'grid')
  expect(await group.locator('table').evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  const lower = group.locator('[data-strategy-field="allocation.equity.lower"] input')
  await lower.fill('53')
  await expect(group.locator('.midpoint strong')).toHaveText('99.0%')
  await lower.fill('55')
  await expect(group.locator('.midpoint strong')).toHaveText('100.0%')
  await page.setViewportSize({ width: 1440, height: 800 })
  await page.locator('.capital-alert button').click()
  await expect(page.locator('.preset-bar')).toHaveCount(0)
  await page.getByRole('button',{name:'一键填入试算'}).click()
  await expect(page.locator('.trial .prompt')).toBeInViewport()
  await expect(page.locator('.comparison')).toHaveCount(0)
  await page.getByRole('button',{name:'开始试算'}).click()
  await expect(page.locator('.asset-comparison')).toHaveCount(7)
  const core = page.locator('.capital-core-grid')
  const pending = page.locator('.capital-pending-panel')
  await expect(pending).toContainText('按当前规则切分')
  for (const [width, columns] of [[1440, 3], [800, 2], [799, 2], [768, 2], [390, 1], [320, 1]] as const) {
    await page.setViewportSize({ width, height: 700 })
    const mobile = width < 800
    // Wait for the changing sidebar before comparing widths from consecutive layout reads.
    if (columns === 2) await expect(page.locator('.sidebar')).toHaveCSS('width', '58px')
    await expect(page.locator(columns === 3 ? '.workbench table' : '.asset-summaries')).toBeVisible()
    if (columns === 1) {
      const first = page.locator('.asset-summaries details').first()
      await first.locator('summary').click()
      await expect(first.locator('.gaps')).toBeVisible()
      await first.locator('summary').click()
    }
    for (const [selector,count] of [['.budget-tiles',mobile?2:4],['.trial-inputs',mobile?2:3]] as const) {
      expect(await page.locator(selector).evaluate(el=>getComputedStyle(el).gridTemplateColumns.split(' ').length)).toBe(count)
    }
    expect(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await expect(page.locator('.trial-inputs input').first()).toHaveCSS('height',mobile?'44px':'40px')
    expect(await core.evaluate(el => getComputedStyle(el).gridTemplateColumns.split(' ').length)).toBe(1)
    const grid = (await core.boundingBox())!, panel = (await pending.boundingBox())!
    expect(panel.width).toBeCloseTo(grid.width, 0)
    expect(panel.y).toBeGreaterThanOrEqual(grid.y + grid.height)
    expect(await pending.locator('.saving-row').evaluate(el => getComputedStyle(el).gridTemplateRows.split(' ').length))
      .toBe(columns === 1 ? 2 : 1)
  }
  await page.locator('[data-strategy-tab="bond"]').click()
  await page.locator('[data-strategy-tab="execution"]').click()
  await expect(page.locator('.trial input').first()).toHaveValue('1.23')
  await page.locator('[data-strategy-tab="bond"]').click()
  await expect(page.locator('[data-reset-group="bond"]')).toHaveText('按均衡预设恢复债券组')
  await page.locator('[data-bond-group="tenor"] button').click()
  for (const width of [1440, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 700 })
    await page.locator('[data-bond-group="tenor"] input').last().scrollIntoViewIfNeeded()
    const sticky = page.locator('.strategy-sticky')
    await expect(sticky).toBeInViewport({ ratio: 1 })
    await expect(sticky).toHaveCSS('backdrop-filter', 'blur(18px) saturate(1.15)')
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  }
})
