import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import OverviewView from '../../views/OverviewView.vue'
import RiskView from '../../views/RiskView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

const stubs = { ChartPanel: true }
describe('overview presentation scope', () => {
  it('keeps asset and goal data while leaving risk details to the risk page', async () => {
    const w = mount(OverviewView, { props: { transport: fixtureTransport() }, global: { stubs } }); await flushPromises()
    const summaries = w.findAll('summary').map(s => s.text())
    expect(summaries.some(s => /估值与策略口径|^数据依据$|^目标假设与口径$|^技术依据$/.test(s))).toBe(false)
    expect(w.text()).not.toContain('字段状态未提供')
    expect(w.findAll('.metric-value details')).toHaveLength(0)
    expect(w.findAll('.metric-value .data-date').some(d => d.text().includes('2026-10-12'))).toBe(true)
    expect(w.findAll('[data-metric-value]').some(n => n.text() === '—')).toBe(true)
    expect(w.text()).toContain('无法可靠评估')
    expect(w.findAll('h2').some(h => ['投资风险与数据状态', '当前待关注事项'].includes(h.text()))).toBe(false)
    expect(w.find('.findings-table').exists()).toBe(false)
    w.unmount()
  })
  it.each([['STALE', '数据陈旧'], ['MISSING', '数据缺失'], ['CONFLICT', '数据冲突']] as const)('retains real %s state and business date for a metric', async (status, expected) => {
    const overview = clone(wire.assets.overview)
    Object.assign(overview.data.equity, { data_status: status })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': overview }) }, global: { stubs } }); await flushPromises()
    const metric = w.findAll('.metric-value').find(m => m.find('.metric-label').text() === '股票')!
    expect(metric.text()).toContain(expected); expect(metric.text()).toContain('数据日期 2026-10-12')
    expect(metric.get('[data-metric-value]').text()).toBe('1000')
    w.unmount()
  })
  it('retains full technical disclosure on the risk page', async () => {
    const w = mount(RiskView, { props: { transport: fixtureTransport() }, global: { stubs } }); await flushPromises()
    expect(w.findAll('summary').some(s => s.text() === '技术依据')).toBe(true)
    expect(w.find('.run-context').exists()).toBe(true)
    w.unmount()
  })
})
