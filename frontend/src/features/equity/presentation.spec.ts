import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import BondsView from '../../views/BondsView.vue'
import GoldView from '../../views/GoldView.vue'
import CashView from '../../views/CashView.vue'
import OverviewView from '../../views/OverviewView.vue'
import RiskView from '../../views/RiskView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

const stubs = { ManualConfirmationDrawer: true, ChartPanel: true }
describe('fund pool presentation and centralized risk', () => {
  it('switches horizontal index buttons, preserves filters and shows confirmed names without valuation binding columns', async () => {
    const w = mount(EquityView, { props: { transport: fixtureTransport() }, global: { stubs } }); await flushPromises()
    const group = w.get('[role="group"][aria-label="基金池指数范围"]')
    expect(group.findAll('button').map(b => b.text())).toEqual(['标普500', '纳斯达克100'])
    expect(group.get('button[aria-pressed="true"]').text()).toBe('标普500')
    await w.get('[aria-label="基金池申购状态"]').setValue('LIMITED')
    await group.findAll('button')[1]!.trigger('click'); await flushPromises()
    expect(group.get('button[aria-pressed="true"]').text()).toBe('纳斯达克100')
    expect((w.get('[aria-label="基金池申购状态"]').element as HTMLSelectElement).value).toBe('LIMITED')
    await w.get('[aria-label="基金池申购状态"]').setValue('ALL'); await flushPromises()
    const table = w.get('[aria-label="官方直销份额池"]')
    expect(table.text()).toContain('大成纳斯达克100ETF联接(QDII)A')
    expect(table.text()).toContain('广发纳斯达克100交易型开放式指数证券投资基金联接基金')
    expect(table.text()).toContain('主基金名称')
    expect(table.text()).not.toContain('估值输入关系')
    expect(table.text()).toContain('来源 2026-')
    w.unmount()
  })
  it('does not attach a confirmed name to a changed share identity', async () => {
    const pool = clone(wire.assets.pool); pool.data.members = pool.data.members.filter(r => r.share_code === '000834')
    pool.data.members[0]!.currency = 'USD'; pool.pagination.count = 1
    const w = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=sp500&limit=50&offset=0': pool }) }, global: { stubs } }); await flushPromises()
    expect(w.get('[aria-label="官方直销份额池"]').text()).toContain('名称未提供')
    expect(w.text()).not.toContain('大成纳斯达克100ETF联接(QDII)A'); w.unmount()
  })
  it.each([EquityView, BondsView, GoldView, CashView])('omits repeated risk panels and risk requests from an asset page', async view => {
    const transport = fixtureTransport(), w = mount(view, { props: { transport }, global: { stubs } }); await flushPromises()
    expect(w.findAll('h2').some(h => /风险分析|相关风险/.test(h.text()))).toBe(false)
    expect(w.find('[aria-label^="投资风险："]').exists()).toBe(false)
    expect(transport.calls.some(c => c.path === '/api/v1/risk/')).toBe(false)
    expect(w.find('[data-metric-value]').exists()).toBe(true)
    if (view === BondsView) expect(w.text()).toContain('流动性：')
    w.unmount()
  })
  it('keeps risk analysis on the risk page, away from the overview', async () => {
    const overview = mount(OverviewView, { props: { transport: fixtureTransport() }, global: { stubs } }); await flushPromises()
    expect(overview.find('[aria-label^="投资风险："]').exists()).toBe(false); overview.unmount()
    const risk = mount(RiskView, { props: { transport: fixtureTransport() }, global: { stubs } }); await flushPromises()
    expect(risk.find('[aria-label^="投资风险："]').exists()).toBe(true); risk.unmount()
  })
})
