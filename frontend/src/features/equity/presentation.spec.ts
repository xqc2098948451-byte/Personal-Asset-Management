import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import BondsView from '../../views/BondsView.vue'
import GoldView from '../../views/GoldView.vue'
import CashView from '../../views/CashView.vue'
import OverviewView from '../../views/OverviewView.vue'
import { ApiError } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

const stubs = { RouterLink: true, ManualConfirmationDrawer: true, ChartPanel: true }
describe('fund pool presentation and centralized risk', () => {
  it('shows bucket distance from captured weights and targets when rebalance checks are disabled', async () => {
    const equity = clone(wire.assets.equity)
    equity.data.rebalance_assessment.deviations = []
    equity.data.deviations = []
    Object.assign(equity.data.bucket_weights.sp500, { value: '0.3705' })
    Object.assign(equity.data.bucket_weights.nasdaq100, { value: '0.3095' })
    Object.assign(equity.data.bucket_weights.china_low_vol_dividend, { value: '0.32' })
    const w = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/': equity }) }, global: { stubs } }); await flushPromises()
    const rows = w.get('.allocation-bands').findAll('dd')
    expect(rows.map(row => row.attributes('title'))).toEqual([
      '处于目标区间内', '低于目标下限 14.05 个百分点', '高于目标上限 12.00 个百分点',
    ])
    expect(rows.map(row => row.get('.band-status').text())).toEqual(['达标', '偏低 14.05 个百分点', '偏高 12.00 个百分点'])
    w.unmount()
  })
  it('switches horizontal index buttons, preserves filters and shows confirmed names without valuation binding columns', async () => {
    const w = mount(EquityView, { props: { transport: fixtureTransport() }, global: { stubs } }); await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    const group = w.get('[role="group"][aria-label="基金池指数范围"]')
    expect(group.findAll('button').map(b => b.text())).toEqual(['标普500', '纳斯达克100', 'A股红利'])
    expect(group.get('button[aria-pressed="true"]').text()).toBe('标普500')
    await w.get('[aria-label="基金池申购状态"]').setValue('LIMITED')
    await group.findAll('button')[1]!.trigger('click'); await flushPromises()
    expect(group.get('button[aria-pressed="true"]').text()).toBe('纳斯达克100')
    const nasdaq = w.get('[data-fund-pool="nasdaq100"]')
    expect((nasdaq.get('[aria-label="基金池申购状态"]').element as HTMLSelectElement).value).toBe('LIMITED')
    await nasdaq.get('[aria-label="基金池申购状态"]').setValue('ALL'); await flushPromises()
    const table = nasdaq.get('[aria-label="基金池份额"]')
    expect(table.text()).toContain('大成纳斯达克100ETF联接(QDII)A')
    expect(table.text()).not.toContain('估值输入关系')
    expect(table.text()).not.toContain('来源 2026-')
    w.unmount()
  })
  it('allows fund research from the pool tab when the holding valuation is unavailable', async () => {
    const transport = fixtureTransport({ '/api/v1/equity/': new ApiError(503, 'CURRENT_ASSESSMENT_UNAVAILABLE') })
    const view = mount(EquityView, { props: { transport }, global: { stubs } })
    await flushPromises()
    await view.get('[data-tab=pool]').trigger('click')
    await flushPromises()
    expect(view.get('[data-panel=pool] [aria-label="基金池指数范围"]').isVisible()).toBe(true)
    await view.get('[aria-label="基金池指数范围"] button:last-child').trigger('click')
    expect(view.get('[aria-label="红利跟踪指数"]').isVisible()).toBe(true)
    view.unmount()
  })
  it('does not attach a confirmed name to a changed share identity', async () => {
    const pool = clone(wire.assets.pool); pool.data.members = pool.data.members.filter(r => r.share_code === '000834')
    pool.data.members[0]!.share_class = 'FORGED'; pool.pagination.count = 1
    const w = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=sp500&limit=100&offset=0': pool }) }, global: { stubs } }); await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(w.get('[aria-label="基金池份额"]').text()).toContain('名称未提供')
    expect(w.text()).not.toContain('大成纳斯达克100ETF联接(QDII)A'); w.unmount()
  })
  it.each([EquityView, BondsView, GoldView, CashView])('omits repeated risk panels and reads purchase evidence only for fund pages', async view => {
    const transport = fixtureTransport(), w = mount(view, { props: { transport }, global: { stubs } }); await flushPromises()
    expect(w.findAll('h2').some(h => /风险分析|相关风险/.test(h.text()))).toBe(false)
    expect(w.find('[aria-label^="投资风险："]').exists()).toBe(false)
    expect(transport.calls.filter(c => c.path === '/api/v1/risk/')).toHaveLength(view === EquityView || view === GoldView ? 1 : 0)
    if (view === GoldView) expect(w.get('[data-panel="holdings"]').text()).toContain('市值')
    else if (view === CashView) expect(w.get('[data-panel="accounts"]').text()).toContain('账户')
    else expect(w.find('[data-metric-value]').exists()).toBe(true)
    if (view === BondsView) expect(w.text()).not.toContain('流动性：')
    w.unmount()
  })
  it('keeps the overview reminder concise without a risk detail panel', async () => {
    const overview = mount(OverviewView, { props: { transport: fixtureTransport() }, global: { stubs } }); await flushPromises()
    expect(overview.find('.attention-card').exists()).toBe(true)
    expect(overview.find('[aria-label^="投资风险："]').exists()).toBe(false); overview.unmount()
  })
})
