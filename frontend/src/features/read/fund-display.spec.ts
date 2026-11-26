import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import MetricValue from '../../components/MetricValue.vue'
import HoldingsTable from './HoldingsTable.vue'
import DcaTable from './DcaTable.vue'
import { dca, holding } from './assets'
import { amount, fixedDecimal, percent } from './format'
import { clone, wire } from '../../../tests/fixtures/read'
import { summaryFixture } from '../fund-fees/summary-fixtures'

describe('fund holding display precision and names', () => {
  it.each([
    ['0.040632653061224489795918367346938775510204081632653', '4.06'],
    ['-0.038277777777777777777777777777777777777777777777778', '-3.83'],
    ['0', '0.00'], ['0.00005', '0.01'], ['-0.00005', '-0.01'], ['-0.000001', '0.00'],
    ['0.999999', '100.00'], ['9007199254740993.12345', '900719925474099312.35'],
  ])('rounds displayed percentage %s to %s without changing the input', (value, expected) => {
    expect(percent(value, 2)).toBe(expected)
  })
  it('preserves null and exact formatting when no precision is requested', () => {
    expect(percent(null, 2)).toBe('—')
    expect(percent('0.12345678')).toBe('12.345678')
  })
  it('rounds system-calculated money as text while keeping missing values unknown', () => {
    expect(fixedDecimal('12345678901234567890.125')).toBe('12345678901234567890.13')
    expect(fixedDecimal('-0.005')).toBe('-0.01')
    expect(fixedDecimal('-0.001')).toBe('0.00')
    expect(amount(null, 'CNY', 2)).toBe('未提供')
  })
  it.each([
    ['017641', 'equity', 'sp500', '摩根标普500指数(QDII)人民币A'],
    ['019172', 'equity', 'nasdaq100', '摩根纳斯达克100指数(QDII)人民币A'],
    ['021707', 'equity', 'china_low_vol_dividend', '富国中证红利低波动ETF发起式联接A'],
    ['000307', 'gold', 'gold', '易方达黄金ETF联接A'],
  ])('shows the confirmed name next to holding code %s', (code, module, classification, name) => {
    const source = clone(module === 'gold' ? wire.assets.gold.data.funds[0]! : wire.assets.equity.data.holdings[0]!)
    Object.assign(source, { asset_code: code, module, classification })
    const row = holding(source)
    Object.assign(row.unrealized_pl!, { value: '12.34', state: 'EVALUATED', not_evaluated_reason: null })
    Object.assign(row.unrealized_return!, { value: '-0.0382777777777777777777777777777777', state: 'EVALUATED', not_evaluated_reason: null })
    const w = mount(HoldingsTable, { props: { rows: [row], compact: true } })
    const identity = w.get('.holding-identity').text()
    expect(identity).toContain(code); expect(identity).toContain(name)
    const label = w.findAll('dt').find(dt => dt.text() === '浮动收益率')
    expect(label?.element.nextElementSibling?.textContent).toBe('-3.83 %')
    expect(w.get('dd .signed-metric.positive').text()).toBe('12.34 元')
    expect(w.get('dd .signed-metric.negative').text()).toBe('-3.83 %')
    expect(row.unrealized_return!.value).toBe('-0.0382777777777777777777777777777777')
    w.unmount()
  })
  it('shows a name unavailable message for an unknown code without guessing', () => {
    const row = holding(clone(wire.assets.equity.data.holdings[0]!))
    row.asset_code = 'UNKNOWN-FUND'
    const w = mount(HoldingsTable, { props: { rows: [row] } })
    expect(w.get('.holding-identity').text()).toContain('UNKNOWN-FUND')
    expect(w.get('.holding-identity').text()).toContain('名称未提供'); w.unmount()
  })
  it('formats the return summary to the same two decimal places', () => {
    const value = clone(wire.assets.equity.data.unrealized_return)
    Object.assign(value, { value: '0.0406326530612244897959183673', state: 'EVALUATED', not_evaluated_reason: null })
    const w = mount(MetricValue, { props: { metric: value, decimals: 2, compact: true } })
    expect(w.get('[data-metric-value]').text()).toBe('4.06'); w.unmount()
  })
  it('also identifies the fund in the DCA table', () => {
    const row = holding(clone(wire.assets.equity.data.holdings[0]!)); row.asset_code = '017641'
    const plan = dca({ ...wire.assets.equity.data.dca_plans[0]!, holding_id: row.holding_id })
    const w = mount(DcaTable, { props: { rows: [plan], holdings: [row] } })
    expect(w.get('tbody th').text()).toContain('017641')
    expect(w.get('tbody th').text()).toContain('摩根标普500指数(QDII)人民币A'); w.unmount()
  })
  it('shows the workday cadence and separates it from the planned amount', () => {
    const plan = dca({ ...wire.assets.equity.data.dca_plans[0]!, frequency_kind: 'WORKDAY' })
    const w = mount(DcaTable, { props: { rows: [plan], holdings: [] } })
    expect(w.get('table').classes()).toContain('dca-table')
    expect(w.get('tbody .dca-frequency-column').text()).toBe('每个申购开放日')
    w.unmount()
  })
  it('shows the dated fee source only when the document belongs to the displayed plan share', async () => {
    const summary = summaryFixture()
    const plan = dca({ ...wire.assets.equity.data.dca_plans[0]!, fund_code: '017641', amount: '100',
      purchase_terms: { schema_version: 1, channel: 'OTHER', channel_name: '测试渠道', discount: '1', official_summary: summary } })
    const view = mount(DcaTable, { props: { rows: [plan], holdings: [] } })
    expect(view.get('a').attributes('href')).toBe(summary.source_url)
    for (const fact of ['测试渠道', '1 折', '申购费 0.12 元', summary.publication_date]) expect(view.text()).toContain(fact)
    await view.setProps({ rows: [{ ...plan, fund_code: '019172' }] })
    expect(view.find('a').exists()).toBe(false)
    expect(view.text()).toContain('申购费与净额待核实')
    view.unmount()
  })
})
