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
    expect(w.findAllComponents({name:'MetricValue'}).find(c=>c.props('label')==='总资产')?.props('metric').value).toBe(wire.assets.overview.data.personal_total.value)
    expect(w.find('[data-nav-disclosure-note][role="alert"]').exists()).toBe(false)
    w.unmount()
  })
  it('does not label historical assessments as having disabled disclosure checks', async () => {
    const w = mount(OverviewView, { props: { transport: fixtureTransport() }, global: { stubs } }); await flushPromises()
    expect(w.find('[data-nav-disclosure-note]').exists()).toBe(false)
    w.unmount()
  })
  it('inserts attention immediately before allocation and keeps source dates out of metrics', async () => {
    const w = mount(OverviewView, { props: { transport: fixtureTransport() }, global: { stubs } }); await flushPromises()
    const titles = w.findAll('h2').map(node => node.text())
    expect(titles.indexOf('当前需注意事项') + 1).toBe(titles.indexOf('战略配置'))
    expect(w.findAll('.metric-value .data-date')).toHaveLength(0)
    expect(w.findAll('.metric-value details')).toHaveLength(0)
    expect(w.findAllComponents({name:'MetricValue'}).find(c=>c.props('label')==='总资产')?.props('metric').value).toBe(wire.assets.overview.data.personal_total.value)
    expect(w.text()).not.toContain('数据日期')
    w.unmount()
  })
  it('shows relevant current risk without execution constraints', async () => {
    const overview = clone(wire.assets.overview)
    const sample = clone(wire.risk_cases[0]!.data.known_findings[0]!)
    Object.assign(sample, { status: 'RED', definition: { ...sample.definition, module: 'ALLOCATION', scope: 'equity' } })
    const execution = clone(sample)
    Object.assign(execution, { definition: { ...sample.definition, module: 'EXECUTION', scope: 'holding_1' } })
    Object.assign(overview.data, { known_findings: [sample, execution] })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': overview }) }, global: { stubs } }); await flushPromises()
    const card = w.get('.attention-card')
    expect(card.text()).toContain('配置 · 股票')
    expect(card.findAll('tbody tr')).toHaveLength(1)
    expect(card.text()).not.toContain('执行约束')
    w.unmount()
  })
  it('labels each current deviation as above or below its target interval', async () => {
    const overview = clone(wire.assets.overview)
    const sample = clone(wire.risk_cases[0]!.data.known_findings[0]!)
    const above = { ...sample, definition: { ...sample.definition, rule_id: 'high', scope: 'china_low_vol_dividend' }, current: '0.32',
      target: { lower: '0.10', upper: '0.20', lower_tolerance: '0.05', upper_tolerance: '0.05' }, status: 'RED' }
    const below = { ...sample, definition: { ...sample.definition, rule_id: 'low', scope: 'nasdaq100' }, current: '0.3095',
      target: { lower: '0.45', upper: '0.50', lower_tolerance: '0.05', upper_tolerance: '0.05' }, status: 'YELLOW' }
    const duration = { ...sample, definition: { ...sample.definition, rule_id: 'duration', module: 'BOND_DURATION', scope: 'bond_portfolio', unit: 'years' },
      current: '7.80', target: { lower: '1', upper: '5' }, status: 'RED' }
    Object.assign(overview.data, { known_findings: [above, below, duration] })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': overview }) }, global: { stubs } }); await flushPromises()
    const rows = w.get('.attention-card').findAll('tbody tr')
    expect(rows.map(row => row.findAll('td')[3]!.text())).toEqual([
      '偏高，超出上限 12.00 %，需人工检查', '偏低，距下限 14.05 %，需关注', '偏高，超出上限 2.80 年，需人工检查',
    ])
    w.unmount()
  })
  it('renders whole-year goal path labels and hides only its underlying data table', async () => {
    const goal = clone(wire.assets.goals)
    const point = { years: '9.9986310746064339493497604380561259411362080766598', assets: clone(goal.data.current_assets) }
    Object.assign(goal.data, { path_points: [{ ...point, years: '0' }, point] })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/goals/': goal }) }, global: { stubs } }); await flushPromises()
    const charts = w.findAllComponents({ name: 'ChartPanel' })
    const goalChart = charts.find(chart => chart.props('chart').title === '目标假设路径')!
    expect(goalChart.props('chart').dates).toEqual(['距估值 0 年', '距估值 10 年'])
    expect(goalChart.props('showDataTable')).toBe(false)
    expect(charts.find(chart => chart.props('chart').title === '总资产月度变化')!.props('showDataTable')).toBe(false)
    w.unmount()
  })
})
