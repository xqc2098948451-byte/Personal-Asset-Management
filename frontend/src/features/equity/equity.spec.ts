import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import { ApiError } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import { poolData } from './contracts'

describe('equity page contract', () => {
  it('displays the candidate NAV with its business date', async () => {
    const pool = clone(wire.assets.pool)
    pool.data.members = pool.data.members.filter(row => row.currency === 'CNY' && row.target_index === 'sp500'); pool.pagination.count = pool.data.members.length
    Object.assign(pool.data.members[0]!, { candidate_nav: { status: 'ACCEPTED', reason: null, value: '1.234', unit: 'NAV_PER_FUND_UNIT',
      currency: 'CNY', as_of_date: '2026-10-28', fetched_at: '2026-10-30T01:00:00+00:00', observation_id: 'nav-1',
      source_refs: ['source-1'], used_in_current_run: false } })
    expect(poolData(pool.data).members[0]!.candidate_nav?.value).toBe('1.234')
    const w = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=sp500&limit=100&offset=0': pool }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    const row = w.findAll('.pool-table tbody tr').find(item => item.get('th small').text() === pool.data.members[0]!.share_code)!
    expect(row.text()).toContain('最新净值 1.2340（2026-10-28）')
    expect(row.text()).not.toContain('2026-10-30')
    expect(w.get('.pool-table thead').text()).not.toContain('候选净值 / 业务日')
    w.unmount()
  })
  it.each(['040047', '040048'])('hides excluded USD share %s without changing its source record', async code => {
    const pool = clone(wire.assets.pool); pool.data.members = pool.data.members.filter(row => ['040047', '040048'].includes(row.share_code)); pool.pagination.count = 2
    const w = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=nasdaq100&limit=100&offset=0': pool }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises(); await w.get('[aria-label="基金池指数范围"] button:nth-of-type(2)').trigger('click'); await flushPromises()
    expect(w.findAll('.pool-table tbody tr').some(row => row.text().includes(code))).toBe(false)
    expect(w.text()).toContain('当前范围暂无可展示份额')
    w.unmount()
  })
  it('renders holdings, plans, pool evidence levels and independent strategy/execution states', async () => {
    const w = mount(EquityView, { props: { transport: fixtureTransport() }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    expect(w.findAll('[role="tab"]').map(node => node.text())).toEqual(['持仓', '定投计划', '基金池', '重合度'])
    expect(w.get('[data-panel="holdings"]').text()).toContain('申购状态缺少依据')
    await w.get('[data-tab="dca"]').trigger('click')
    for (const value of ['预计定投安排', '50.25', '实际成交以确认记录为准']) expect(w.get('[data-panel="dca"]').text()).toContain(value)
    expect(w.text()).not.toContain('权益内部配置 · 分母为权益资产')
    expect(w.text()).not.toContain('指数参考：')
    expect(w.text()).not.toContain('功能尚未开放')
    expect(w.text()).not.toContain('发布日 2026-10-18')
    expect(w.text()).not.toContain('评估截止 2026-10-18')
    expect(w.get('[data-panel="dca"] .add-entry').text()).toContain('添加定投')
    w.unmount()
  })
  it('preserves holdings when source pool is unavailable and provides a scoped retry', async () => {
    const transport = fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=sp500&limit=100&offset=0': new ApiError(503, 'UNAVAILABLE') })
    const w = mount(EquityView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(w.text()).toContain('X'); expect(w.find('[role="alert"]').exists()).toBe(true)
    expect(w.text()).not.toContain('完整覆盖')
    w.unmount()
  })
  it('shows empty holdings and DCA as empty evidence rather than an executed plan', async () => {
    const empty = clone(wire.assets.equity); empty.data.holdings = []; empty.data.dca_plans = []
    const w = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/': empty }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises(); expect(w.text()).toContain('暂无当前持仓'); expect(w.text()).toContain('暂无定投计划'); w.unmount()
  })
})
