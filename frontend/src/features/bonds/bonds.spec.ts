import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import BondsView from '../../views/BondsView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import { quotedBonds } from '../../../tests/fixtures/bond-quotes'
import { ApiError } from '../../api/client'
describe('WU033 bond sections and independent customer quote directions', () => {
  it.each([true, false])('hides quote availability details when sell side is missing=%s', async missing => {
    const quote = quotedBonds(), row = quote.data[0]!
    row.client_buy_price.used_in_current_run = true; row.client_buy_price.valuation_input_binding = 'IN_CURRENT_RUN'
    row.used_in_current_run = missing
    if (missing) { row.client_sell_price.value = null; row.client_sell_price.availability = 'MISSING'; row.coverage.available_sides = ['CLIENT_BUY'] }
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': quote }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const rendered = w.get('[aria-label="债市宝公开报价"] tbody tr')
    expect(rendered.text()).not.toContain('客户买入方向：')
    expect(rendered.text()).not.toContain('客户卖出方向：')
    w.unmount()
  })
  it('shows buy quotations without sell price, sell yield, maturity date or availability', async () => {
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': quotedBonds() }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    expect(w.findAll('h2').map(node => node.text())).toEqual(['总览', '持仓债券', '农行债市宝行情', '期限结构', '现金流'])
    const table = w.find('[aria-label="债市宝公开报价"]')
    const headers = table.findAll('thead th').map(node => node.text())
    expect(headers).toHaveLength(8)
    expect(headers).not.toContain('到期日')
    expect(headers).not.toContain('报价可用性')
    for (const value of ['客户买入价格', '客户买入 YTM', '101.25', '3.10', '7年10个月']) expect(table.text()).toContain(value)
    for (const value of ['客户卖出价格', '客户卖出 YTM', '99.125']) expect(table.text()).not.toContain(value)
    expect(table.text()).not.toContain('2034-08-15')
    expect(table.text()).not.toContain('报价日期')
    expect(w.text()).toContain('元 / 1bp'); expect(w.text()).toContain('不代表已收款')
    expect(w.text()).toContain('当前估值批次未保存久期贡献')
    w.unmount()
  })
  it('keeps an unavailable buy price unknown and never substitutes the sell price', async () => {
    const quote = quotedBonds(); quote.data[0]!.client_buy_price.value = null
    quote.data[0]!.client_buy_price.availability = 'MISSING'; quote.data[0]!.client_buy_price.not_evaluated_reason = 'ACCEPTED_QUOTE_SIDE_UNAVAILABLE'
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': quote }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const row = w.find('[aria-label="债市宝公开报价"] tbody tr')
    expect(row.get('[data-price-side="CLIENT_BUY"]').text()).toContain('未提供')
    expect(row.get('[data-price-side="CLIENT_BUY"]').text()).not.toContain('99.125')
    expect(row.find('[data-price-side="CLIENT_SELL"]').exists()).toBe(false)
    w.unmount()
  })
  it('uses buy-side risk metrics for quotations while keeping captured holding metrics', async () => {
    const quote = quotedBonds(), holdings = clone(wire.assets.bonds)
    Object.assign(quote.data[0]!.client_buy_ytm, { modified_duration: '2.3456', dv01_per_100: '0.023456' })
    Object.assign(quote.data[0]!.client_sell_ytm, { modified_duration: '7.6543', dv01_per_100: '0.076543' })
    const holding = holdings.data.holdings[0]!
    Object.assign(holding.ytm, { value: '0.042', state: 'EVALUATED', not_evaluated_reason: null })
    Object.assign(holding, { cost_xirr: { ...holding.ytm, value: '0.0123' } })
    Object.assign(holding.modified_duration, { value: '6.75', state: 'EVALUATED', not_evaluated_reason: null })
    Object.assign(holding.dv01, { value: '3.45', state: 'EVALUATED', not_evaluated_reason: null })
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/': holdings,
      '/api/v1/bonds/quotes/?limit=50&offset=0': quote }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const table = w.get('.quotes-table')
    expect(table.text()).toContain('2.35')
    expect(table.text()).toContain('0.02')
    expect(table.text()).not.toContain('7.65')
    for (const value of ['成本年化回报 XIRR', '1.23', '6.75', '3.45']) expect(w.get('.holdings-table').text()).toContain(value)
    expect(w.get('.holdings-table').text()).not.toContain('4.20')
    expect(w.text()).toContain('当前市场组合 YTM')
    w.unmount()
  })
  it('shows unknown cost return for historical payloads without falling back to market YTM', async () => {
    const holdings = clone(wire.assets.bonds)
    Object.assign(holdings.data.holdings[0]!.ytm, { value: '0.042', state: 'EVALUATED', not_evaluated_reason: null })
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/': holdings }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    expect(w.get('.holdings-table').text()).toContain('成本年化回报 XIRR')
    expect(w.get('.holdings-table').text()).toContain('未知')
    expect(w.get('.holdings-table').text()).not.toContain('4.20')
    w.unmount()
  })
  it('rejects quote sides mislabeled by the payload and retains the holdings', async () => {
    const quote = quotedBonds(); quote.data[0]!.client_buy_price.side = 'CLIENT_SELL'
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': quote }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises(); expect(w.text()).toContain('999000'); expect(w.find('[role="alert"]').exists()).toBe(true); w.unmount()
  })
  it('shows API-known unavailable cashflows and source errors without inventing prices', async () => {
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': new ApiError(503, 'UNAVAILABLE') }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises(); expect(w.text()).toContain('现金流输入不足'); expect(w.text()).toContain('UNAVAILABLE'); w.unmount()
  })
  it('groups contractual cashflows by date on one timeline', async () => {
    const cashflows = clone(wire.assets.cashflows)
    const amount = { ...clone(wire.assets.bonds.data.market_value), value: '89.00', state: 'EVALUATED', not_evaluated_reason: null }
    const entry = (date: string, instrument_code: string) => ({ date, instrument_code, amount, date_basis: 'CONTRACTUAL_DATE_ESTIMATE', received: false })
    const response = { ...cashflows, data: { ...cashflows.data, cashflows: [
      entry('2028-05-15', '250420'), entry('2027-05-15', '250420'), entry('2027-05-15', '250421'),
    ] } }
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/cashflows/?limit=50&offset=0': response }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const timeline = w.get('ol[aria-label="未来合同现金流时间轴"]')
    expect(timeline.findAll('time').map(node => node.text())).toEqual(['2027-05-15', '2028-05-15'])
    expect(timeline.findAll('ul')[0]!.findAll('li')).toHaveLength(2)
    expect(timeline.text()).toContain('计划票息及本金 89.00 元')
    expect(w.find('[aria-label="未来合同现金流"] table').exists()).toBe(false)
    w.unmount()
  })
})
