import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { privacyMode } from '../theme/privacy'
import OverviewView from '../../views/OverviewView.vue'
import CashView from '../../views/CashView.vue'
import RepaymentCoverage from '../finance/RepaymentCoverage.vue'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'

const checkedAt = '2026-11-22T00:00:00Z'
function snapshot(state: 'CURRENT' | 'ERROR' | 'STALE') {
  return { schema_version: 1, scope: 'ACCOUNT', state, generated_at: checkedAt,
    valid_until: '2026-11-22T00:00:30Z', version: 'test', reason: state === 'ERROR' ? 'DISPLAY_BUILD_FAILED' : null }
}

afterEach(() => { vi.useRealTimers() })

describe('账户页面的快照状态', () => {
  for (const [view, page] of [[OverviewView, 'overview'], [CashView, 'cash']] as const) {
    it.each(['ERROR', 'STALE'] as const)(page + ' 不再显示顶部快照过期横幅 %s', async state => {
      const data = { ...wire.assets[page], display_snapshot: snapshot(state) }
      const wrapper = mount(view, { props: { transport: fixtureTransport({ ['/api/v1/' + page + '/']: data }) },
        global: { stubs: { ChartPanel: true, RouterLink: true, ManualControls: true } } })
      try {
        await flushPromises()
        const badge = wrapper.get('[data-snapshot-badge]')
        expect(badge.get('summary').text()).toContain(state === 'ERROR' ? '更新失败' : '已过期')
        expect(badge.attributes('open')).toBeUndefined()
        await badge.get('summary').trigger('click')
        expect(badge.attributes('open')).toBeDefined()
        expect(badge.text()).toContain('生成时间')
        expect(badge.text()).toContain(state === 'ERROR' ? 'DISPLAY_BUILD_FAILED' : '超过有效期')
        expect(wrapper.find('[data-snapshot-warning]').exists()).toBe(false)
      } finally { wrapper.unmount() }
    })
  }
  it('总览停留到有效期结束时不再弹出过期横幅', async () => {
    vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
    vi.setSystemTime(new Date(checkedAt))
    const transport = fixtureTransport({ '/api/v1/overview/': { ...wire.assets.overview, display_snapshot: snapshot('CURRENT') } })
    const wrapper = mount(OverviewView, { props: { transport }, global: { stubs: { ChartPanel: true, RouterLink: true } } })
    try {
      await flushPromises()
      expect(wrapper.find('[data-snapshot-warning]').exists()).toBe(false)
      expect(wrapper.find('[data-snapshot-badge]').exists()).toBe(false)
      await vi.advanceTimersByTimeAsync(30001)
      expect(wrapper.find('[data-snapshot-badge]').exists()).toBe(true)
      expect(wrapper.find('[data-snapshot-warning]').exists()).toBe(false)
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

  it('当前偿债快照保留部分预测及净资产，并展示精确的未偿本金和生成时间', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(checkedAt))
    const overview = wire.assets.overview
    const coverage = { ...overview, display_snapshot: snapshot('CURRENT'), data: {
      net_assets: { ...overview.data.personal_total, state: 'EVALUATED', value: '-1234.50' }, forecast: {
        state: 'UNKNOWN', reason: 'DCA_CALENDAR_BUDGET_UNKNOWN', outstanding_principal_minor: '9007199254740993',
        payments: [{ id: 'first', name: '合成负债', date: '2026-12-08', overdue: false, amount_minor: 20000,
          available_before_minor: 15000, shortfall_minor: 15000, same_day_total_minor: 30000, same_day_count: 2 }],
      },
    } }
    const transport = fixtureTransport({ '/api/v1/finance/coverage/': coverage })
    const wrapper = mount(CashView, { props: { transport }, global: { stubs: { ChartPanel: true, ManualControls: true } } })
    try {
      await flushPromises()
      await wrapper.get('[data-tab="liabilities"]').trigger('click')
      await flushPromises()
      const region = wrapper.get('[aria-label="偿债覆盖预测"]')
      expect(region.find('[data-snapshot-warning]').exists()).toBe(false)
      expect(region.get('time[datetime="' + checkedAt + '"]').isVisible()).toBe(true)
      expect(region.text()).toContain('部分可评估')
      expect(region.text()).toContain('定投预算待确认')
      const metrics = region.get('dl')
      expect(metrics.text()).toContain('90,071,992,547,409.93')
      expect(metrics.text()).toContain('-1,234.50')
      expect(region.get('[aria-label="负债偿还覆盖表"]').text()).toContain('同日 2 笔应还合计 300.00 元')
      const standalone = mount(RepaymentCoverage, { props: { transport } })
      try {
        await flushPromises()
        expect(standalone.get('dl').text()).toContain('-1,234.50')
        privacyMode.value = true
        await flushPromises()
        expect(wrapper.find('.payment-table').exists()).toBe(false)
        expect(standalone.get('dl').text()).not.toContain('90,071,992,547,409.93')
        expect(standalone.get('dl').text()).not.toContain('-1,234.50')
        expect(standalone.get('tbody').text()).toContain('同日 2 笔应还合计 **** 元')
        expect(standalone.get('tbody').text()).not.toContain('.00')
      } finally { standalone.unmount() }
    } finally { privacyMode.value = false; wrapper.unmount() }
  })

  it.each([
    { state: 'READY', known: true, label: '已评估', gap: '0.00 元' },
    { state: 'UNKNOWN', known: false, label: '暂不可评估', gap: '—' },
  ])('区分 $label 的还款缺口', async ({ state, known, label, gap }) => {
    const overview = wire.assets.overview
    const payment = { id: 'first', name: '合成负债', date: '2026-12-08', overdue: false, amount_minor: 20000,
      available_before_minor: 25000, shortfall_minor: 0, same_day_total_minor: 20000, same_day_count: 1 }
    const transport = fixtureTransport({ '/api/v1/finance/coverage/': { ...overview, data: {
      net_assets: overview.data.personal_total, forecast: { state, reason: known ? null : 'FINANCIAL_STATE_UNSET', payments: known ? [payment] : [] },
    } } })
    const coverage = mount(RepaymentCoverage, { props: { transport } })
    try {
      await flushPromises()
      expect(coverage.get('.status-badge').text()).toBe(label)
      const metric = coverage.findAll('dl > div').find(entry => entry.get('dt').text() === '已评估最大同日缺口')!
      expect(metric.get('dd').text()).toBe(gap)
      expect(coverage.find('table').exists()).toBe(known)
    } finally { coverage.unmount() }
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
