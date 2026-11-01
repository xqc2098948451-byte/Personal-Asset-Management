import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import { ApiError } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import { poolData } from './contracts'

describe('WU032 five-section equity contract', () => {
  it('hides candidate NAV fields while retaining the underlying decoded contract', async () => {
    const pool = clone(wire.assets.pool)
    Object.assign(pool.data.members[0]!, { candidate_nav: { status: 'ACCEPTED', reason: null, value: '1.234', unit: 'NAV_PER_FUND_UNIT',
      currency: 'CNY', as_of_date: '2026-10-28', fetched_at: '2026-10-30T01:00:00+00:00', observation_id: 'nav-1',
      source_refs: ['source-1'], used_in_current_run: false } })
    expect(poolData(pool.data).members[0]!.candidate_nav?.value).toBe('1.234')
    const w = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=sp500&limit=50&offset=0': pool }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const row = w.findAll('tr').find(item => item.find('th').text().startsWith(pool.data.members[0]!.share_code))!
    for (const value of ['1.234', '2026-10-28', '2026-10-30']) expect(row.text()).not.toContain(value)
    expect(w.get('.pool-table thead').text()).not.toContain('候选净值 / 业务日')
    expect(w.findAll('h2')).toHaveLength(5)
    w.unmount()
  })
  it.each(['040047', '040048'])('keeps the known official exclusion for real share %s independent of the V1 direct-sales default', async code => {
    const pool = clone(wire.assets.pool); pool.data.members = pool.data.members.filter(row => ['040047', '040048'].includes(row.share_code)); pool.pagination.count = 2
    const w = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=nasdaq100&limit=50&offset=0': pool }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises(); await w.get('[aria-label="基金池指数范围"] button:nth-of-type(2)').trigger('click'); await flushPromises()
    const row = w.findAll('tr').find(item => item.find('th').text().startsWith(code))!
    expect(row.text()).toContain('不合格')
    expect(row.text()).toContain('官方个人投资者直销资格排除')
    expect(row.text()).toContain('V1 规则默认 · 非官网当前确认')
    expect(row.text()).not.toContain('当前可申购证据未决')
    w.unmount()
  })
  it('renders holdings, plans, pool evidence levels and independent strategy/execution states', async () => {
    const w = mount(EquityView, { props: { transport: fixtureTransport() }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    expect(w.findAll('h2').map(node => node.text())).toEqual(['总览', '持仓基金', '定投状态', '基金池', '执行约束'])
    for (const value of ['官方直销资格', 'V1 规则默认', '官网当前', '计划', '50.25', '中国低波红利', '不代表实际成交']) expect(w.text()).toContain(value)
    expect(w.text()).not.toContain('权益内部配置 · 分母为权益资产')
    expect(w.text()).not.toContain('指数参考：')
    expect(w.text()).not.toContain('功能尚未开放')
    expect(w.text()).toContain('发布日 2026-10-18')
    expect(w.text()).toContain('评估截止 2026-10-18')
    expect(w.findAll('button').some(button => button.text() === '添加')).toBe(true)
    w.unmount()
  })
  it('preserves holdings when source pool is unavailable and provides a scoped retry', async () => {
    const transport = fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=sp500&limit=50&offset=0': new ApiError(503, 'UNAVAILABLE') })
    const w = mount(EquityView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    expect(w.text()).toContain('X'); expect(w.find('[role="alert"]').exists()).toBe(true)
    expect(w.text()).not.toContain('完整覆盖')
    w.unmount()
  })
  it('shows empty holdings and DCA as empty evidence rather than an executed plan', async () => {
    const empty = clone(wire.assets.equity); empty.data.holdings = []; empty.data.dca_plans = []
    const w = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/': empty }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises(); expect(w.text()).toContain('暂无当前持仓'); expect(w.text()).toContain('暂无当前定投计划'); w.unmount()
  })
})
