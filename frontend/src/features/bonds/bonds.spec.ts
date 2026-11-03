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
  it('renders ten quotation columns without maturity date or availability', async () => {
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': quotedBonds() }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    expect(w.findAll('h2').map(node => node.text())).toEqual(['总览', '持仓债券', '农行债市宝行情', '期限结构', '现金流'])
    const table = w.find('[aria-label="债市宝公开报价"]')
    const headers = table.findAll('thead th').map(node => node.text())
    expect(headers).toHaveLength(10)
    expect(headers).not.toContain('到期日')
    expect(headers).not.toContain('报价可用性')
    for (const value of ['客户买入价格', '客户卖出价格', '客户买入 YTM', '客户卖出 YTM', '101.25', '99.125', '3.10', '7年10个月']) expect(table.text()).toContain(value)
    expect(table.text()).not.toContain('2034-08-15')
    expect(table.text()).not.toContain('报价日期')
    expect(w.text()).toContain('元 / 1bp'); expect(w.text()).toContain('不代表已收款')
    expect(w.text()).toContain('当前估值批次未保存久期贡献')
    w.unmount()
  })
  it('keeps a missing side unknown and never copies the available price', async () => {
    const quote = quotedBonds(); quote.data[0]!.client_sell_price.value = null
    quote.data[0]!.client_sell_price.availability = 'MISSING'; quote.data[0]!.client_sell_price.not_evaluated_reason = 'ACCEPTED_QUOTE_SIDE_UNAVAILABLE'
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': quote }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const row = w.find('[aria-label="债市宝公开报价"] tbody tr')
    expect(row.findAll('[data-price-side="CLIENT_BUY"]')[0]!.text()).toContain('101.25')
    expect(row.findAll('[data-price-side="CLIENT_SELL"]')[0]!.text()).toContain('未提供')
    expect(row.findAll('[data-price-side="CLIENT_SELL"]')[0]!.text()).not.toContain('101.25')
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
