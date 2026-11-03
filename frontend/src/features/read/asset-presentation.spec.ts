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
      if (item.key === 'cash') Object.assign(root.data, { cashflow: { schema_version: 'cashflow-v1', state: 'READY', missing_reasons: [],
        balance: { ...metric, metric_key: 'cashflow.balance' }, monthly_income: { ...metric, metric_key: 'cashflow.monthly_income' },
        monthly_expense: { ...metric, metric_key: 'cashflow.monthly_expense' }, pending_investment: { ...metric, metric_key: 'cashflow.pending_investment' },
        last_check: null, simulation_plan: null, simulation_plans: [], available_plans: [], pending_simulation_ids: [] } })
      const w = mount(item.view, { props: { transport: fixtureTransport({ [`/api/v1/${item.key}/`]: root }) }, global: { stubs } }); await flushPromises()
      expect(w.findAll('[data-metric-value]').some(node => node.text() === '1234.57')).toBe(true)
      expect(w.findAll('.metric-value .data-date')).toHaveLength(0)
      expect(w.findAll('.metric-value details')).toHaveLength(0)
      expect(w.findAll('.metric-value .status-badge')).toHaveLength(0)
      expect(w.findAll('button').some(button => button.text() === '添加')).toBe(true)
      w.unmount()
    })
  }
})
