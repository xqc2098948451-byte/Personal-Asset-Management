import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import OverviewView from '../../views/OverviewView.vue'
import CashView from '../../views/CashView.vue'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'

const checkedAt = '2026-11-22T00:00:00Z'
function snapshot(state: 'CURRENT' | 'ERROR' | 'STALE') {
  return { schema_version: 1, scope: 'ACCOUNT', state, generated_at: checkedAt,
    valid_until: '2026-11-22T00:00:30Z', version: 'test', reason: state === 'ERROR' ? 'DISPLAY_BUILD_FAILED' : null }
}

afterEach(() => { vi.useRealTimers() })

describe('账户页面的快照状态', () => {
  for (const [view, page] of [[OverviewView, 'overview'], [CashView, 'cash']] as const) {
    it.each(['ERROR', 'STALE'] as const)(page + ' 标出上次成功时间和当前状态 %s', async state => {
      const data = { ...wire.assets[page], display_snapshot: snapshot(state) }
      const wrapper = mount(view, { props: { transport: fixtureTransport({ ['/api/v1/' + page + '/']: data }) },
        global: { stubs: { ChartPanel: true, RouterLink: true, ManualControls: true } } })
      try {
        await flushPromises()
        const notice = wrapper.get('[data-snapshot-warning]')
        expect(notice.text()).toContain(state === 'ERROR' ? '更新失败' : '已过期')
        expect(notice.get('time').attributes('datetime')).toBe(checkedAt)
      } finally { wrapper.unmount() }
    })
  }
  it('总览停留到有效期结束时自动提示', async () => {
    vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
    vi.setSystemTime(new Date(checkedAt))
    const transport = fixtureTransport({ '/api/v1/overview/': { ...wire.assets.overview, display_snapshot: snapshot('CURRENT') } })
    const wrapper = mount(OverviewView, { props: { transport }, global: { stubs: { ChartPanel: true, RouterLink: true } } })
    try {
      await flushPromises()
      expect(wrapper.find('[data-snapshot-warning]').exists()).toBe(false)
      await vi.advanceTimersByTimeAsync(30001)
      expect(wrapper.get('[data-snapshot-warning]').text()).toContain('已过期')
    } finally { wrapper.unmount() }
  })

  it.each(['ERROR', 'STALE'] as const)('现金当前但偿债预测 %s 时在预测区域标出来源时间', async state => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(checkedAt))
    const overview = wire.assets.overview
    const coverage = { ...overview, display_snapshot: snapshot(state), data: {
      net_assets: overview.data.personal_total, forecast: { state: 'READY', reason: null, payments: [] },
    } }
    const transport = fixtureTransport({
      '/api/v1/cash/': { ...wire.assets.cash, display_snapshot: snapshot('CURRENT') },
      '/api/v1/finance/coverage/': coverage,
    })
    const wrapper = mount(CashView, { props: { transport }, global: { stubs: { ChartPanel: true, ManualControls: true } } })
    try {
      await flushPromises()
      await wrapper.get('[role=tab]:last-child').trigger('click')
      await flushPromises()
      const region = wrapper.get('[aria-label="偿债覆盖预测"]')
      expect(region.text()).toContain('已明确无待偿还期数')
      const notice = region.get('[data-snapshot-warning]')
      expect(notice.text()).toContain(state === 'ERROR' ? '偿债预测更新失败' : '偿债预测已过期')
      expect(notice.get('time').attributes('datetime')).toBe(checkedAt)
      expect(wrapper.findAll('[data-snapshot-warning]')).toHaveLength(1)
    } finally { wrapper.unmount() }
  })

  it('余额校对打开期间现金快照过期后撤下预留估算，保留账户实填合计', async () => {
    vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
    vi.setSystemTime(new Date(checkedAt))
    const cash = { ...wire.assets.cash, valuation_date: '2026-11-22', data_generation: 4, display_snapshot: snapshot('CURRENT'),
      data: { ...wire.assets.cash.data, cash_budget: { month: '2026-11', basis: 'CONFIRMED', items: [],
        total_minor: 3000, balance_minor: 10000, remaining_fixed_minor: 3000, remaining_dca_minor: 500, available_minor: 6500 } } }
    const transport = fixtureTransport({ '/api/v1/cash/': cash, '/api/v1/cash/calibration-context/': {
      data_generation: 4, data: { today: '2026-11-22', last_calibration_date: null, salary_day: 15,
        salary_in_balance: true, salary_balance_month: '2026-11', cash_positions: [{ position_id: 'p', revision_id: 'r',
          cash_kind: 'INVESTMENT', storage_label: '合成账户', as_of_date: '2026-11-22', amount: { value: '100', unit: 'CNY', scale: 2 } }] } } })
    const wrapper = mount(CashView, { props: { transport }, global: { stubs: { ChartPanel: true, ManualControls: true } } })
    try {
      await flushPromises()
      await wrapper.get('.cash-actions button').trigger('click')
      await flushPromises()
      await wrapper.get('[data-preview-calibration]').trigger('submit')
      expect(wrapper.get('[data-calibration-preview]').text()).toContain('可用现金 65.00 元')
      await vi.advanceTimersByTimeAsync(30000)
      expect(wrapper.get('[data-calibration-preview]').text()).toContain('账户余额合计 100.00 元 · 可用现金 待同日估值核实')
    } finally { wrapper.unmount() }
  })
})
