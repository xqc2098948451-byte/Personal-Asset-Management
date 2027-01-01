import { mount, flushPromises } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { privacyMode } from '../theme/privacy'
import BondPortfolioTrial from './BondPortfolioTrial.vue'
import BondsView from '../../views/BondsView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import { quotedBonds } from '../../../tests/fixtures/bond-quotes'
import { readCashflows } from './read-cashflows'
import { readQuotes } from './quotes'
import { ApiError } from '../../api/client'
it.each(['quotes', 'cashflows'])('reads %s in ordered batches of four after page zero', async kind => {
  const quote = quotedBonds(), flow = wire.assets.cashflows
  const calls: number[] = []
  let release!: () => void
  const barrier = new Promise<void>(resolve => { release = resolve })
  const client = { async request<T>(path: string): Promise<T> {
    const offset = Number(path.split('offset=')[1])
    expect(path).toBe(`/api/v1/bonds/${kind}/?limit=50&offset=${offset}`)
    calls.push(offset)
    if (offset === 50) await barrier
    const pagination = { limit: 50, count: 251, offset }
    const codes = Array.from({ length: Math.min(50, 251 - offset) }, (_, i) => String(100000 + offset + i))
    if (kind === 'quotes') return { ...quote, pagination,
      data: codes.map(instrument_code => ({ ...quote.data[0], instrument_code })) } as T
    return { ...flow, pagination, data: { ...flow.data, cashflows: codes.map(instrument_code => ({
      instrument_code, date: '2028-05-15', amount: wire.assets.bonds.data.market_value,
      date_basis: 'CONTRACTUAL_DATE_ESTIMATE', received: false,
    })) } } as T
  } }
  const loading = kind === 'quotes' ? readQuotes(client) : readCashflows(client, flow)
  await flushPromises()
  expect(calls).toEqual([0, 50, 100, 150, 200])
  release()
  const { data } = await loading
  expect(calls.at(-1)).toBe(250)
  expect((Array.isArray(data) ? data : data.cashflows).map(row => row.instrument_code))
    .toEqual(Array.from({ length: 251 }, (_, i) => String(100000 + i)))
})

it.each(['quotes', 'cashflows'])('rejects mixed or stale %s snapshot pages', async kind => {
  const quote = quotedBonds(), flow = wire.assets.cashflows
  const first = { schema_version: 1, scope: 'PUBLIC', state: 'CURRENT', version: 'a',
    generated_at: '2026-10-01T00:00:00Z', valid_until: '2026-10-02T00:00:00Z', reason: null }
  for (const second of [{ ...first, version: 'b' }, { ...first, state: 'STALE' }, undefined]) {
    const client = { async request<T>(path: string): Promise<T> {
      const offset = Number(path.split('offset=')[1])
      const page = { pagination: { offset, count: 51, limit: 50 }, display_snapshot: offset ? second : first }
      const codes = Array.from({ length: offset ? 1 : 50 }, (_, i) => String(100000 + offset + i))
      if (kind === 'quotes') return { ...quote, ...page,
        data: codes.map(instrument_code => ({ ...quote.data[0], instrument_code })) } as T
      return { ...flow, ...page, data: { ...flow.data, cashflows: codes.map(instrument_code => ({
        instrument_code, date: '2028-05-15', amount: wire.assets.bonds.data.market_value,
        date_basis: 'CONTRACTUAL_DATE_ESTIMATE', received: false,
      })) } } as T
    } }
    await expect(kind === 'quotes' ? readQuotes(client) : readCashflows(client, flow)).rejects.toThrow('INCONSISTENT_RUN')
  }
})

describe('WU033 bond sections and independent customer quote directions', () => {
  it.each([true, false])('hides quote availability details when sell side is missing=%s', async missing => {
    const quote = quotedBonds(), row = quote.data[0]!
    row.client_buy_price.used_in_current_run = true; row.client_buy_price.valuation_input_binding = 'IN_CURRENT_RUN'
    row.used_in_current_run = missing
    if (missing) { row.client_sell_price.value = null; row.client_sell_price.availability = 'MISSING'; row.coverage.available_sides = ['CLIENT_BUY'] }
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': quote }) }, global: { stubs: { ManualConfirmationDrawer: true, RouterLink: true } } })
    await flushPromises()
    expect(w.get('.bond-basis').text()).toContain('收益率变动 0.01 个百分点')
    const rendered = w.get('[aria-label="债券公开报价"] tbody tr')
    expect(rendered.text()).not.toContain('客户买入方向：')
    expect(rendered.text()).not.toContain('客户卖出方向：')
    w.unmount()
  })
  it('shows buy quotations without sell price, sell yield, maturity date or availability', async () => {
    const transport = fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': quotedBonds() })
    const w = mount(BondsView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true, RouterLink: true } } })
    await flushPromises()
    expect(transport.calls.filter(call => call.path.includes('/bonds/quotes/'))).toHaveLength(1)
    expect(w.findComponent(BondPortfolioTrial).exists()).toBe(false)
    expect(w.findAll('[role=tab]').map(node => node.text())).toEqual(['持仓', '现金流', '行情', '组合试算'])
    const table = w.find('[aria-label="债券公开报价"]')
    const headers = table.findAll('thead th').map(node => node.text())
    expect(headers).toHaveLength(10)
    expect(headers).not.toContain('到期日')
    expect(headers).not.toContain('报价可用性')
    for (const value of ['买入全价', '客户买入 YTM', '报价时间', '农业银行', '101.25', '3.10', '7年10个月']) expect(table.text()).toContain(value)
    for (const value of ['客户卖出价格', '客户卖出 YTM', '99.125']) expect(table.text()).not.toContain(value)
    expect(table.text()).not.toContain('2034-08-15')
    expect(table.text()).not.toContain('报价日期')
    expect(table.text()).toContain('DV01')
    expect(w.get('.bond-composition').text()).toContain('当前批次暂无风险贡献。')
    w.unmount()
  })
  it('keeps an unavailable buy price unknown and never substitutes the sell price', async () => {
    const quote = quotedBonds(); quote.data[0]!.client_buy_price.value = null
    quote.data[0]!.client_buy_price.availability = 'MISSING'; quote.data[0]!.client_buy_price.not_evaluated_reason = 'ACCEPTED_QUOTE_SIDE_UNAVAILABLE'
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': quote }) }, global: { stubs: { ManualConfirmationDrawer: true, RouterLink: true } } })
    await flushPromises()
    const row = w.find('[aria-label="债券公开报价"] tbody tr')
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
      '/api/v1/bonds/quotes/?limit=50&offset=0': quote }) }, global: { stubs: { ManualConfirmationDrawer: true, RouterLink: true } } })
    await flushPromises()
    const table = w.get('.quotes-table')
    expect(table.text()).toContain('2.35')
    expect(table.text()).toContain('0.02')
    expect(table.text()).not.toContain('7.65')
    await w.get('.holding-row button[aria-expanded]').trigger('click')
    for (const value of ['成本年化回报 XIRR', '1.23', '6.75', '3.45']) expect(w.get('.holding-row').text()).toContain(value)
    expect(w.get('.holding-row').text()).not.toContain('4.20')
    expect(w.text()).toContain('市场组合 YTM')
    w.unmount()
  })
  it('shows unknown cost return for historical payloads without falling back to market YTM', async () => {
    const holdings = clone(wire.assets.bonds)
    Object.assign(holdings.data.holdings[0]!.ytm, { value: '0.042', state: 'EVALUATED', not_evaluated_reason: null })
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/': holdings }) }, global: { stubs: { ManualConfirmationDrawer: true, RouterLink: true } } })
    await flushPromises()
    await w.get('.holding-row button[aria-expanded]').trigger('click')
    expect(w.get('.holding-row').text()).toContain('成本年化回报 XIRR')
    expect(w.get('.holding-row').text()).toContain('未知')
    expect(w.get('.holding-row').text()).not.toContain('4.20')
    w.unmount()
  })
  it('rejects quote sides mislabeled by the payload and retains the holdings', async () => {
    const quote = quotedBonds(); quote.data[0]!.client_buy_price.side = 'CLIENT_SELL'
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': quote }) }, global: { stubs: { ManualConfirmationDrawer: true, RouterLink: true } } })
    await flushPromises(); expect(w.text()).toContain('999000'); expect(w.find('[role="alert"]').exists()).toBe(true); w.unmount()
  })
  it('shows API-known unavailable cashflows and source errors without inventing prices', async () => {
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': new ApiError(503, 'UNAVAILABLE') }) }, global: { stubs: { ManualConfirmationDrawer: true, RouterLink: true } } })
    await flushPromises(); expect(w.get('[aria-labelledby=future-bond-cashflows]').text()).toContain('部分持仓合同资料不足'); expect(w.text()).toContain('UNAVAILABLE'); w.unmount()
  })
  it('keeps same-code cashflows distinct across banks and rejects ambiguous legacy matches', async () => {
    const bonds = clone(wire.assets.bonds)
    const h = bonds.data.holdings[0]!
    Object.assign(h,{bank_code:'ABC',maturity_date:'2027-05-15',face_amount:'100'})
    bonds.data.holdings.push(Object.assign({...h},{bank_code:'BOC',holding_id:'second',face_amount:'200'}))
    const entry = {date:'2027-05-15',instrument_code:h.asset_code,date_basis:'CONTRACTUAL_DATE_ESTIMATE',received:false,
      amount:{...bonds.data.market_value,value:'200',state:'EVALUATED',not_evaluated_reason:null}}
    const response = {...wire.assets.cashflows,pagination:{offset:0,limit:50,count:3},
      data:{...wire.assets.cashflows.data,cashflows:[{...entry,holding_id:h.holding_id,bank_code:'ABC'},
        {...entry,holding_id:'second',bank_code:'BOC'},entry]}}
    const w = mount(BondsView,{props:{transport:fixtureTransport({'/api/v1/bonds/':bonds,
      '/api/v1/bonds/cashflows/?limit=50&offset=0':response})},global:{stubs:{ManualConfirmationDrawer:true,RouterLink:true}}})
    await flushPromises()
    const rows = w.findAll('.flow-payment-table tbody tr').map(r=>r.text())
    expect(rows[0]).toContain('农业银行')
    expect(rows[0]).toContain('到期还本付息')
    expect(rows[1]).toContain('中国银行')
    expect(rows[1]).not.toContain('付息')
    expect(rows[2]).toContain('未提供')
    await w.findAll('.flow-payment-table tbody tr')[1]!.get('button').trigger('click')
    await flushPromises()
    expect(w.getComponent(BondPortfolioTrial).props('rolloverDraft')).toMatchObject({ bank_code: 'BOC', holding_id: 'second' })
    expect(w.get('.trial-budget').text()).toContain('回款来源银行 中国银行')
    expect(w.get('.trial-budget').text()).toContain('试算报价银行')
    w.unmount()
  })
  it('groups contractual cashflows by date on one timeline', async () => {
    const cashflows = clone(wire.assets.cashflows)
    const amount = { ...clone(wire.assets.bonds.data.market_value), value: '89.00', state: 'EVALUATED', not_evaluated_reason: null }
    const entry = (date: string, instrument_code: string) => ({ date, instrument_code, amount, date_basis: 'CONTRACTUAL_DATE_ESTIMATE', received: false })
    const response = { ...cashflows, pagination: {offset:0,limit:50,count:3}, data: { ...cashflows.data, cashflows: [
      entry('2028-05-15', '250420'), entry('2027-05-15', '250420'), entry('2027-05-15', '250421'),
    ] } }
    const w = mount(BondsView, { props: { transport: fixtureTransport({ '/api/v1/bonds/cashflows/?limit=50&offset=0': response }) }, global: { stubs: { ManualConfirmationDrawer: true, RouterLink: true } } })
    await flushPromises()
    const holdings = w.get('#bonds-panel-holdings[role=tabpanel]')
    expect(holdings.find('[aria-labelledby=future-bond-cashflows]').exists()).toBe(false)
    await w.get('[data-tab=cashflow]').trigger('click')
    const cashflowPanel = w.get('#bonds-panel-cashflow[role=tabpanel]')
    const cashflowsSection = cashflowPanel.get('[aria-labelledby=future-bond-cashflows]')
    expect(cashflowsSection.isVisible()).toBe(true)
    expect(cashflowsSection.get('h2').text()).toBe('未来现金流')
    const timeline = cashflowsSection.get('[aria-label="合同回款日期"]')
    expect(timeline.findAll('time').map(node => node.text())).toEqual(['2027-05-15', '2028-05-15'])
    const table = w.get('[aria-label="所选日期回款明细"] table')
    expect(table.findAll('thead th').map(th => th.text())).toEqual(['债券','回款类型','预计金额（元）','操作'])
    expect(table.findAll('tbody tr')).toHaveLength(2)
    expect(table.findAll('tbody tr')[0]!.findAll('th,td').map(cell=>cell.text())).toEqual(['250420','未提供','89.00','—'])
    await timeline.findAll('button')[1]!.trigger('click')
    expect(table.findAll('tbody tr')).toHaveLength(1)
    expect(table.get('tbody tr').text()).toContain('未提供')
    w.unmount()
  })
  it('summarizes signed contract dates, classifies payments, and hands off the chosen maturity budget', async () => {
    const bonds = clone(wire.assets.bonds)
    const holding = bonds.data.holdings[0]!
    Object.assign(holding, { maturity_date: '2027-05-15', face_amount: '90000' })
    bonds.data.holdings.push(Object.assign({ ...holding }, { asset_code: '999001', face_amount: '45000', maturity_date: '2028-05-15' }))
    const quote = quotedBonds()
    const amount = { ...bonds.data.market_value, state: 'EVALUATED', not_evaluated_reason: null }
    const payment = (date: string, instrument_code: string, value: string) => ({
      date, instrument_code, amount: { ...amount, value }, date_basis: 'CONTRACTUAL_DATE_ESTIMATE', received: false,
    })
    const cashflows = clone(wire.assets.cashflows)
    const response = { ...cashflows, pagination: { offset: 0, limit: 50, count: 3 }, data: { ...cashflows.data, coverage: 'FULL', cashflows: [
      payment('2028-05-15', '999001', '45000.00'), payment('2027-05-15', holding.asset_code, '90500.00'),
      payment('2027-01-15', holding.asset_code, '350.25'),
    ] } }
    const w = mount(BondsView, { props: { transport: fixtureTransport({
      '/api/v1/bonds/': { ...bonds, valuation_date: '2026-11-01' },
      '/api/v1/bonds/cashflows/?limit=50&offset=0': response,
      '/api/v1/bonds/quotes/?limit=50&offset=0': quote,
      '/api/v1/bonds/trial/context/': { data: { context_hash: 'test', run_id: null, as_of: null, benchmark: null,
        missing_holdings: [], holdings: [], instruments: [], basis: 'QUOTE_DATE_T0_FEE_INCLUSIVE_TEMPORARY' } },
    }) }, global: { stubs: { ManualConfirmationDrawer: true, RouterLink: true } } })
    await flushPromises()
    const summary = w.get('.flow-summary')
    expect(summary.findAll('dt').map(node => node.text())).toEqual(['近 12 个月预计回款', '最近一笔本金到期', '全周期累计预计回款'])
    const [upcoming, nearest, full] = summary.findAll('dd')
    expect(upcoming!.get('strong').text()).toBe('90,850.25 元')
    expect(upcoming!.get('small').text()).toBe('到期还本 90,500.00 元 · 期间付息 350.25 元')
    const name = quote.data[0]!.name
    expect(nearest!.get('strong').text()).toBe(name)
    expect(nearest!.get('small').text()).toBe('2027-05-15 · 90,500.00 元 · 195 天后')
    expect(full!.text()).toBe('135,850.25 元')

    const timeline = w.get('[aria-label="合同回款日期"]')
    const table = w.get('[aria-label="所选日期回款明细"] table')
    expect(timeline.findAll('button[data-maturity=true] time').map(node => node.text())).toEqual(['2027-05-15', '2028-05-15'])
    expect(table.get('tbody .bond-identity').findAll('strong,small').map(node => node.text())).toEqual([name, holding.asset_code])
    expect(table.findAll('tbody td').map(node => node.text())).toEqual(['期间付息', '350.25', '—'])
    await w.get('.flow-filters button:last-child').trigger('click')
    expect(timeline.findAll('time').map(node => node.text())).toEqual(['2027-05-15', '2028-05-15'])
    expect(table.findAll('tbody td').map(node => node.text())).toEqual(['到期还本付息', '90,500.00', '去组合试算续作'])
    await timeline.findAll('button')[1]!.trigger('click')
    expect(table.findAll('tbody td').map(node => node.text())).toEqual(['到期还本', '45,000.00', '去组合试算续作'])
    await timeline.findAll('button')[0]!.trigger('click')
    await table.get('tbody button').trigger('click')
    expect(w.get('[data-tab=trial]').attributes('aria-selected')).toBe('true')
    expect(w.get('.trial-budget').get('p').text()).toBe(`续作预算：来自 ${name}（2027-05-15 到期），预计回款 90,500.00 元`)
    await w.get('.trial-budget button').trigger('click')
    expect(w.find('.trial-budget').exists()).toBe(false)
    await flushPromises()
    w.unmount()
  })
})

it('买卖份额、总价和额外投入在失焦后脱敏，重新聚焦恢复草稿', async () => {
  const previous = privacyMode.value
  const transport = fixtureTransport({
    '/api/v1/bonds/trial/context/': { data: { context_hash: 'test', run_id: null, as_of: null, benchmark: null,
      missing_holdings: [], holdings: [], instruments: [], basis: 'QUOTE_DATE_T0_FEE_INCLUSIVE_TEMPORARY' } },
  })
  const trial = mount(BondPortfolioTrial, { props: { transport, active: true } })
  try {
    privacyMode.value = true
    await flushPromises()
    await trial.get('[data-test=trial-mode]').setValue('RIDE')
    await trial.findAll('button').find(button => button.text() === '添加拟卖出旧券')!.trigger('click')
    const fields = trial.findAll<HTMLInputElement>('fieldset input[inputmode=decimal][autocomplete=off]')
    expect(fields).toHaveLength(4)
    for (const field of fields) {
      expect(field.element.type).toBe('text')
      await field.trigger('focus')
      await field.setValue('123')
      await field.trigger('blur')
      expect(field.element.value).toBe('****')
      await field.trigger('focus')
      expect(field.element.value).toBe('123')
      await field.trigger('blur')
    }
  } finally { trial.unmount(); privacyMode.value = previous }
})
