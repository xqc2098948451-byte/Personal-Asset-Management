import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import BondsView from '../../views/BondsView.vue'
import { clone, fixtureTransport } from '../../../tests/fixtures/read'
import { quotedBonds } from '../../../tests/fixtures/bond-quotes'

function quotes() {
  const result = quotedBonds(), base = result.data[0]!
  result.data = Array.from({ length: 15 }, (_, i) => ({ ...clone(base), instrument_code: `TEST${i.toString().padStart(2, '0')}`,
    type: i < 7 ? 'TREASURY' : 'CDB', remaining_maturity: i < 5 ? '0年6个月' : i < 10 ? '2年0个月' : '5年3个月',
    client_buy_ytm: { ...clone(base.client_buy_ytm), value: i === 14 ? null : `0.0${i % 3 + 1}` },
    client_sell_ytm: { ...clone(base.client_sell_ytm), value: i === 0 ? '0.09' : null } }))
  result.pagination.count = 15
  return result
}
async function view(result = quotes()) {
  const transport = fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': result })
  const w = mount(BondsView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } })
  await flushPromises(); return { w, transport }
}
const rows = (w: ReturnType<typeof mount>) => w.findAll('.quotes-table tbody tr')
function filterButton(w: ReturnType<typeof mount>, group: string, label: string) {
  return w.get(`[aria-label="${group}"]`).findAll('button').find(button => button.text() === label)!
}
describe('bond quote filtering and presentation', () => {
  it('compares available banks for the same instrument and switches to a single bank', async () => {
    const first = quotedBonds(), base = first.data[0]!
    const icbc = { ...clone(base), bank_code: 'ICBC', bank_name: '工商银行',
      client_buy_price: { ...base.client_buy_price, value: '104.50', quote_timestamp: '2026-10-12T02:12:15Z' } }
    const transport = fixtureTransport({
      '/api/v1/bonds/quotes/?limit=50&offset=0': first,
      '/api/v1/bonds/quotes/?limit=50&offset=0&bank_code=ALL': {
        ...first, data: [{ ...base, bank_code: 'ABC' }, icbc], pagination: { ...first.pagination, count: 2 },
      },
      '/api/v1/bonds/quotes/?limit=50&offset=0&bank_code=ICBC': { ...first, data: [icbc] },
    })
    const w = mount(BondsView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    await filterButton(w, '报价银行', '全部银行').trigger('click')
    await flushPromises()
    const table = w.get('.quotes-table')
    for (const label of ['农业银行', '工商银行', '买入全价', '客户买入 YTM', '报价时间', '104.50', '10:12:15']) {
      expect(table.text()).toContain(label)
    }
    expect(table.text()).not.toMatch(/卖出全价|99\.125/)
    expect(rows(w)).toHaveLength(2)
    await filterButton(w, '报价银行', '工商银行').trigger('click')
    await flushPromises()
    expect(rows(w)).toHaveLength(1)
    expect(rows(w)[0]!.text()).toContain('工商银行')
    w.unmount()
  })
  it('hides disclosure material, maturity dates and availability details', async () => {
    const { w, transport } = await view()
    expect(w.text()).not.toContain('已采集债券资料')
    expect(transport.calls).not.toContain('/api/v1/bonds/market-data/')
    const quoteTable = w.get('[aria-label="债券公开报价"]')
    expect(quoteTable.text()).not.toContain('报价可用性')
    expect(quoteTable.text()).not.toContain('到期日')
    expect(w.text()).not.toContain('报价日期'); w.unmount()
  })
  it('pages ten rows and applies combined maturity/category filters locally', async () => {
    const { w, transport } = await view(), before = transport.calls.length
    expect(rows(w)).toHaveLength(10)
    await w.get('[aria-label="债券报价分页"]').findAll('button')[1]!.trigger('click')
    expect(rows(w)).toHaveLength(5)
    await filterButton(w, '债券报价类型', '国家开发银行债').trigger('click')
    expect(rows(w)).toHaveLength(8)
    const term = filterButton(w, '债券剩余期限', '1年以上至3年')
    await term.trigger('click')
    expect(term.attributes('aria-pressed')).toBe('true')
    expect(rows(w)).toHaveLength(3); expect(rows(w)[0]!.text()).toContain('TEST07')
    expect(w.get('[aria-label="债券报价分页"]').text()).toContain('第 1 页')
    expect(transport.calls).toHaveLength(before); w.unmount()
  })
  it('dates the visible page, including mixed dates, missing fields and sell-only metadata', async () => {
    const result = quotes()
    result.data.forEach((row, i) => {
      row.client_buy_price.quote_date = i < 10 ? '2026-10-20' : '2026-10-21'
      row.client_sell_price.quote_date = '2026-10-19'
    })
    const sellOnly = result.data[0]!
    sellOnly.coverage.available_sides = ['CLIENT_SELL']
    Object.assign(sellOnly.client_buy_price, { quote_date: null, value: null, availability: 'MISSING' })
    Object.assign(result.data[1]!.client_buy_price, {quote_date:null})
    const {w} = await view(result)
    expect(w.get('.quote-meta').text()).toContain('2026-10-19 至 2026-10-20 · 部分日期未提供')
    expect(rows(w)[0]!.text()).toContain('报价业务日 2026-10-19')
    expect(rows(w)[1]!.text()).toContain('报价业务日 未提供')
    expect(rows(w)[2]!.text()).toContain('报价业务日 2026-10-20')
    await w.get('[aria-label="债券报价分页"]').findAll('button')[1]!.trigger('click')
    expect(w.get('.quote-meta').text()).toContain('本页报价业务日 2026-10-21')
    expect(w.get('.quote-meta').text()).not.toContain('2026-10-19')
    await filterButton(w, '债券报价类型', '国债').trigger('click')
    expect(w.get('.quote-meta').text()).toContain('2026-10-19 至 2026-10-20')
    await filterButton(w, '债券剩余期限', '7年以上至10年').trigger('click')
    expect(w.get('.quote-meta').text()).toContain('本页报价业务日 未提供')
    w.unmount()
  })
  it('sorts buy YTM from the column header before paging with unknown values last', async () => {
    const { w } = await view()
    const header = w.findAll('.quotes-table th').find(th => th.text().startsWith('客户买入 YTM'))!, button = header.get('button')
    expect(header.attributes('aria-sort')).toBe('none')
    expect(w.find('[aria-label="债券YTM排序"]').exists()).toBe(false)
    await button.trigger('click')
    expect(header.attributes('aria-sort')).toBe('ascending')
    expect(rows(w)[0]!.text()).toContain('TEST00')
    await w.get('[aria-label="债券报价分页"]').findAll('button')[1]!.trigger('click')
    expect(rows(w).at(-1)!.text()).toContain('TEST14')
    await button.trigger('click')
    expect(header.attributes('aria-sort')).toBe('descending')
    expect(rows(w)[0]!.text()).toContain('TEST02')
    expect(w.get('[aria-label="债券报价分页"]').text()).toContain('第 1 页')
    await w.get('[aria-label="债券报价分页"]').findAll('button')[1]!.trigger('click')
    expect(rows(w).at(-1)!.text()).toContain('TEST14')
    w.unmount()
  })
  it('keeps unrecognised remaining terms in an explicit unknown choice', async () => {
    const result = quotes(); result.data[0]!.remaining_maturity = '待披露'
    const { w } = await view(result)
    await filterButton(w, '债券剩余期限', '期限未提供 / 未识别').trigger('click')
    expect(rows(w)).toHaveLength(1); expect(rows(w)[0]!.text()).toContain('TEST00'); w.unmount()
  })
  it('filters bonds with remaining maturity over 10 years', async () => {
    const result = quotes(); result.data[0]!.remaining_maturity = '27年161天'; result.data[1]!.remaining_maturity = '18年136天'
    const { w } = await view(result)
    await filterButton(w, '债券剩余期限', '10年以上').trigger('click')
    expect(rows(w)).toHaveLength(2)
    expect(rows(w)[0]!.text()).toContain('TEST00')
    expect(rows(w)[1]!.text()).toContain('TEST01')
    w.unmount()
  })
  it('switches between DV01 and YTM headers, sorts before paging and resets to the first page', async () => {
    const result = quotes()
    result.data = result.data.map((row, i) => ({ ...row,
      client_buy_ytm: { ...row.client_buy_ytm, dv01_per_100: i === 14 ? null : `0.${i.toString().padStart(2, '0')}` } }))
    const { w } = await view(result)
    const header = w.findAll('.quotes-table th').find(th => th.text().startsWith('DV01'))!
    expect(header.get('small').text()).toBe('元 / 百元面额 / bp')
    const ytmHeader = w.findAll('.quotes-table th').find(th => th.text().startsWith('客户买入 YTM'))!
    const next = () => w.get('[aria-label="债券报价分页"]').findAll('button')[1]!
    expect(header.attributes('aria-sort')).toBe('none')
    await header.get('button').trigger('click')
    expect(header.attributes('aria-sort')).toBe('ascending')
    expect(rows(w)[0]!.text()).toContain('TEST00')
    await next().trigger('click')
    expect(rows(w).at(-1)!.text()).toContain('TEST14')
    await header.get('button').trigger('click')
    expect(header.attributes('aria-sort')).toBe('descending')
    expect(rows(w)[0]!.text()).toContain('TEST13')
    expect(w.get('[aria-label="债券报价分页"]').text()).toContain('第 1 页')
    await next().trigger('click')
    expect(rows(w).at(-1)!.text()).toContain('TEST14')
    await ytmHeader.get('button').trigger('click')
    expect(header.attributes('aria-sort')).toBe('none')
    expect(ytmHeader.attributes('aria-sort')).toBe('ascending')
    expect(rows(w)[0]!.text()).toContain('TEST00')
    w.unmount()
  })
})
