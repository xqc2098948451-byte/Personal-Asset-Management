import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import OverviewView from '../../views/OverviewView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

const stubs = { ChartPanel: true }
describe('overview attention and compact presentation', () => {
  it('shows the explicit omitted disclosure check without blocking values or adding an alarm', async () => {
    const overview = clone(wire.assets.overview)
    Object.assign(overview.data, { nav_disclosure_policy: 'nav-disclosure-not-assessed-v1' })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': overview }) }, global: { stubs } }); await flushPromises()
    expect(w.text()).toContain('基金净值沿用已披露数据及真实日期，不判断披露是否逾期。')
    expect(w.findAll('[data-metric-value]').some(node => node.text() === '1000.00')).toBe(true)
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
    expect(w.findAll('[data-metric-value]').some(node => node.text() === '1000.00')).toBe(true)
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
})
