import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Overview from '../../views/OverviewView.vue'
import Equity from '../../views/EquityView.vue'
import Bonds from '../../views/BondsView.vue'
import Gold from '../../views/GoldView.vue'
import Cash from '../../views/CashView.vue'
import { api } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import type { ReadTransport } from './resource'

const mounted: Array<{ unmount(): void }> = []
const stubs = { RouterLink: true, ChartPanel: true, ManualControls: true, FundPool: true,
  BondQuotesPanel: true, BondPortfolioTrial: true, GoldFundPool: true, CashflowForm: true, InvestmentHistory: true,
  FinancialState: true, RepaymentCoverage: true }
beforeEach(() => { api.state.sessionEpoch++; api.state.authenticated = true })
afterEach(() => { mounted.splice(0).forEach(w => w.unmount()); api.state.authenticated = false; vi.useRealTimers(); vi.restoreAllMocks() })
function hold() { let release!: () => void; const pending = new Promise<void>(r => { release = r }); return { pending, release } }
describe('quiet display reads across asset pages', () => {
  for (const [name, component] of Object.entries({ overview: Overview, equity: Equity, bonds: Bonds, gold: Gold, cash: Cash })) {
    it(`${name} restores its published display before a slow remount read can finish`, async () => {
      const transport = fixtureTransport()
      const first = mount(component, { props: { transport }, global: { stubs } }); mounted.push(first)
      await flushPromises()
      const display = name === 'cash' ? '[aria-label="现金分类与存放明细"]' : name === 'overview' ? '.overview-net' : '.common-card'
      const text = first.get(display).text(); expect(text).not.toContain('正在读取资料')
      first.unmount()
      const second = mount(component, { props: { transport }, global: { stubs } }); mounted.push(second)
      // No promise flush: the same login's decoded snapshot must already be rendered.
      expect(second.get(display).text()).toBe(text)
      expect(second.findAll('[role="status"]').some(row => row.text() === '正在读取资料…')).toBe(false)
      await flushPromises()
    })
  }
  for (const [name, component, delayed] of [
    ['overview', Overview, '/api/v1/history/'], ['cash', Cash, '/api/v1/finance/state/'],
    ['bonds', Bonds, '/api/v1/bonds/cashflows/'],
  ] as const) {
    it(`${name} shows current assets without waiting for auxiliary records`, async () => {
      const fallback = fixtureTransport(), wait = hold()
      const transport: ReadTransport = { async request<T>(path: string) { if (path.startsWith(delayed)) await wait.pending; return fallback.request<T>(path) } }
      const wrapper = mount(component, { props: { transport }, global: { stubs } }); mounted.push(wrapper)
      try { await flushPromises(); expect(wrapper.find('[data-metric-value]').exists()).toBe(true) }
      finally { wait.release(); await flushPromises() }
    })
  }
  it('preserves the repayment coverage tab through an unchanged periodic read', async () => {
    vi.useFakeTimers(); vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
    const data = clone(wire.assets.cash), transport = fixtureTransport({ '/api/v1/cash/': data })
    const wrapper = mount(Cash, { props: { transport }, global: { stubs } }); mounted.push(wrapper); await flushPromises()
    const filter = wrapper.get('[data-tab="liabilities"]')
    await filter.trigger('click'); expect(filter.attributes('aria-selected')).toBe('true')
    await vi.advanceTimersByTimeAsync(60_000); await flushPromises()
    expect(filter.attributes('aria-selected')).toBe('true')
  })
})
