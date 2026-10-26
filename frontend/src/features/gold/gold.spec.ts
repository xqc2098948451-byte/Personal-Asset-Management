import { mount, flushPromises } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'
import GoldView from '../../views/GoldView.vue'
import ManualControls from '../read/ManualControls.vue'
import { api, ApiError } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import type { ReadTransport } from '../read/resource'

afterEach(() => { api.state.authenticated = null })
const options = (transport: ReadTransport = fixtureTransport()) => ({ props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } })

describe('WU034 current gold fund facts', () => {
  it('renders every frozen gold field and unavailable NAV without inventing aggregate values', async () => {
    const transport = fixtureTransport(), w = mount(GoldView, options(transport)); await flushPromises()
    for (const text of ['当前黄金基金', 'GOLD-HELD', '总份额', '总成本', '黄金市值', '浮动盈亏', '浮动收益率', '占投资资产比例', '黄金目标区间', '最新净值', '定投计划', '人工确认', '2026-10-12', 'NAV_MISSING', 'METRIC_NOT_PERSISTED_IN_RUN']) expect(w.text()).toContain(text)
    expect(w.text()).toContain('个人总资产占比未提供')
    expect(w.text()).toContain('黄金参考行情暂不可用')
    expect(transport.calls.some(call => call.path.includes('fund-pool'))).toBe(false)
    expect(w.findAll('[data-metric-value]').slice(0, 6).every(node => node.text() === '—')).toBe(true)
    w.unmount()
  })
  it('keeps original NAV and confirmation dates, zero-cost null return and pending attribution', async () => {
    const gold = clone(wire.assets.gold), row = gold.data.funds[0]!
    Object.assign(row.nav, { value: '2.5000', as_of_date: '2026-09-01', reason: null, valuation_binding: 'IN_CURRENT_RUN' })
    row.total_cost = '0'; row.unrealized_return.not_evaluated_reason = 'ZERO_COST'
    Object.assign(row.pending_fields, { kind: 'AMOUNT', amount: '18.25', attribution: 'UNKNOWN', included_in_cash: 'UNKNOWN', included_in_total_cost: 'UNKNOWN' })
    gold.data.data_status = 'STALE'
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': gold }))); await flushPromises()
    for (const text of ['2.5000', '2026-09-01', '2026-10-12', '18.25', 'ZERO_COST', '数据陈旧', '未知']) expect(w.text()).toContain(text)
    expect(w.get('.holdings-table tbody').findAll('td')[4]!.text()).not.toContain('0 %'); w.unmount()
  })
  it('renders actual plan frequency and dates without implying execution', async () => {
    const gold = clone(wire.assets.gold)
    gold.data.dca_plans = [{ holding_id: gold.data.funds[0]!.holding_id, plan_id: 'synthetic-plan', revision_id: 'synthetic-revision', amount: '55.25', unit: 'CNY', frequency_kind: 'MONTHLY', active: true, effective_date: '2026-09-01', as_of_date: '2026-10-12', confirmation: gold.data.last_confirmation[0], valuation_binding: 'IN_CURRENT_RUN' }] as never
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': gold }))); await flushPromises()
    for (const text of ['55.25', '每月', '计划启用', '2026-09-01', '不代表实际成交']) expect(w.text()).toContain(text)
    w.unmount()
  })
  it('renders evaluated high-precision monetary text without numeric conversion or invented fund identity', async () => {
    const gold = clone(wire.assets.gold)
    for (const [key, value] of Object.entries({ market_value: '9007199254740993.12', units: '12.500001', total_cost: '90.01', unrealized_pl: '1.02', unrealized_return: '0.01234567', current_weight: '0.12345678' })) {
      Object.assign(gold.data[key as keyof typeof gold.data]!, { value, state: 'EVALUATED', not_evaluated_reason: null })
    }
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': gold }))); await flushPromises()
    for (const text of ['9007199254740993.12', '12.500001', '1.234567', '12.345678']) expect(w.text()).toContain(text)
    expect(w.text()).not.toContain('9007199254740994'); w.unmount()
  })
  it.each(['FRESH', 'STALE', 'MISSING', 'CONFLICT'])('preserves module %s independently of server portfolio risk', async status => {
    const gold = clone(wire.assets.gold); gold.data.data_status = status
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': gold }))); await flushPromises()
    expect(w.find(`[data-state="${status}"]`).exists()).toBe(true); w.unmount()
  })
  it('rejects wire numeric amounts rather than silently changing the decimal contract', async () => {
    const gold = clone(wire.assets.gold); Object.assign(gold.data.market_value, { value: 100 })
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': gold }))); await flushPromises()
    expect(w.text()).toContain('返回数据不符合已发布合同'); expect(w.find('[data-metric-value]').exists()).toBe(false); w.unmount()
  })
  it('does not admit another asset module as a current gold fund', async () => {
    const gold = clone(wire.assets.gold); gold.data.funds[0]!.module = 'equity'
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': gold }))); await flushPromises()
    expect(w.text()).toContain('返回数据不符合已发布合同'); expect(w.text()).not.toContain('GOLD-HELD'); w.unmount()
  })
  it('filters gold findings while retaining independent server aggregate and unknown coverage', async () => {
    const w = mount(GoldView, options()); await flushPromises()
    expect(w.text()).toContain('无法可靠评估'); expect(w.text()).toContain('部分覆盖')
    const related = w.get('[aria-label="黄金未知与不可评估规则"]').text()
    expect(related).toContain('allocation_gold'); expect(related).not.toContain('allocation_bond')
    w.unmount()
  })
  it.each([0, 1])('keeps actual RED/YELLOW-with-unknown server case %s without recomputing the aggregate from gold rows', async index => {
    const risk = clone(wire.assets.risk); Object.assign(risk.data, wire.risk_cases[index]!.data)
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/risk/': risk }))); await flushPromises()
    const expected = index === 0 ? '需人工检查' : '无法可靠评估'
    expect(w.find(`[aria-label="投资风险：${expected}"]`).exists()).toBe(true)
    expect(w.text()).toContain(index === 0 ? '已知最严重风险：需人工检查' : '已知最严重风险：需关注')
    expect(w.text()).toContain('部分覆盖'); w.unmount()
  })
  it.each(['run_id', 'strategy_version_id', 'data_generation'] as const)('rejects risk %s mismatch while preserving gold facts', async field => {
    const risk = clone(wire.assets.risk)
    if (field === 'data_generation') risk[field]++; else risk[field] = 'different'
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/risk/': risk }))); await flushPromises()
    expect(w.text()).toContain('GOLD-HELD'); expect(w.text()).toContain('批次或策略不一致')
    expect(w.text()).not.toContain('allocation_gold'); w.unmount()
  })
  it('keeps holdings when risk service fails and exposes retry', async () => {
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/risk/': new ApiError(503, 'UNAVAILABLE') }))); await flushPromises()
    expect(w.text()).toContain('GOLD-HELD'); expect(w.find('[role="alert"]').exists()).toBe(true)
    expect(w.findAll('button').some(button => button.text() === '重试读取')).toBe(true); w.unmount()
  })
  it('renders empty funds, plans and confirmations explicitly', async () => {
    const gold = clone(wire.assets.gold); gold.data.funds = []; gold.data.dca_plans = []; gold.data.last_confirmation = []; gold.data.nav = []; gold.data.nav_date = []; gold.data.pending_fields = []
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': gold }))); await flushPromises()
    for (const text of ['暂无当前持仓', '暂无当前定投计划', '尚无人工确认记录']) expect(w.text()).toContain(text)
    w.unmount()
  })
  it.each([403, 503])('renders HTTP %s without fabricated valuation', async status => {
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': new ApiError(status, status === 403 ? 'OWNER_REQUIRED' : 'UNAVAILABLE') }))); await flushPromises()
    expect(w.find('[role="alert"]').exists()).toBe(true); expect(w.find('[data-metric-value]').exists()).toBe(false); w.unmount()
  })
  it('shows loading and discards data when session changes', async () => {
    let resolve!: (value: unknown) => void
    const fallback = fixtureTransport()
    const transport = { request: <T,>(path: string) => path === '/api/v1/gold/' ? new Promise<T>(done => { resolve = done as (value: unknown) => void }) : fallback.request<T>(path) }
    const w = mount(GoldView, options(transport)); await nextTick(); expect(w.text()).toContain('正在读取')
    api.state.sessionEpoch++; resolve(wire.assets.gold); await flushPromises()
    expect(w.text()).not.toContain('GOLD-HELD'); w.unmount()
  })
  it('uses gold manual controls and refreshes captured facts after saved', async () => {
    const transport = fixtureTransport(), w = mount(GoldView, options(transport)); await flushPromises()
    expect(w.getComponent(ManualControls).props('module')).toBe('gold')
    expect(w.get('input[type="month"]').attributes('aria-label')).toBe('确认月份')
    expect(w.get('input[type="date"]').attributes('aria-label')).toBe('事实日期')
    const before = transport.calls.filter(call => call.path === '/api/v1/gold/').length
    w.getComponent(ManualControls).vm.$emit('saved', 'synthetic-confirmation'); await flushPromises()
    expect(transport.calls.filter(call => call.path === '/api/v1/gold/')).toHaveLength(before + 1)
    await w.get('button').trigger('click'); await flushPromises(); w.unmount()
  })
})
