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
  it('filters locally and restores gold sorting', async () => {
    const w = mount(GoldView, options())
    await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    const search = w.get('.gold-filters input[type="search"]')
    await search.setValue('no-such-fund')
    expect(w.text()).toContain('没有符合条件的基金')
    await w.get('[aria-label="切换黄金排序方向"]').trigger('click')
    expect(w.get('[aria-label="切换黄金排序方向"]').text()).toContain('升序')
    await w.get('.gold-filters > button:last-child').trigger('click')
    expect((search.element as HTMLInputElement).value).toBe('')
    expect(w.get('[aria-label="切换黄金排序方向"]').text()).toContain('降序')
    w.unmount()
  })
  it('retains gold holding metrics and their missing states', async () => {
    const transport = fixtureTransport(), w = mount(GoldView, options(transport)); await flushPromises()
    expect(w.get('[aria-label="黄金持仓摘要"]').findAll('.metric-label').map(node => node.text()))
      .toEqual(['黄金市值', '总成本', '浮动盈亏', '浮动收益率'])
    const table = w.get('[aria-label="基金持仓明细"]')
    for (const text of ['GOLD-HELD', '份额', '总成本', '当前市值', '浮动盈亏', '浮动收益率']) expect(table.text()).toContain(text)
    const quarterRequests = () => transport.calls.filter(call => call.path === '/api/v1/gold/fund-pool/?kind=quarter')
    expect(quarterRequests()).toHaveLength(1)
    expect(w.find('.gold-fund-pool').exists()).toBe(false)
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(quarterRequests()).toHaveLength(1)
    expect(w.find('.gold-fund-pool').exists()).toBe(true)
    const profitLabel = table.findAll('dt').find(dt => dt.text() === '浮动盈亏')
    expect(profitLabel?.element.nextElementSibling?.textContent).not.toBe('0.00 元')
    w.unmount()
  })
  it('displays the NAV and its business date alongside zero-cost and pending facts', async () => {
    const gold = clone(wire.assets.gold), row = gold.data.funds[0]!
    Object.assign(row.nav, { value: '2.5000', as_of_date: '2026-09-01', reason: null, valuation_binding: 'IN_CURRENT_RUN' })
    row.total_cost = '0'; row.unrealized_return.not_evaluated_reason = 'ZERO_COST'
    Object.assign(row.pending_fields, { kind: 'AMOUNT', amount: '18.25', attribution: 'UNKNOWN', included_in_cash: 'UNKNOWN', included_in_total_cost: 'UNKNOWN' })
    gold.data.data_status = 'STALE'
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': gold }))); await flushPromises()
    for (const text of ['18.25', '未知']) expect(w.get('details.holding-pending').text()).toContain(text)
    const holdings = w.get('.holding-list')
    const returnLabel = holdings.findAll('dt').find(dt => dt.text() === '浮动收益率')
    expect(returnLabel?.element.nextElementSibling?.textContent).toContain('成本为零，收益率不可评估')
    expect(holdings.text()).toContain('2.5000（2026-09-01）')
    expect(returnLabel?.element.nextElementSibling?.textContent).not.toContain('0 %'); w.unmount()
  })
  it('renders actual plan frequency and dates without implying execution', async () => {
    const gold = clone(wire.assets.gold)
    gold.data.dca_plans = [{ holding_id: gold.data.funds[0]!.holding_id, plan_id: 'synthetic-plan', revision_id: 'synthetic-revision', amount: '55.25', unit: 'CNY', frequency_kind: 'MONTHLY', active: true, effective_date: '2026-09-01', as_of_date: '2026-10-12', confirmation: gold.data.last_confirmation[0], valuation_binding: 'IN_CURRENT_RUN' }] as never
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': gold }))); await flushPromises()
    const plan = w.get('[aria-label="当前定投计划"] tbody tr')
    expect(plan.findAll('td').slice(0, 3).map(td => td.text())).toEqual(['每月','55.25 元','启用'])
    expect(plan.get('.dca-actions-column').findAll('button').map(button => button.text())).toEqual(['修改', '删除'])
    expect(plan.get('th').text()).toContain('生效日期 2026-09-01')
    expect(w.text()).toContain('实际成交以确认记录为准')
    expect(w.find('details.dca-filters').exists()).toBe(false)
    await w.get('[data-dca-frequency="DAILY"]').trigger('click')
    expect(w.find('[aria-label="当前定投计划"] tbody tr').exists()).toBe(false)
    await w.get('[data-dca-frequency="MONTHLY"]').trigger('click')
    expect(w.find('[aria-label="当前定投计划"] tbody tr').exists()).toBe(true)
    expect(w.get('[data-dca-channel="ALL"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-panel="dca"] .add-entry').text()).toContain('添加定投')
    w.unmount()
  })
  it('renders evaluated high-precision monetary text without numeric conversion or invented fund identity', async () => {
    const gold = clone(wire.assets.gold)
    for (const [key, value] of Object.entries({ market_value: '9007199254740993.12', units: '12.500001', total_cost: '90.01', unrealized_pl: '1.02', unrealized_return: '0.01234567', current_weight: '0.12345678' })) {
      Object.assign(gold.data[key as keyof typeof gold.data]!, { value, state: 'EVALUATED', not_evaluated_reason: null })
    }
    const row = gold.data.funds[0]!
    row.units = '12.500001'
    row.total_cost = '90.01'
    for (const key of ['market_value', 'unrealized_pl', 'unrealized_return'] as const) {
      Object.assign(row[key], { value: gold.data[key].value, state: 'EVALUATED', not_evaluated_reason: null })
    }
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': gold }))); await flushPromises()
    for (const text of ['9007199254740993.12', '12.500001', '1.23', '90.01']) expect(w.text()).toContain(text)
    expect(w.text()).not.toContain('9007199254740994'); w.unmount()
  })
  it.each(['FRESH', 'STALE', 'MISSING', 'CONFLICT'])('keeps module %s diagnostics out of the business page', async status => {
    const gold = clone(wire.assets.gold); gold.data.data_status = status
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': gold }))); await flushPromises()
    expect(w.find(`[data-state="${status}"]`).exists()).toBe(false); w.unmount()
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
  it('renders empty funds, plans and confirmations explicitly', async () => {
    const gold = clone(wire.assets.gold); gold.data.funds = []; gold.data.dca_plans = []; gold.data.last_confirmation = []; gold.data.nav = []; gold.data.nav_date = []; gold.data.pending_fields = []
    const w = mount(GoldView, options(fixtureTransport({ '/api/v1/gold/': gold }))); await flushPromises()
    for (const text of ['暂无当前持仓', '暂无定投计划']) expect(w.text()).toContain(text)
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
    expect(w.getComponent(ManualControls).props('contextual')).toBe(true)
    expect(w.find('input[type="month"]').exists()).toBe(false)
    expect(w.findAll('button').some(button => button.text().includes('添加持仓'))).toBe(true)
    const before = transport.calls.filter(call => call.path === '/api/v1/gold/').length
    w.getComponent(ManualControls).vm.$emit('saved', 'synthetic-confirmation'); await flushPromises()
    expect(transport.calls.filter(call => call.path === '/api/v1/gold/')).toHaveLength(before + 1)
    await w.get('[aria-label="添加持仓"]').trigger('click'); await flushPromises(); w.unmount()
  })
})
