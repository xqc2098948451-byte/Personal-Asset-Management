import { mount, flushPromises, RouterLinkStub } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import OverviewView from '../../views/OverviewView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

const stubs = { ChartPanel: true, RouterLink: RouterLinkStub }
describe('overview attention and compact presentation', () => {
  it('shows the explicit omitted disclosure check without blocking values or adding an alarm', async () => {
    const overview = clone(wire.assets.overview)
    Object.assign(overview.data, { nav_disclosure_policy: 'nav-disclosure-not-assessed-v1' })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': overview }) }, global: { stubs } }); await flushPromises()
    expect(w.find('[data-nav-disclosure-note]').exists()).toBe(false)
    expect(w.get('[aria-label="总资产"]').text()).toContain('总资产')
    expect(w.find('[data-nav-disclosure-note][role="alert"]').exists()).toBe(false)
    w.unmount()
  })
  it('does not label historical assessments as having disabled disclosure checks', async () => {
    const w = mount(OverviewView, { props: { transport: fixtureTransport() }, global: { stubs } }); await flushPromises()
    expect(w.find('[data-nav-disclosure-note]').exists()).toBe(false)
    w.unmount()
  })
  it('presents the balance, trend and allocation, four attention items and goal in reading order', async () => {
    const transport = fixtureTransport()
    const w = mount(OverviewView, { props: { transport }, global: { stubs } }); await flushPromises()
    expect(w.find('.capital').exists()).toBe(false)
    expect(transport.calls.some(call => call.path === '/api/v1/strategies/capital/')).toBe(false)
    const sections = w.findAll('h2, .attention-card').map(node => node.attributes('aria-label') ?? node.text())
    expect(sections).toEqual(['净资产', '战略配置', '资产走势', '资产构成', '资产与偿债提示', '关注事项', '长期目标进度'])
    expect(transport.calls.some(call => call.path === '/api/v1/performance/?window=ALL')).toBe(false)
    expect(w.get('.attention-card').findAll('article h3').map(node => node.text())).toEqual(['资产配置', '债券久期', '收益', '偿债覆盖'])
    expect(w.findAll('.overview-balances > .bento-card')).toHaveLength(4)
    expect(w.findAll('.hero-actions > *').map(link => link.text())).toEqual(['余额校对', '支出校对', '更多'])
    expect(w.findAll('.allocation-card .allocation-name').map(cell => cell.text())).toEqual(['股票', '债券', '黄金', '现金'])
    const periods = w.get('[aria-label="走势区间"]').findAll('button')
    expect(periods.map(node => node.attributes('aria-pressed'))).toEqual(['false', 'false', 'true', 'false'])
    await periods[3]!.trigger('click')
    expect(periods[3]!.attributes('aria-pressed')).toBe('true')
    const modes = w.findAll('.analysis-switch button')
    await modes[1]!.trigger('click')
    await flushPromises()
    expect(transport.calls.some(call => call.path.endsWith('window=ALL'))).toBe(true)
    await w.get('[aria-label="绩效区间"] button').trigger('click')
    await modes[0]!.trigger('click')
    expect(w.get('[aria-label="走势区间"] button:last-child').attributes('aria-pressed')).toBe('true')
    await modes[1]!.trigger('click')
    expect(w.get('[aria-label="绩效区间"] button').attributes('aria-pressed')).toBe('true')
    expect(w.findAll('.metric-value .data-date')).toHaveLength(0)
    expect(w.findAll('.metric-value details')).toHaveLength(0)
    expect(w.get('[aria-label="总资产"]').text()).toContain('—')
    expect(w.text()).not.toContain('数据日期')
    w.unmount()
  })
  it('shows exact published balances, weights and goal completion', async () => {
    const overview = clone(wire.assets.overview), goal = clone(wire.assets.goals)
    const evaluated = (source: typeof overview.data.personal_total, value: string) => ({ ...source, value, state: 'EVALUATED', not_evaluated_reason: null })
    Object.assign(overview.data, { net_assets: evaluated(overview.data.personal_total, '9007199254740993.235'),
      personal_total: evaluated(overview.data.personal_total, '12345.675') })
    Object.assign(overview.data, { target_ranges: { equity: { lower: '0.45', upper: '0.5525', lower_tolerance: null, upper_tolerance: null } } })
    const weights = overview.data.top_level_weights
    Object.assign(weights, Object.fromEntries(Object.entries({ equity: '0.44', bond: '0.41', gold: '0.09', cash: '0.06' })
      .map(([key, value]) => [key, evaluated(weights.equity, value)])))
    Object.assign(goal.data, { completion: evaluated(goal.data.completion, '0.23865') })
    goal.data.assumptions.enabled = true
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': overview, '/api/v1/goals/': goal }) }, global: { stubs } }); await flushPromises()
    expect(w.get('[aria-label="资产总量"]').text()).toContain('9,007,199,254,740,993.24')
    expect(w.get('[aria-label="总资产"]').text()).toContain('12,345.68')
    expect(w.get('[aria-label="战略配置比例"]').findAll('span').map(item => (item.element as HTMLElement).style.width))
      .toEqual(['44%', '41%', '9%', '6%'])
    expect(w.get('.allocation-card').get('.allocation-weight').text()).toBe('44%')
    expect(w.get('.allocation-card').get('.allocation-target').text()).toBe('目标 45–55.25%')
    expect(w.get('progress').element.value).toBeCloseTo(0.23865)
    expect(w.get('[aria-label="长期目标"]').text()).toContain('23.87%')
    w.unmount()
  })
  it('keeps missing weights and missing completion out of the graphical totals', async () => {
    const goal = clone(wire.assets.goals)
    goal.data.assumptions.enabled = true
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/goals/': goal }) }, global: { stubs } }); await flushPromises()
    expect(w.find('[aria-label="战略配置比例"] span').exists()).toBe(false)
    expect(w.find('progress').exists()).toBe(false)
    expect(w.get('[aria-label="长期目标"]').text()).toContain('无法可靠评估')
    w.unmount()
  })
  it('pairs a same-day shortfall with the total due across all of that day’s payments', async () => {
    const overview = wire.assets.overview
    const payment = { id: '1', name: '测试分期', date: '2026-10-20', overdue: false, amount_minor: 15000,
      available_before_minor: 10000, shortfall_minor: 20000, same_day_total_minor: 30000, same_day_count: 2 }
    const coverage = { ...overview, data: { net_assets: overview.data.personal_total, forecast: { state: 'READY', reason: null, outstanding_principal_minor: 60000, payments: [payment, { ...payment, id: '2' }] } } }
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/finance/coverage/': coverage }) }, global: { stubs } }); await flushPromises()
    expect(w.get('.attention-card').text()).toContain('应还 300.00 元，缺口 200.00 元')
    w.unmount()
  })
  it('shows only same-publication bond cost and fund unrealized returns', async () => {
    const bonds = clone(wire.assets.bonds), equity = clone(wire.assets.equity), gold = clone(wire.assets.gold)
    Object.assign(bonds.data, { cost_xirr: { ...bonds.data.portfolio_ytm, metric_key: 'bond_portfolio.cost_xirr', value: '0.01835', unit: 'DECIMAL_RATE', state: 'EVALUATED' } })
    Object.assign(equity.data.unrealized_return, { value: '-0.0236', state: 'EVALUATED' })
    Object.assign(gold.data.unrealized_return, { value: '0.0469', state: 'EVALUATED' })
    gold.run_id = 'other-run'
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/bonds/': bonds, '/api/v1/equity/': equity, '/api/v1/gold/': gold }) }, global: { stubs } }); await flushPromises()
    const returns = w.get('[aria-labelledby="returns-heading"]').text()
    expect(returns).toContain('1.84%')
    expect(returns).toContain('-2.36%')
    expect(w.get('[aria-labelledby="returns-heading"] .signed-negative').text()).toBe('-2.36%')
    expect(returns).not.toContain('4.69%')
    expect(returns).toContain('批次或策略不一致')
    w.unmount()
  })
  it('keeps the attention summaries without rendering configuration and bond indicator details', async () => {
    const overview = clone(wire.assets.overview)
    const sample = clone(wire.risk_cases[0]!.data.known_findings[0]!)
    Object.assign(sample, { status: 'RED', definition: { ...sample.definition, module: 'ALLOCATION', scope: 'equity' } })
    const execution = clone(sample)
    Object.assign(execution, { definition: { ...sample.definition, module: 'EXECUTION', scope: 'holding_1' } })
    const duration = { ...sample, definition: { ...sample.definition, rule_id: 'duration', module: 'BOND_DURATION', scope: 'bond_portfolio' },
      current: null, status: 'NOT_EVALUATED', reason: 'INPUT_MISSING' }
    Object.assign(overview.data, { known_findings: [sample, execution], unknown_rules: [duration] })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': overview }) }, global: { stubs } }); await flushPromises()
    const card = w.get('.attention-card')
    const [allocation, bond] = card.findAll('article')
    expect(allocation!.get('.issue-status').attributes('data-state')).toBe('RED')
    expect(bond!.get('.issue-status').attributes('data-state')).toBe('NOT_EVALUATED')
    expect(bond!.get('.issue-status').text()).toBe('待核验')
    expect(card.find('details').exists()).toBe(false)
    expect(card.find('table').exists()).toBe(false)
    expect(card.text()).not.toContain('执行约束')
    w.unmount()
  })
  it('labels the attention summaries as above or below their target intervals', async () => {
    const overview = clone(wire.assets.overview)
    const sample = clone(wire.risk_cases[0]!.data.known_findings[0]!)
    const below = { ...sample, definition: { ...sample.definition, rule_id: 'low', module: 'ALLOCATION', scope: 'equity', unit: 'fraction' }, current: '0.3095',
      target: { lower: '0.45', upper: '0.50', lower_tolerance: '0.05', upper_tolerance: '0.05' }, status: 'YELLOW' }
    const duration = { ...sample, definition: { ...sample.definition, rule_id: 'duration', module: 'BOND_DURATION', scope: 'bond_portfolio', unit: 'years' },
      current: '7.80', target: { lower: '1', upper: '5' }, status: 'RED' }
    Object.assign(overview.data, { known_findings: [below, duration] })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': overview }) }, global: { stubs } }); await flushPromises()
    const [allocation, bond] = w.get('.attention-card').findAll('article')
    expect(allocation!.get('.issue-status').text()).toBe('低于目标')
    expect(allocation!.text()).toContain('距下限 14.05 个百分点')
    expect(bond!.get('.issue-status').text()).toBe('高于目标')
    expect(bond!.text()).toContain('超出上限 2.80 年')
    w.unmount()
  })
  it.each(['1.254', null])('explains missing duration settings with current duration %s', async current => {
    const overview = clone(wire.assets.overview)
    const sample = clone(wire.risk_cases[0]!.data.known_findings[0]!)
    const duration = { ...sample, definition: { ...sample.definition, module: 'BOND_DURATION', unit: 'years' },
      current, target: null, status: 'NOT_EVALUATED', reason: 'TARGET_OR_TOLERANCE_MISSING' }
    Object.assign(overview.data, { known_findings: [], unknown_rules: [duration] })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': overview }) }, global: { stubs } })
    await flushPromises()
    const bond = w.get('.attention-card').findAll('article')[1]!
    expect(bond.text()).toContain('达标区间或容忍度尚未设置，请在「计算参数 → 债券控制」配置。')
    expect(bond.text().includes('当前修正久期 1.25 年')).toBe(current !== null)
    w.unmount()
  })
  it('renders whole-year goal path labels and hides only its underlying data table', async () => {
    const goal = clone(wire.assets.goals)
    const point = { years: '9.9986310746064339493497604380561259411362080766598', assets: clone(goal.data.current_assets) }
    Object.assign(goal.data, { path_points: [{ ...point, years: '0' }, point] })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/goals/': goal }) }, global: { stubs } }); await flushPromises()
    const details = w.get('.goal-panel details.goal-details')
    expect(details.findComponent({ name: 'ChartPanel' }).exists()).toBe(false)
    ;(details.element as HTMLDetailsElement).open = true
    await details.trigger('toggle')
    const charts = w.findAllComponents({ name: 'ChartPanel' })
    const goalChart = charts.find(chart => chart.props('chart').title === '目标假设路径')!
    expect(goalChart.props('chart').dates).toEqual(['距估值 0 年', '距估值 10 年'])
    expect(goalChart.props('showDataTable')).toBe(false)
    expect(charts.find(chart => chart.props('chart').title === '资产走势')!.props('showDataTable')).toBe(false)
    w.unmount()
  })
})
