import { mount, flushPromises } from '@vue/test-utils'
import { expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import GoldView from '../../views/GoldView.vue'
import BondsView from '../../views/BondsView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

const stubs = { ManualConfirmationDrawer: true }
it.each([['IN_CURRENT_RUN', '7.4321'], ['NOT_IN_CURRENT_RUN', '未提供']] as const)('stock NAV respects the frozen input binding %s', async (binding, expected) => {
  const equity = clone(wire.assets.equity)
  Object.assign(equity.data.holdings[0]!.nav, { value: '7.4321', valuation_binding: binding })
  const w = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/': equity }) }, global: { stubs } })
  await flushPromises()
  expect(w.get('.holdings-table thead').text()).toContain('单位净值')
  expect(w.get('.holdings-table .holding-nav').text()).toContain(expected)
  if (binding === 'NOT_IN_CURRENT_RUN') expect(w.get('.holdings-table').text()).not.toContain('7.4321')
  w.unmount()
})
it.each([['equity', EquityView], ['gold', GoldView], ['bonds', BondsView]] as const)('uses the captured valuation date for %s', async (key, view) => {
  const w = mount(view, { props: { transport: fixtureTransport() }, global: { stubs } })
  await flushPromises()
  expect(w.get('.investment-date time').attributes('datetime')).toBe(wire.assets[key].valuation_date)
  w.unmount()
})

it('renders risk shares and maturity proportions only when a captured value exists', async () => {
  const bonds = clone(wire.assets.bonds)
  const fraction = (value: string | null) => ({ ...wire.assets.overview.data.top_level_weights.bond, value })
  Object.assign(bonds.data, { presentation: {
    bands: [{ key: 'FIVE_TO_SEVEN', proportion: fraction('0.4') }, { key: 'OVER_TEN', proportion: fraction(null) }],
    positions: [{ holding_id: 'first', code: 'synthetic', risk_share: fraction('0.3'), duration_contribution: fraction('1.2'), dv01: fraction('2.3') }],
  } })
  const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/': bonds }) }, global: { stubs } })
  await flushPromises()
  expect(w.get('.maturity-labels').text()).toContain('40.00')
  expect(w.get('.maturity-labels').text()).toContain('10年以上')
  expect(w.find('.maturity-stack span').exists()).toBe(false)
  expect(w.get('.risk-breakdown progress').attributes('value')).toBe('30')
  w.unmount()
})
