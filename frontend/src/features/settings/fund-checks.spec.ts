import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import GoldView from '../../views/GoldView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import { ApiError } from '../../api/client'

const checkPath = '/api/v1/system/fund-checks/'
const stubs = { ManualControls: true, FundPool: true, GoldFundPool: true, MarketReferenceCards: true }
const views: Array<{ unmount(): void }> = []
afterEach(() => { for (const view of views.splice(0)) view.unmount() })
const checkMetric = { expected: '100', reported: '103', difference: '3', status: 'DIFFERENCE' }
function record(module: string, code: string) {
  return { id: module, fund_code: code, module, period: '2026-11', as_of_date: '2026-11-04', checked_at: '2026-11-05T03:15:00Z',
    comparison: { units: checkMetric, total_cost: checkMetric, market_value: checkMetric, unrealized_pl: checkMetric, unrealized_return: checkMetric },
    prediction: { reasons: ['FEE_UNCONFIRMED'], applications: [] } }
}
function plan(module: string, fund_code: string) {
  return { plan_id: module, module, fund_code, amount: '125.50', fee_status: module === 'gold' ? 'FEE_CONFIRMED' : 'FEE_UNCONFIRMED',
    confirmation: { application_date: '2026-11-09', expected_confirmation_date: '2026-11-11', waiting_open_days: 2, reason: null } }
}
const checks = { schema_version: 'system-read-v1', data: { rule_status: 'USER_RULE_UNVERIFIED',
  rows: [record('equity', '017641'), record('equity', '040047'), record('gold', '000307')],
  upcoming: [plan('equity', '017641'), plan('equity', '040047'), plan('gold', '000307')] } }
function page(component: typeof EquityView | typeof GoldView, overrides: Record<string, unknown>) {
  const view = mount(component, { props: { transport: fixtureTransport(overrides) }, global: { stubs } })
  views.push(view)
  return view
}

it.each([[EquityView, '017641', '000307', '申购费用未知'], [GoldView, '000307', '017641', '申购费用已确认']] as const)(
  'keeps each fund forecast and dated comparison in its own asset and tab', async (component, code, other, fee) => {
    const w = page(component, { [checkPath]: checks }); await flushPromises()
    const records = w.get('[data-panel="holdings"] [aria-label="持仓校对记录"]')
    for (const fact of [code, '3.00 元', '费用尚未核实', '2026-11-04', '2026-11-05 11:15:00']) expect(records.text()).toContain(fact)
    expect(records.text()).not.toContain(other); expect(records.text()).not.toContain('040047')
    expect(records.get('details').attributes('open')).toBeUndefined()
    await w.get('[data-tab="dca"]').trigger('click')
    const forecast = w.get('[data-panel="dca"] [aria-label="预计定投安排"]')
    for (const fact of [code, '125.50 元', '2026-11-09', '2026-11-11', fee]) expect(forecast.text()).toContain(fact)
    expect(forecast.text()).not.toContain(other); expect(forecast.text()).not.toContain('040047')
  })

it('binds purchase gaps to the exact holding and current run, independently of configuration gaps', async () => {
  const equity = clone(wire.assets.equity), holding = equity.data.holdings[0]!
  const other = { ...holding, holding_id: 'ffffffff-ffff-ffff-ffff-ffffffffffff', asset_code: '000001' }
  equity.data.holdings.push(other)
  equity.data.holdings.push({ ...holding, holding_id: holding.holding_id.replaceAll('-', '') + '-', asset_code: '000002' })
  const w = page(EquityView, { '/api/v1/equity/': equity, [checkPath]: checks }); await flushPromises()
  const rows = w.findAll('.holdings-table tbody tr')
  expect(rows[0]!.text()).toContain('申购状态缺少依据')
  expect(rows[1]!.text()).not.toContain('申购状态缺少依据')
  expect(rows[2]!.text()).not.toContain('申购状态缺少依据')
  const risk = clone(wire.assets.risk); risk.run_id = 'other-valuation'
  const mismatch = page(EquityView, { '/api/v1/risk/': risk, [checkPath]: checks }); await flushPromises()
  expect(mismatch.get('.holdings-table').text()).not.toContain('申购状态缺少依据')
  expect(mismatch.text()).toContain('批次')
  const config = clone(wire.assets.risk)
  config.data.data_issues = []
  for (const item of config.data.unknown_rules) {
    item.reason = 'EXECUTION_POLICY_MISSING'; item.missing_dependency_ids = ['configuration']
  }
  const onlyConfig = page(EquityView, { '/api/v1/risk/': config, [checkPath]: checks }); await flushPromises()
  expect(onlyConfig.get('.holdings-table').text()).not.toContain('申购状态缺少依据')
})

it('distinguishes expired previews and failed reads from a current empty schedule, and retries', async () => {
  const options: Record<string, unknown> = { [checkPath]: new ApiError(503, 'UNAVAILABLE') }
  const fallback = fixtureTransport()
  const transport = { async request<T>(path: string) {
    if (path !== checkPath) return fallback.request<T>(path)
    const reply = options[path]
    if (reply instanceof Error) throw reply
    return reply as T
  } }
  const view = mount(GoldView, { props: { transport }, global: { stubs } }); views.push(view); await flushPromises()
  await view.get('[data-tab="dca"]').trigger('click')
  const schedule = view.get('[data-panel="dca"] [aria-label="预计定投安排"]')
  expect(schedule.find('[role="alert"]').exists()).toBe(true)
  expect(schedule.text()).not.toContain('暂无预计定投')
  const empty = { schema_version: 'system-read-v1', data: { rule_status: 'USER_RULE_UNVERIFIED', rows: [], upcoming: [] } }
  options[checkPath] = { ...empty, display_snapshot: { schema_version: 1, scope: 'ACCOUNT', state: 'STALE', generated_at: '2026-11-01T00:00:00Z',
    valid_until: '2026-11-01T00:01:00Z', version: 'synthetic', reason: null } }
  await schedule.get('button').trigger('click'); await flushPromises()
  expect(schedule.text()).toContain('过期'); expect(schedule.text()).not.toContain('暂无预计定投')
  options[checkPath] = empty
  await schedule.get('button').trigger('click'); await flushPromises()
  expect(schedule.text()).toContain('暂无预计定投')
})

it('keeps a recorded nonzero share or return difference visible at its published precision', async () => {
  const sample = clone(checks), row = sample.data.rows[0]!
  row.comparison.units = { expected: '1.010001', reported: '1.010002', difference: '0.000001', status: 'DIFFERENCE' }
  row.comparison.unrealized_return = { expected: '0.02000000', reported: '0.02000001', difference: '0.00000001', status: 'DIFFERENCE' }
  const w = page(EquityView, { [checkPath]: sample }); await flushPromises()
  const records = w.get('[aria-label="持仓校对记录"]')
  expect(records.text()).toContain('0.000001 份')
  expect(records.text()).toContain('0.000001 个百分点')
})

it('shows date uncertainty and technical reasons for a forecast without confirmation calendar coverage', async () => {
  const scheduled = plan('equity', '017641')
  const schedule = { ...scheduled, confirmation: { ...scheduled.confirmation, expected_confirmation_date: null, reason: 'CALENDAR_UNKNOWN' } }
  const w = page(EquityView, { [checkPath]: { ...checks, data: { ...checks.data, upcoming: [schedule] } } }); await flushPromises()
  await w.get('[data-tab="dca"]').trigger('click')
  const forecast = w.get('[aria-label="预计定投安排"] tbody tr')
  expect(forecast.findAll('td')[1]!.text()).toContain('待核实')
  expect(forecast.findAll('td')[2]!.text()).toContain('开放日历未知')
})
