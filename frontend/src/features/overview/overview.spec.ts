import { mount, flushPromises, RouterLinkStub } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import OverviewView from '../../views/OverviewView.vue'
import { api, ApiError } from '../../api/client'
import { bootstrap, clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import { chartOptions } from '../../charts/options'

afterEach(() => { api.state.authenticated = null })
describe('WU031 overview frozen business contract', () => {
  it('replaces five asset reads with one bootstrap and requests only monthly history', async () => {
    const transport = fixtureTransport({ '/api/v1/overview/bootstrap/': bootstrap })
    const w = mount(OverviewView, { props: { transport }, global: { stubs: { ChartPanel: true, RouterLink: RouterLinkStub } } })
    await flushPromises()
    const paths = transport.calls.map(call => call.path)
    expect(paths.filter(path => !path.startsWith('/api/v1/history/'))).toEqual([
      '/api/v1/overview/bootstrap/', '/api/v1/goals/', '/api/v1/finance/coverage/',
    ])
    expect(paths.some(path => path.includes('category=SNAPSHOT'))).toBe(true)
    expect(w.get('.overview-returns').text()).toContain('债券成本年化')
    w.unmount()
  })

  it('defers monthly history and risk details until needed', async () => {
    const overview = clone(bootstrap)
    overview.valuation_date = '2026-12-04'
    const row = { total_assets: '1000', net_worth: '800', debt_principal: '200', equity: '100', bond: '600', gold: '100', cash: '200' }
    Object.assign(overview.data, { daily_series: [
      { ...row, business_date: '2026-05-01' }, { ...row, business_date: '2026-12-04' },
    ] })
    const transport = fixtureTransport({ '/api/v1/overview/bootstrap/': overview })
    const w = mount(OverviewView, { props: { transport }, global: { stubs: { ChartPanel: true, RouterLink: RouterLinkStub } } })
    await flushPromises()
    const requested = (route: string) => transport.calls.some(call => call.path.startsWith('/api/v1/' + route + '/'))
    expect(requested('history')).toBe(false)
    expect(requested('risk')).toBe(false)
    await w.get('[aria-label="走势区间"] button:last-child').trigger('click')
    await flushPromises()
    expect(requested('history')).toBe(true)
    await w.get('button[aria-label="风险记录 ›"]').trigger('click')
    await flushPromises()
    expect(requested('risk')).toBe(true)
    w.unmount()
  })

  it.each([404, 403, 503])('only falls back for a missing bootstrap endpoint (%i)', async status => {
    const transport = fixtureTransport({ '/api/v1/overview/bootstrap/': new ApiError(status, 'REQUEST_REJECTED') })
    const w = mount(OverviewView, { props: { transport }, global: { stubs: { ChartPanel: true, RouterLink: RouterLinkStub } } })
    await flushPromises()
    const paths = transport.calls.map(call => call.path)
    for (const path of ['overview', 'cash', 'bonds', 'equity', 'gold']) {
      expect(paths.includes(`/api/v1/${path}/`)).toBe(status === 404)
    }
    w.unmount()
  })

  it('starts all summary reads together and displays balances before history and returns', async () => {
    const calls: string[] = [], fallback = fixtureTransport()
    let release!: () => void, finish!: () => void
    const main = new Promise<void>(resolve => { release = resolve })
    const background = new Promise<void>(resolve => { finish = resolve })
    const transport = { async request<T>(path: string) {
      calls.push(path)
      if (path === '/api/v1/overview/') await main
      if (path === '/api/v1/goals/' || path === '/api/v1/finance/coverage/') await background
      if (path.startsWith('/api/v1/history/') || path === '/api/v1/equity/') await background
      return fallback.request<T>(path)
    } }
    const w = mount(OverviewView, { props: { transport }, global: { stubs: { ChartPanel: true, RouterLink: RouterLinkStub } } })
    await flushPromises()
    expect(calls).toEqual(expect.arrayContaining(['/api/v1/overview/', '/api/v1/goals/', '/api/v1/cash/', '/api/v1/finance/coverage/']))
    release()
    await flushPromises()
    expect(calls).toContain('/api/v1/equity/')
    expect(calls.some(path => path.startsWith('/api/v1/history/'))).toBe(true)
    expect(w.get('.overview-balances').text()).toContain('净资产')
    expect(w.findAll('.allocation-card')).toHaveLength(4)
    finish()
    await flushPromises()
    w.unmount()
  })
  it('combines pre-launch monthly data with daily values and keeps the first visible daily comparison', async () => {
    const overview = clone(wire.assets.overview)
    overview.valuation_date = '2026-12-04'
    const row = { total_assets: '1000', net_worth: '800', debt_principal: '200', equity: '100', bond: '600', gold: '100', cash: '200' }
    Object.assign(overview.data, { daily_series: [
      { ...row, business_date: '2026-11-04' }, { ...row, business_date: '2026-11-05', equity: '120' },
      { ...row, business_date: '2026-12-04', equity: '110' },
    ], previous_day_delta: { ...row, business_date: '2026-11-05', total_assets: '15', net_worth: '-12' } })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': overview }) },
      global: { stubs: { ChartPanel: true, RouterLink: RouterLinkStub } } })
    await flushPromises()
    const chart = () => w.getComponent({ name: 'ChartPanel' }).props('chart')
    const trend = w.get('.trend-panel')
    expect(trend.get('h2').classes()).toContain('visually-hidden')
    expect(trend.get('h2').attributes('id')).toBe(trend.attributes('aria-labelledby'))
    expect(trend.get('.panel-head').findAll('[role="group"]').map(group => group.attributes('aria-label')))
      .toEqual(['资产类别', '走势区间'])
    expect(w.get('[aria-label="总资产"] .metric-delta').text()).toContain('+15.00')
    await w.get('[aria-label="走势区间"] button:first-child').trigger('click')
    await w.get('[aria-label="资产类别"] button:nth-child(3)').trigger('click')
    expect(chart().dates).toEqual(['2026-11-05', '2026-12-04'])
    expect(chart().series).toEqual([{ name: '股票', values: ['120', '110'] }])
    expect(chart().assetTrend.deltas).toEqual(['20', '-10'])
    const options = chartOptions(chart())
    expect(options.yAxis).toMatchObject({ scale: true })
    expect(options.tooltip).toMatchObject({ formatter: expect.any(Function) })
    expect('formatter' in options.tooltip && options.tooltip.formatter?.([{ dataIndex: 1 }])).toContain('较上一估值日 -10.00 元')
    await w.get('[aria-label="走势区间"] button:last-child').trigger('click')
    expect(chart().dates[0]).toMatch(/^\d{4}-\d{2}$/)
    expect(chart().dates.slice(-3)).toEqual(['2026-11-04', '2026-11-05', '2026-12-04'])
    w.unmount()
  })
  it('shows current cash terms and leaves new cash metrics unset for older published runs', async () => {
    const transport = fixtureTransport()
    const w = mount(OverviewView, { props: { transport }, global: { stubs: { ChartPanel: true, RouterLink: RouterLinkStub } } })
    await flushPromises()
    for (const text of ['净资产', '总资产', '未偿本金', '战略配置', '目标已关闭']) expect(w.text()).toContain(text)
    expect(w.find('#attention-heading').exists()).toBe(false)
    expect(w.get('.attention-card').attributes('aria-label')).toBe('资产与偿债提示')
    expect(w.get('[aria-label="资产总量"]').text()).toContain('—')
    expect(w.getComponent({ name: 'ChartPanel' }).props('chart').title).toBe('资产走势')
    expect(w.text()).toContain('缺少同批偿债预测')
    expect(transport.calls.every(c => c.options === undefined)).toBe(true)
    w.unmount()
  })
  it('keeps the strategy weight separate from cash balances and pending commitments', async () => {
    const overview = clone(wire.assets.overview)
    const value = (key: string, amount: string) => ({ ...clone(overview.data.emergency_cash), metric_key: key,
      value: amount, state: 'EVALUATED', not_evaluated_reason: null })
    Object.assign(overview.data, { cash_balance: value('cashflow.balance', '1234.56'),
      pending_investment: value('cashflow.pending_investment', '200') })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': overview }) }, global: { stubs: { ChartPanel: true, RouterLink: RouterLinkStub } } })
    await flushPromises()
    const cash = w.findAll('.allocation-card').at(-1)!
    expect(cash.get('.allocation-name').text()).toBe('现金')
    expect(cash.find('.allocation-weight').exists()).toBe(true)
    expect(cash.find('.allocation-target').exists()).toBe(true)
    expect(cash.text()).not.toContain('1234.56')
    expect(w.get('.pending').text()).toContain('200.00 元')
    expect(cash.text()).not.toContain('200.00 元')
    w.unmount()
  })
  it('keeps the financial summary without showing risk detail on the overview', async () => {
    const o = clone(wire.assets.overview)
    const risk = wire.risk_cases[0]!
    Object.assign(o.data, risk.data)
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': o }) }, global: { stubs: { ChartPanel: true, RouterLink: RouterLinkStub } } })
    await flushPromises()
    expect(w.find('.overview-balances').exists()).toBe(true)
    expect(w.find('[aria-label^="投资风险："]').exists()).toBe(false)
    expect(w.find('.findings-table').exists()).toBe(false)
    w.unmount()
  })
  it('rejects a goal from another run rather than combining values', async () => {
    const goal = clone(wire.assets.goals); goal.run_id = 'other-run'
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/goals/': goal }) }, global: { stubs: { ChartPanel: true, RouterLink: RouterLinkStub } } })
    await flushPromises()
    expect(w.text()).toContain('批次或策略不一致')
    expect(w.text()).not.toContain('目标已关闭')
    w.unmount()
  })
  it.each([403, 503])('handles HTTP %s without fabricated balances', async status => {
    const transport = fixtureTransport({ '/api/v1/overview/': new ApiError(status, status === 403 ? 'OWNER_REQUIRED' : 'CURRENT_ASSESSMENT_UNAVAILABLE') })
    const w = mount(OverviewView, { props: { transport }, global: { stubs: { ChartPanel: true, RouterLink: RouterLinkStub } } })
    await flushPromises()
    expect(w.find('[role="alert"]').exists()).toBe(true)
    expect(w.find('[data-metric-value]').exists()).toBe(false)
    w.unmount()
  })
})

it('does not render or fetch capital status in overview because it lives on strategy', async () => {
  const report = { floor: { state: 'COVERED', tier1_minor: 200, tier2_minor: 600,
    cash_used_minor: 600, bond_used_minor: 0, tier1_gap_minor: 0, shortfall_minor: 0 },
    tactical_reserved_minor: 0, limit_conflicts: [], drawdown_alert: false,
    portfolio_drawdown: '-0.06', drawdown_threshold: '-0.25',
    plan: { buy_minor: { equity: 600, bond: 400, gold: 0 }, q1_minor: {}, unallocated_minor: 0 } }
  const transport = fixtureTransport({ '/api/v1/strategy/capital/': {
    ...wire.assets.overview,
    data: { assessment_id: '42', current: true, can_confirm: false, phase: 'ACTIVE', report },
  } })
  const w = mount(OverviewView, { props: { transport }, global: { stubs: { ChartPanel: true, RouterLink: RouterLinkStub } } })
  await flushPromises()
  expect(w.find('.capital').exists()).toBe(false)
  expect(w.text()).not.toContain('资本状态')
  expect(transport.calls.some(call => call.path === '/api/v1/strategy/capital/')).toBe(false)
  w.unmount()
})
