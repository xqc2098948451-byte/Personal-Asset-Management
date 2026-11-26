import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, onTestFinished } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import GoldView from '../../views/GoldView.vue'
import AppShell from '../../layouts/AppShell.vue'
import { api } from '../../api/client'
import ResourceFeedback from './ResourceFeedback.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import { createMemoryHistory, createRouter } from 'vue-router'
import { filterQuotes } from '../bonds/quotes'
import { quotedBonds } from '../../../tests/fixtures/bond-quotes'
import { quoteRow } from '../bonds/contracts'

const stubs = { ManualConfirmationDrawer: true, ChartPanel: true }
describe('approved workspace layout', () => {
  for (const [name, view, route] of [['股票', EquityView, 'equity'], ['黄金', GoldView, 'gold']] as const) {
    it(`${name} shows the dates of displayed NAVs and separates holdings, plans and pool`, async () => {
      const data = clone(wire.assets[route])
      const key = 'holdings' in data.data ? 'holdings' : 'funds'
      const first = 'holdings' in data.data ? data.data.holdings[0]! : data.data.funds[0]!
      const nav = { ...first.nav, value: '1.23456', as_of_date: '2026-11-26' }
      const rows = [{ ...first, nav },
        { ...first, holding_id: 'nav-second', nav: { ...nav, as_of_date: '2026-11-24' } },
        { ...first, holding_id: 'nav-undated', nav: { ...nav, as_of_date: undefined } },
        { ...first, holding_id: 'nav-missing', nav: null }]
      const response = { ...data, data: { ...data.data, [key]: rows } }
      const w = mount(view, { props: { transport: fixtureTransport({ [`/api/v1/${route}/`]: response }) }, global: { stubs } })
      await flushPromises()
      expect(w.get('[aria-label="资产内容"] [aria-selected="true"]').text()).toBe('持仓')
      expect(w.get('[data-panel="holdings"]').text()).toContain('持仓净值日期范围：2026-11-24 至 2026-11-26')
      expect(w.findAll('.holding-nav dd').slice(-3).map(node => node.text()))
        .toEqual(['1.2346（2026-11-24）', '1.2346（日期未提供）', '—'])
      expect(w.findComponent({ name: 'InvestmentSettlementForm' }).exists()).toBe(false)
      expect(w.findAll('h2').map(x => x.text())).not.toContain('总览')
      await w.get('[role="tab"][data-tab="dca"]').trigger('click')
      expect(w.get('[data-panel="dca"]').isVisible()).toBe(true)
      expect(w.get('[data-panel="holdings"]').isVisible()).toBe(false)
      w.unmount()
    })
  }
  it('toggles the sidebar by its surface without toggling when navigating', async () => {
    const authenticated = api.state.authenticated
    onTestFinished(() => { api.state.authenticated = authenticated })
    api.state.authenticated = true
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:pathMatch(.*)*', component: { template: '<input value="draft">' } }] })
    await router.push('/equity'); await router.isReady()
    const w = mount(AppShell, { global: { plugins: [router] } })
    expect(w.text()).not.toContain('个人工作空间')
    await w.get('.brand').trigger('click')
    expect(w.classes()).toContain('sidebar-collapsed')
    await w.get('nav a').trigger('click')
    await flushPromises()
    expect(w.classes()).toContain('sidebar-collapsed')
    expect(w.get('input').element.value).toBe('draft')
    w.unmount()
  })
  it('does not insert a loading row during successful background refresh', () => {
    const w = mount(ResourceFeedback, { props: { busy: true, hasValue: true, error: '', receivedAt: null } })
    expect(w.text()).toBe(''); w.unmount()
  })
  it('splits the former five-to-ten-year filter exactly at seven years', () => {
    const base = quoteRow(quotedBonds().data[0]!)
    const rows = ['5', '5.1', '7', '7.1', '10', '10.1'].map((term, i) => ({ ...base, instrument_code: String(i), remaining_maturity: term }))
    expect(filterQuotes(rows, 'ALL', 'FIVE_TO_SEVEN', 'CODE').map(r => r.remaining_maturity)).toEqual(['5.1', '7'])
    expect(filterQuotes(rows, 'ALL', 'SEVEN_TO_TEN', 'CODE').map(r => r.remaining_maturity)).toEqual(['7.1', '10'])
  })
})
