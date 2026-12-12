import { expect, test } from '@playwright/test'
import { installReads } from './read-support'
import contract from './fixtures/strategy-contract.json' with { type: 'json' }
import configuration from './fixtures/strategy-v4.json' with { type: 'json' }

test('v4 strategy keeps receipt rows outside the core grid and tabs visible during edits', async ({ page }) => {
  const current = { ...contract.current, data: { ...contract.current.data, schema_version: 4, configuration } }
  await installReads(page, {
    '/api/v1/strategies/current/': current,
    '/api/v1/strategies/': contract.history,
    '/api/v1/strategies/capital/': {
      strategy_version_id: current.data.id,
      data: {
        assessment_id: 'fixture', current: true, phase: 'ACTIVE', downshift_mode: 'MANUAL', can_confirm: false,
        pending_savings: [{ event_key: 'receipt', amount_minor: 10000, kind: 'SALARY', label: '月薪', as_of_date: '2026-10-10' }],
        report: { tactical_reserved_minor: 0, plan: null, floor: { state: 'COVERED', tier1_minor: 200,
          tier2_minor: 600, cash_used_minor: 600, bond_used_minor: 0, tier1_gap_minor: 0, shortfall_minor: 0 } },
      },
    },
  })
  await page.goto('/strategy')
  const core = page.locator('.capital-core-grid')
  const pending = page.locator('.capital-pending-panel')
  await expect(pending).toContainText('按当前规则切分')
  for (const [width, columns] of [[1440, 3], [390, 1]] as const) {
    await page.setViewportSize({ width, height: 700 })
    expect(await core.evaluate(el => getComputedStyle(el).gridTemplateColumns.split(' ').length)).toBe(columns)
    const grid = (await core.boundingBox())!, panel = (await pending.boundingBox())!
    expect(panel.width).toBeCloseTo(grid.width, 0)
    expect(panel.y).toBeGreaterThanOrEqual(grid.y + grid.height)
    expect(await pending.locator('.saving-row').evaluate(el => getComputedStyle(el).gridTemplateRows.split(' ').length))
      .toBe(columns === 3 ? 1 : 2)
  }
  await page.locator('[data-strategy-tab="bond"]').click()
  await expect(page.locator('[data-reset-group="bond"]')).toHaveText('按均衡预设恢复债券组')
  await page.locator('[data-bond-group="tenor"] button').click()
  await page.locator('[data-bond-group="tenor"] input').last().scrollIntoViewIfNeeded()
  await expect(page.locator('.strategy-sticky')).toBeInViewport({ ratio: 1 })
})
