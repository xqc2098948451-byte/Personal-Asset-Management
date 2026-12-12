import { mount, flushPromises } from '@vue/test-utils'
import { expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import GoldView from '../../views/GoldView.vue'
import BondsView from '../../views/BondsView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

import { quotedBonds } from '../../../tests/fixtures/bond-quotes'
const stubs = { ManualConfirmationDrawer: true }
it.each(['IN_CURRENT_RUN', 'NOT_IN_CURRENT_RUN'])('shows equity cost, returns and dated latest NAV for %s', async binding => {
  const equity = clone(wire.assets.equity)
  const row = equity.data.holdings[0]!
  Object.assign(row.nav, { value: '7.4321', valuation_binding: binding })
  row.total_cost = '100.00'
  for (const [field, value] of [['market_value', '98.75'], ['unrealized_pl', '-1.25'], ['unrealized_return', '-0.0125']] as const) {
    Object.assign(row[field], { state: 'EVALUATED', not_evaluated_reason: null, value })
  }
  const w = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/': equity }) }, global: { stubs } })
  await flushPromises()
  const holding = w.get('.holding-row')
  const amount = (label: string) => holding.findAll('dt').find(dt => dt.text() === label)?.element.nextElementSibling?.textContent
  expect(amount('总成本')).toBe('100.00 元')
  expect(amount('当前市值')).toBe('98.75 元')
  expect(amount('浮动盈亏')).toBe('-1.25 元')
  expect(amount('浮动收益率')).toBe('-1.25 %')
  expect(amount('最新净值')).toBe('7.4321（2026-10-12）')
  expect(holding.get('.holding-nav time').attributes('datetime')).toBe('2026-10-12')
  w.unmount()
})
it.each([['equity', EquityView], ['gold', GoldView], ['bonds', BondsView]] as const)('uses the captured valuation date for %s', async (key, view) => {
  const w = mount(view, { props: { transport: fixtureTransport() }, global: { stubs } })
  await flushPromises()
  expect(w.get('.investment-date time').attributes('datetime')).toBe(wire.assets[key].valuation_date)
  w.unmount()
})

it('shows positive and unknown maturity bands without a zero-share breakdown', async () => {
  const bonds = clone(wire.assets.bonds)
  const fraction = (value: string | null) => ({ ...wire.assets.overview.data.top_level_weights.bond, value })
  Object.assign(bonds.data, { presentation: {
    bands: [{ key: 'UP_TO_ONE', proportion: fraction('0.00') }, { key: 'FIVE_TO_SEVEN', proportion: fraction('0.4') },
      { key: 'OVER_TEN', proportion: fraction(null) }],
    positions: [{ holding_id: 'first', code: 'synthetic', risk_share: fraction('0.3'), duration_contribution: fraction('1.2'), dv01: fraction('2.3') }],
  } })
  const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/': bonds }) }, global: { stubs } })
  await flushPromises()
  const composition = w.get('.bond-composition')
  expect(composition.findAll('.maturity-labels dt').map(label => label.text())).toEqual(['5–7年', '10年以上'])
  expect(composition.findAll('.maturity-labels dd').map(value => value.text())).toEqual(['40.00 %', '未提供'])
  expect(composition.find('details').exists()).toBe(false)
  expect(w.find('.maturity-stack span').exists()).toBe(false)
  expect(w.get('.risk-breakdown progress').attributes('value')).toBe('30')
  w.unmount()
})

it('orders bond risk shares and uses the same maturity keys for bars and pills', async () => {
  const bonds = clone(wire.assets.bonds), holding = bonds.data.holdings[0]!
  const fraction = (value: string | null) => ({ ...wire.assets.overview.data.top_level_weights.bond, value })
  Object.assign(holding, { maturity_date: '2027-10-12' })
  const long = { ...holding, holding_id: 'long', asset_code: 'LONG', maturity_date: '2032-10-12' }
  bonds.data.holdings.push(long)
  Object.assign(bonds.data, { presentation: {
    bands: [{ key: 'UP_TO_ONE', proportion: fraction('0.4') }, { key: 'FIVE_TO_SEVEN', proportion: fraction('0.6') }],
    positions: [[holding.holding_id, holding.asset_code!, '0.1819'], ['long', 'LONG', '0.8181'], ['unknown', 'UNKNOWN', null]]
      .map(([holding_id, code, share]) => ({ holding_id, code, risk_share: fraction(share ?? null), duration_contribution: fraction(null), dv01: fraction(null) })),
  } })
  const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/': bonds }) }, global: { stubs } })
  await flushPromises()
  const risk = w.findAll('.risk-breakdown > div')
  expect(risk.map(row => row.get('strong').text())).toEqual(['LONG', holding.asset_code, 'UNKNOWN'])
  expect(risk[0]!.text()).toContain('81.81 %')
  const nameToggle = risk[0]!.get('.risk-name')
  expect(nameToggle.attributes('aria-expanded')).toBe('false')
  await nameToggle.trigger('click')
  expect(nameToggle.attributes('aria-expanded')).toBe('true')
  for (const [row, band, label] of [[risk[0]!, 'FIVE_TO_SEVEN', '5–7年'], [risk[1]!, 'UP_TO_ONE', '1年及以内']] as const) {
    expect(row.attributes('data-band')).toBe(band)
    expect(row.get('.maturity-pill').text()).toBe(label)
    expect(w.find(`.maturity-stack [data-band="${band}"]`).exists()).toBe(true)
    expect(w.get(`.maturity-labels [data-band="${band}"] dt`).text()).toBe(label)
  }
  w.unmount()
})

it.each(['2032-01-20', null, undefined])('reads each holding’s material date independently of quotes and cashflows: %s', async maturity => {
  const bonds = clone(wire.assets.bonds), quotes = quotedBonds()
  if (maturity !== undefined) Object.assign(bonds.data.holdings[0]!, { maturity_date: maturity })
  quotes.run_id = 'different-run'
  const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/': bonds,
    '/api/v1/bonds/quotes/?limit=50&offset=0': quotes }) }, global: { stubs } })
  await flushPromises()
  const holding = w.get('[aria-label="债券持仓明细"] .holding-row')
  const toggle = holding.get('button[aria-expanded]'); expect(toggle.attributes('aria-expanded')).toBe('false')
  expect(holding.get('.holding-facts').findAll('dt').map(dt => dt.text())).toEqual(['浮动盈亏', '浮动收益率', '成本年化回报 XIRR'])
  expect(holding.text()).not.toContain('到期日期')
  await toggle.trigger('click'); expect(toggle.attributes('aria-expanded')).toBe('true')
  const details = holding.get('.holding-details')
  const maturityLabel = details.findAll('dt').find(dt => dt.text() === '到期日期')
  expect(maturityLabel?.element.nextElementSibling?.textContent).toBe(maturity ?? '未提供')
  for (const label of ['买入成本（元）', '面额', '修正久期', 'DV01']) expect(details.text()).toContain(label)
  await toggle.trigger('click'); expect(holding.find('.holding-details').exists()).toBe(false)
  w.unmount()
})
