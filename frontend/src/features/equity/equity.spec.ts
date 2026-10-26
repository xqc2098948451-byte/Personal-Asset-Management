import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import { ApiError } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

describe('WU032 six-section equity contract', () => {
  it('renders holdings, plans, pool evidence levels and independent strategy/execution states', async () => {
    const w = mount(EquityView, { props: { transport: fixtureTransport() }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    expect(w.findAll('h2').map(node => node.text())).toEqual(['总览', '持仓基金', '定投状态', '基金池', '执行约束', '风险分析'])
    for (const value of ['官方直销资格', 'V1 规则默认', '官网当前', '计划', '50.25', '中国低波红利', '不代表实际成交', '当前估值批次未保存指数展示数据']) expect(w.text()).toContain(value)
    expect(w.text()).not.toContain('功能尚未开放')
    expect(w.text()).toContain('发布日 2026-10-18')
    expect(w.text()).toContain('评估截止 2026-10-18')
    expect(w.findAll('button').some(button => /人工确认/.test(button.text()))).toBe(true)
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
