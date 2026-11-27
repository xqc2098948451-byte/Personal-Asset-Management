import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import BondsView from '../../views/BondsView.vue'
import GoldView from '../../views/GoldView.vue'
import CashView from '../../views/CashView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

const cases = [{ view: EquityView, key: 'equity', metric: 'market_value' }, { view: BondsView, key: 'bonds', metric: 'market_value' },
  { view: GoldView, key: 'gold', metric: 'market_value' }, { view: CashView, key: 'cash', metric: 'total_cash' }] as const
const stubs = { ChartPanel: true, ManualConfirmationDrawer: true }
describe('asset pages keep business facts and leave source diagnostics to monitoring', () => {
  for (const item of cases) {
    it(`${item.key}: rounds calculated amounts while hiding metric evidence dates`, async () => {
      const root = clone(wire.assets[item.key])
      const metric = (root.data as { market_value?: object; total_cash?: object })[item.metric]
      Object.assign(metric!, { value: '1234.567', state: 'EVALUATED', not_evaluated_reason: null, as_of_date: '2026-10-12', data_status: 'STALE' })
      if (item.key === 'cash') Object.assign(root.data, {
        cash_budget: { month: '2026-10', basis: 'CONFIRMED', items: [], total_minor: 0,
          remaining_fixed_minor: 0, remaining_dca_minor: 0, balance_minor: 123457, available_minor: 123457 },
      })
      const w = mount(item.view, { props: { transport: fixtureTransport({ [`/api/v1/${item.key}/`]: root }) }, global: { stubs } }); await flushPromises()
      if (item.key === 'cash') expect(w.get('[data-budget-available] [data-metric-value]').text()).toBe('1,234.57')
      else expect(w.findAll('[data-metric-value]').map(node => node.text())).toContain('1234.57')
      expect(w.findAll('.metric-value .data-date')).toHaveLength(0)
      expect(w.findAll('.metric-value details')).toHaveLength(0)
      expect(w.findAll('.metric-value .status-badge')).toHaveLength(0)
      expect(w.get(item.key === 'cash' ? 'button[data-cash-add]' : 'button.add-entry').text())
        .toContain(item.key === 'cash' ? '添加账户' : '添加持仓')
      w.unmount()
    })
  }
})
