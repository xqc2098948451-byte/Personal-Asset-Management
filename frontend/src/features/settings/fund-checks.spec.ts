import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import FundChecks from './FundChecks.vue'

const metric = (expected: string | null, reported: string | null, difference: string | null, status = 'MATCH') => ({ expected, reported, difference, status })
function row(id: string, period = '2026-11') {
  return { id, fund_code: '017641', module: 'equity', period, as_of_date: `${period}-04`,
    comparison: { units: metric(null, '600', null, 'NOT_EVALUATED'), total_cost: metric('1100.75', '1200.00', '99.25', 'DIFFERENCE'),
      market_value: metric(null, '1180', null, 'NOT_EVALUATED'), unrealized_pl: metric(null, '-20', null, 'NOT_EVALUATED'),
      unrealized_return: metric(null, '-0.01666667', null, 'NOT_EVALUATED') },
    prediction: { reasons: ['FEE_UNCONFIRMED'], applications: [{ date: `${period}-02`, amount: '100',
      confirmation: { application_date: `${period}-02`, expected_confirmation_date: `${period}-04`, waiting_open_days: 2, reason: null } }] } }
}
function setup(rows = [row('first')]) {
  const calls: string[] = []
  const data = { rule_status: 'USER_RULE_UNVERIFIED', rows, upcoming: [{ plan_id: 'plan', fund_code: '017641', module: 'equity',
    amount: '100', fee_status: 'FEE_UNCONFIRMED', confirmation: { application_date: '2026-11-02', expected_confirmation_date: '2026-11-04', waiting_open_days: 2, reason: null } }] }
  const transport = { async request<T>(path: string): Promise<T> { calls.push(path); return { schema_version: 'system-read-v1', data } as T } }
  return { data, calls, transport }
}

describe('fund calculation checks', () => {
  it('distinguishes confirmed plan fees from unknown plan fees', async () => {
    const h = setup([])
    h.data.upcoming[0]!.fee_status = 'FEE_CONFIRMED'
    const view = mount(FundChecks, { props: { transport: h.transport } }); await flushPromises()
    expect(view.text()).toContain('申购费用已确认')
    expect(view.text()).not.toContain('申购费用未知')
    view.unmount()
  })
  it('starts collapsed, groups monthly differences and keeps unknown fee and timing evidence explicit', async () => {
    const h = setup([row('november'), row('october', '2026-10')])
    const view = mount(FundChecks, { props: { transport: h.transport } }); await flushPromises()
    expect(view.get('[data-fund-checks]').attributes('open')).toBeUndefined()
    for (const text of ['2 项待核对', '2026-11', '2026-10', '99.25', '-20.00', '无法核验', '费用尚未核实',
      '月度数值一致不代表 T+1 / T+2', '2026-11-04']) expect(view.text()).toContain(text)
    expect(h.calls).toEqual(['/api/v1/system/fund-checks/'])
    expect(view.find('input').exists()).toBe(false)
    view.unmount()
  })
  it('does not present a fee-limited forecast as a successful check and hides fully matched rows', async () => {
    const matched = row('matched')
    for (const key of Object.keys(matched.comparison) as Array<keyof typeof matched.comparison>) {
      matched.comparison[key] = metric('100', '100', '0')
    }
    const h = setup([matched])
    const view = mount(FundChecks, { props: { transport: h.transport } }); await flushPromises()
    expect(view.text()).toContain('当前已记录的指标均一致')
    expect(view.find('article').exists()).toBe(false)
    view.unmount()
  })
  it('rejects malformed metric evidence and does not turn a failed read into all clear', async () => {
    const h = setup()
    h.data.rows[0]!.comparison.units.status = 'SUCCESS'
    const view = mount(FundChecks, { props: { transport: h.transport } }); await flushPromises()
    expect(view.find('[role="alert"]').exists()).toBe(true)
    expect(view.text()).not.toContain('当前已记录的指标均一致')
    expect(view.find('article').exists()).toBe(false)
    view.unmount()
  })
})
