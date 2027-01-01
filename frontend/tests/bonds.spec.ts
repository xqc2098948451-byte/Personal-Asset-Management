import { test, expect } from '@playwright/test'
import { installReads, assertViewport } from './read-support'
import { quotedBonds } from './fixtures/bond-quotes'
import { clone, wire } from './fixtures/read'
import { money, type ManualContext } from '../src/features/manual/types'

test('bond management uses the quote name and aligns its dates with the trade fields', async ({ page }) => {
  const row = wire.assets.bonds.data.holdings[0]!
  const quotes = quotedBonds()
  const quote = quotes.data.find(item => item.instrument_code === row.asset_code)!
  const context: ManualContext = {
    schema_version: 1, module: 'bond', period: '2026-11', data_generation: 7,
    previous_period: '2026-10', last_confirmation: null, previous_period_facts: [], carry_forward_candidates: [],
    base_revisions: { [row.holding_id]: { holding_revision: row.revision_id, dca_revision: null } },
    holdings: [{
      holding_id: row.holding_id, revision_id: row.revision_id, confirmation_id: row.confirmation_id,
      as_of_date: '2026-11-01', module: 'bond', bond_code: row.asset_code, archived: false,
      quantity: { basis: 'DIRECT_FACE_AMOUNT', face_amount: money('10000') }, total_cost: money('9900'),
      purchase_lots: [{ settlement_date: '2026-10-20', face_amount: money('10000'), total_cost: money('9900') }],
    }],
  }
  await page.clock.setFixedTime(new Date('2026-11-27T09:00:00Z'))
  await installReads(page, {
    '/api/v1/bonds/quotes/?limit=50&offset=0': quotes,
    '/api/v1/manual-confirmations/context/': { data: context },
  })
  await page.goto('/bonds')
  await page.getByRole('button', { name: '管理持仓，' + row.asset_code }).click()
  const drawer = page.getByRole('dialog', { name: `债券 · ${quote.name} ${row.asset_code}`, exact: true })
  await expect(drawer).toBeVisible()
  expect((await drawer.boundingBox())!.width).toBeCloseTo(560, 0)
  const [account, preview] = await Promise.all([
    drawer.getByRole('combobox', { name: '扣款现金账户' }).boundingBox(),
    drawer.getByRole('button', { name: '预览变更', exact: true }).boundingBox(),
  ])
  expect(account!.y + account!.height).toBeLessThan(preview!.y)
  const [month, asOf, settlement, shares] = await drawer.evaluate(element =>
    ['确认月份', '本模块事实截至日期', '本次买入结算日', '本次加仓份额（份，每份面值100元）']
      .map(label => element.querySelector(`input[aria-label="${label}"]`)!.getBoundingClientRect()))
  expect(month!.y).toBeCloseTo(asOf!.y, 0)
  expect(month!.x).toBeCloseTo(settlement!.x, 0)
  expect(asOf!.x).toBeCloseTo(shares!.x, 0)
  await drawer.getByRole('button', { name: '补录历史批次 / 余额纠错' }).click()
  await expect(drawer.getByLabel('债券余额计量方式')).toBeVisible()
})

test('holding type choices stay on one row and filter known and unknown types', async ({ page }) => {
  const response = clone(wire.assets.bonds)
  const known = response.data.holdings[0]!
  known.bond_type = 'TREASURY'
  response.data.holdings.push({ ...known, asset_id: 'unknown-bond', asset_code: '999001', holding_id: 'unknown-holding', bond_type: null })
  await installReads(page, { '/api/v1/bonds/': response })
  await page.goto('/bonds')
  const group = page.getByRole('group', { name: '持仓债券类型' })
  const rows = page.getByRole('list', { name: '债券持仓明细' }).getByRole('listitem')
  await expect(rows).toHaveCount(2)
  await group.getByRole('button', { name: '国债', exact: true }).click()
  await expect(rows).toHaveCount(1)
  await expect(rows.first()).toContainText('999000')
  await assertViewport(page, 390)
  const offsets = await group.getByRole('button').evaluateAll(buttons => buttons.map(button => button.getBoundingClientRect().top))
  expect(new Set(offsets).size).toBe(1)
  await group.getByRole('button', { name: '类型待核验' }).click()
  await expect(rows).toHaveCount(1)
  await expect(rows.first()).toContainText('999001')
})

test('WU033 bond sections, buy quotes and responsive wide-table display', async ({ page }, info) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message))
  const bonds = clone(wire.assets.bonds)
  const { dv01 } = bonds.data.holdings[0]!
  Object.assign(bonds.data, { presentation: { bands: [], positions: [{
    holding_id: bonds.data.holdings[0]!.holding_id, code: '999000', dv01, duration_contribution: dv01, risk_share: dv01,
  }] } })
  const context = { data: { context_hash:'fixture-only', run_id:'synthetic-run', as_of:'2026-10-12', benchmark:'0.02',
    missing_holdings:[], holdings:[{code:'999000',units:'10'}], instruments:[{code:'999000',name:'合成债券',buy:'100.50',sell:'99.50'}],
    basis:'QUOTE_DATE_T0_FEE_INCLUSIVE_TEMPORARY' } }
  await installReads(page, { '/api/v1/bonds/': bonds, '/api/v1/bonds/quotes/?limit=50&offset=0': quotedBonds(), '/api/v1/bonds/trial/context/': context }); await page.goto('/bonds')
  await expect(page.getByRole('heading', { name: '期限结构分布', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: '再平衡检查', exact: true })).toHaveCount(0)
  const holding = page.getByRole('list', { name: '债券持仓明细' }).getByRole('listitem').first()
  const bondName = quotedBonds().data.find(row => row.instrument_code === '999000')!.name
  await expect(holding.getByText(bondName, { exact: true })).toBeVisible()
  await expect(page.locator('.risk-breakdown').getByText(bondName, { exact: true })).toBeVisible()
  for (const label of ['市值（元）', '浮动盈亏', '浮动收益率', '成本年化回报 XIRR']) {
    await expect(holding.getByText(label, { exact: true }).locator('..').locator('dd')).toBeVisible()
  }
  const expand = holding.getByRole('button', { name: '持仓详情，999000', exact: true })
  await expect(holding.getByRole('button', { name: '管理持仓，999000', exact: true })).toBeVisible()
  await expect(holding.locator('.holding-actions')).toHaveCSS('grid-column-start', '4')
  await expect(holding.locator('.holding-market-value')).toHaveCSS('font-size', '13px')
  await expand.click()
  for (const label of ['到期日期', '买入成本（元）', '面额', '修正久期', 'DV01']) {
    await expect(holding.getByText(label, { exact: true })).toBeVisible()
  }
  await expand.click()
  await expect(holding.getByText('买入成本（元）', { exact: true })).toHaveCount(0)
  await page.getByRole('tab', { name: '行情' }).click()
  await expect(page.locator('[data-price-side="CLIENT_BUY"]')).toContainText('101.25')
  await expect(page.getByRole('columnheader').filter({ hasText: 'DV01' })).toContainText(/百元面额/)
  await expect(page.locator('[data-price-side="CLIENT_SELL"]')).toHaveCount(0)
  await page.getByRole('tab', { name: '组合试算' }).click()
  const code = page.getByRole('combobox', { name: '买入债券代码' })
  await expect(code).toHaveValue('')
  await expect(page.locator('datalist option[value="999000"]').first()).toHaveAttribute('label', /合成债券.*100.50/)
  await code.fill('999999')
  await expect(page.getByRole('button', {name:'查看试算结果'})).toBeDisabled()
  await code.fill('999000')
  await expect(page.getByRole('button', {name:'查看试算结果'})).toBeEnabled()
  await expect(page.getByLabel('债券组合试算').getByText(/合成债券 · 买入/)).toBeVisible()
  await expect(page.getByLabel(/预计支付总价/)).toHaveValue('')
  await page.getByRole('tab', { name: '现金流' }).click()
  await expect(page.getByRole('region', { name: '未来现金流' })).toContainText('部分持仓合同资料不足')
  await page.getByRole('tab', { name: '持仓' }).click()
  await expect(page.getByRole('tabpanel', { name: '持仓' }).getByRole('region', { name: '未来现金流' })).toHaveCount(0)
  for (const width of [1440, 1280, 620, 390]) { await assertViewport(page, width); await page.screenshot({ path: info.outputPath(`bonds-${width}.png`), fullPage: true }) }
  await page.getByRole('button', { name: '添加持仓', exact: true }).focus()
  await page.keyboard.press('Enter')
  const add = page.getByRole('dialog', { name: '债券 · 添加持仓' })
  await expect(add).toBeVisible()
  await expect(add.getByRole('heading', { name: '债券 · 添加持仓', exact: true })).toHaveCount(0)
  await expect(add.getByRole('button', { name: 'Close this dialog' })).toHaveCount(0)
  await expect(add.getByRole('alert')).toContainText('所请求的记录已不可用')
  await page.mouse.click(8, 100)
  await expect(add).toHaveCount(0)
  expect(errors).toEqual([])
})
test('WU033 independently unavailable sell price and missing source do not create a quote', async ({ page }) => {
  const quote = quotedBonds(); quote.data[0]!.client_sell_price.value = null
  quote.data[0]!.client_sell_price.availability = 'MISSING'; quote.data[0]!.client_sell_price.not_evaluated_reason = 'ACCEPTED_QUOTE_SIDE_UNAVAILABLE'
  await installReads(page, { '/api/v1/bonds/quotes/?limit=50&offset=0': quote }); await page.goto('/bonds')
  await expect(page.locator('[data-price-side="CLIENT_SELL"]')).toHaveCount(0)
  await page.getByRole('tab', { name: '行情' }).click()
  await expect(page.locator('[data-price-side="CLIENT_BUY"]')).toContainText('101.25')
  await expect(page.getByRole('button', { name: '按客户买入 YTM升序排序', exact: true })).toBeVisible()
})

test('contractual cashflows form a date timeline on narrow screens', async ({ page }, info) => {
  const cashflows = clone(wire.assets.cashflows)
  const bonds = clone(wire.assets.bonds)
  const holding = bonds.data.holdings[0]!
  Object.assign(holding, { maturity_date: '2028-05-15', face_amount: '89.00' })
  const amount = { ...clone(wire.assets.bonds.data.market_value), value: '89.00', state: 'EVALUATED', not_evaluated_reason: null }
  const entry = (date: string, instrument_code: string) => ({ date, instrument_code, amount, date_basis: 'CONTRACTUAL_DATE_ESTIMATE', received: false })
  const response = { ...cashflows, pagination: {limit:50,offset:0,count:3}, data: { ...cashflows.data, cashflows: [
    entry('2028-05-15', holding.asset_code), entry('2027-05-15', '250420'), entry('2027-05-15', '250421'),
  ] } }
  await installReads(page, { '/api/v1/bonds/': bonds, '/api/v1/bonds/cashflows/?limit=50&offset=0': response }); await page.goto('/bonds')
  await expect(page.getByRole('tab')).toHaveText(['持仓', '现金流', '行情', '组合试算'])
  await page.getByRole('tab', { name: '持仓' }).click()
  await expect(page.getByRole('tabpanel', { name: '持仓' }).getByRole('region', { name: '未来现金流' })).toHaveCount(0)
  await page.getByRole('tab', { name: '现金流' }).click()
  const section = page.getByRole('tabpanel', { name: '现金流' }).getByRole('region', { name: '未来现金流' })
  await expect(section).toBeVisible()
  const timeline = section.getByRole('group', { name: '合同回款日期' })
  const frame = section.getByRole('group', { name: '未来合同现金流时间轴' })
  await expect(frame).toHaveCSS('background-color', 'rgba(0, 0, 0, 0)')
  await expect(frame).toHaveCSS('border-top-width', '1px')
  await expect(frame).toHaveCSS('border-bottom-width', '1px')
  await expect(frame).toHaveCSS('border-left-width', '0px')
  await expect(timeline.locator('time')).toHaveText(['2027-05-15', '2028-05-15'])
  const rows=section.locator('tbody tr')
  await expect(page.getByLabel('所选日期回款明细').getByRole('columnheader')).toHaveText(['债券','回款类型','预计金额（元）','操作'])
  await expect(rows).toHaveCount(2)
  await expect(rows.first().getByRole('cell', { name: '未提供', exact: true })).toBeVisible()
  await timeline.getByRole('button').last().click()
  await expect(rows).toHaveCount(1)
  await expect(timeline.getByRole('button').last()).toHaveAttribute('data-maturity', 'true')
  await expect(rows.getByRole('button', { name: '去组合试算续作' })).toBeVisible()
  await assertViewport(page, 390)
  await timeline.screenshot({ path: info.outputPath('cashflow-timeline-390.png') })
  await rows.getByRole('button', { name: '去组合试算续作' }).click()
  await expect(page.getByRole('tab', { name: '组合试算' })).toHaveAttribute('aria-selected', 'true')
  await expect(page.getByRole('tabpanel', { name: '组合试算' }).locator('.trial-budget')).toContainText('89.00 元')
})
