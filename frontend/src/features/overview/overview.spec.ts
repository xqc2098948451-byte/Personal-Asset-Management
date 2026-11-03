import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import OverviewView from '../../views/OverviewView.vue'
import { api, ApiError } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

afterEach(() => { api.state.authenticated = null })
describe('WU031 overview frozen business contract', () => {
  it('shows current cash terms and leaves new cash metrics unset for older published runs', async () => {
    const transport = fixtureTransport()
    const w = mount(OverviewView, { props: { transport }, global: { stubs: { ChartPanel: true } } })
    await flushPromises()
    for (const text of ['总资产', '投资资产', '现金余额', '模拟投资待确认', '当前需注意事项', '战略配置', '目标已关闭']) expect(w.text()).toContain(text)
    expect(w.text()).not.toContain('应急现金')
    expect(w.get('[aria-label="现金口径"]').text()).not.toContain('3000')
    expect(w.find('.summary-metrics').findAll('section')[2]!.get('[data-metric-value]').text()).toBe('—')
    expect(w.text()).not.toContain('数据日期')
    expect(w.getComponent({ name: 'ChartPanel' }).props('chart').title).toBe('总资产月度变化')
    expect(w.find('.summary-metrics').findAll('section')).toHaveLength(4)
    expect(w.find('.summary-metrics').text()).toContain('长期目标完成度')
    expect(w.text()).not.toContain('功能尚未开放')
    expect(transport.calls.every(c => c.options === undefined)).toBe(true)
    w.unmount()
  })
  it('uses only the published cashflow balance and pending value in the current cash summary', async () => {
    const overview = clone(wire.assets.overview)
    const value = (key: string, amount: string) => ({ ...clone(overview.data.emergency_cash), metric_key: key,
      value: amount, state: 'EVALUATED', not_evaluated_reason: null })
    Object.assign(overview.data, { cash_balance: value('cashflow.balance', '1234.56'),
      pending_investment: value('cashflow.pending_investment', '200') })
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': overview }) }, global: { stubs: { ChartPanel: true } } })
    await flushPromises()
    const cash = w.get('[aria-label="现金口径"]')
    expect(cash.text()).toContain('1234.56 元'); expect(cash.text()).toContain('200.00 元')
    expect(cash.text()).not.toContain('3000.00'); expect(cash.findAll('thead th')).toHaveLength(2)
    w.unmount()
  })
  it('keeps the financial summary without showing risk detail on the overview', async () => {
    const o = clone(wire.assets.overview)
    const risk = wire.risk_cases[0]!
    Object.assign(o.data, risk.data)
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/overview/': o }) }, global: { stubs: { ChartPanel: true } } })
    await flushPromises()
    expect(w.find('.summary-metrics').exists()).toBe(true)
    expect(w.find('[aria-label^="投资风险："]').exists()).toBe(false)
    expect(w.find('.findings-table').exists()).toBe(false)
    w.unmount()
  })
  it('rejects a goal from another run rather than combining values', async () => {
    const goal = clone(wire.assets.goals); goal.run_id = 'other-run'
    const w = mount(OverviewView, { props: { transport: fixtureTransport({ '/api/v1/goals/': goal }) }, global: { stubs: { ChartPanel: true } } })
    await flushPromises()
    expect(w.text()).toContain('批次或策略不一致')
    expect(w.text()).not.toContain('目标已关闭')
    w.unmount()
  })
  it.each([403, 503])('handles HTTP %s without fabricated balances', async status => {
    const transport = fixtureTransport({ '/api/v1/overview/': new ApiError(status, status === 403 ? 'OWNER_REQUIRED' : 'CURRENT_ASSESSMENT_UNAVAILABLE') })
    const w = mount(OverviewView, { props: { transport }, global: { stubs: { ChartPanel: true } } })
    await flushPromises()
    expect(w.find('[role="alert"]').exists()).toBe(true)
    expect(w.find('[data-metric-value]').exists()).toBe(false)
    w.unmount()
  })
})
