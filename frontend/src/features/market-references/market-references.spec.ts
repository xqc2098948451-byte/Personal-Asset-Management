import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import MarketReferenceCards from '../../components/MarketReferenceCards.vue'
import EquityView from '../../views/EquityView.vue'
import GoldView from '../../views/GoldView.vue'
import { ApiError, api } from '../../api/client'
import { decodeReferences } from './contracts'
import type { ReadTransport } from '../read/resource'

const reader = (load: (path: string) => Promise<unknown>): ReadTransport => ({
  async request<T = unknown>(path: string): Promise<T> { return await load(path) as T },
})

export function references() {
  return { schema_version: 'daily-market-references-v2', data: { evaluated_at: '2026-11-04T10:00:00Z', items:
    ['SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD'].map((key, i) => ({ key,
      name: ['标普500', '纳斯达克100', '国内黄金 Au99.99', '国际黄金 CFD参考'][i],
      group: i < 2 ? 'equity' : 'gold', unit: i < 2 ? 'POINTS' : i === 2 ? 'CNY_PER_GRAM' : 'USD_PER_TROY_OUNCE',
      source: i < 2 ? '东方财富' : i === 2 ? '上海黄金交易所' : '新浪财经 CFD参考',
      source_url: i < 2 ? `https://quote.eastmoney.com/gb/zs${i === 0 ? 'SPX' : 'NDX100'}.html` : i === 2 ? 'https://www.sge.com.cn/sjzx/quotation_daily_new' : 'https://finance.sina.com.cn/futures/quotes/XAU.shtml',
      status: 'AVAILABLE', issue: null as string | null,
      close: i === 2 ? '840.01' : '7541.40', change: '-38.67',
      change_percent: '-0.510153600165', business_date: '2026-11-03',
      captured_at: '2026-11-04T10:00:00Z', request_count: 1 })) } }
}

afterEach(() => { api.state.authenticated = null; vi.useRealTimers() })

it('shows exact closes with two decimals, date and source without a valuation run', async () => {
  const body = references()
  body.data.items[1]!.change_percent = '0.235'
  const request = vi.fn(async (_path: string) => body)
  const wrapper = mount(MarketReferenceCards, { props: { group: 'equity', transport: reader(request) } })
  await flushPromises()
  for (const text of ['标普500', '纳斯达克100', '7541.40', '-0.51%', '2026-11-03', '东方财富', '点']) expect(wrapper.text()).toContain(text)
  expect(wrapper.get('summary .reference-change.negative').text()).toBe('-0.51%')
  expect(wrapper.get('summary .reference-change.positive').text()).toBe('+0.24%')
  expect(wrapper.get('.reference-detail').text()).toContain('最近抓取')
  expect(wrapper.findAll('summary time').map(time => time.attributes('datetime'))).toEqual(['2026-11-03', '2026-11-03'])
  expect(request).toHaveBeenCalledWith('/api/v1/market-references/')
  wrapper.unmount()
})

it('shows SGE and explicit CFD reference with its real date and price', async () => {
  const wrapper = mount(MarketReferenceCards, { props: { group: 'gold', transport: reader(async () => references()) } })
  await flushPromises()
  expect(wrapper.text()).toContain('840.01')
  expect(wrapper.text()).toContain('元/克')
  const lbma = wrapper.get('[data-reference-key="XAU_CFD"]')
  expect(lbma.text()).toContain('CFD')
  expect(wrapper.findAll('summary time').map(time => time.attributes('datetime'))).toEqual(['2026-11-03', '2026-11-03'])
  expect(lbma.text()).not.toContain('840.01')
  wrapper.unmount()
})

it.each([EquityView, GoldView])('market cards survive missing asset valuation', async View => {
  const request = vi.fn(async (path: string) => { if (path === '/api/v1/market-references/') return references(); throw new ApiError(503, 'CURRENT_ASSESSMENT_UNAVAILABLE') })
  const wrapper = mount(View, { props: { transport: reader(request) }, global: { stubs: { ManualControls: true } } })
  await flushPromises()
  expect(wrapper.findComponent(MarketReferenceCards).exists()).toBe(true)
  expect(wrapper.text()).toContain(View === EquityView ? '标普500' : '国内黄金 Au99.99')
  wrapper.unmount()
})

it('preserves old close and date on a source issue and refreshes by GET only', async () => {
  vi.useFakeTimers()
  const body = references(); body.data.items[0]!.status = 'STALE'; body.data.items[0]!.issue = 'REFERENCE_PARSE_FAILED'
  const request = vi.fn(async (_path: string) => body)
  const wrapper = mount(MarketReferenceCards, { props: { group: 'equity', transport: reader(request) } })
  await flushPromises()
  const summary = wrapper.get('[data-reference-key="SP500"] summary')
  expect(summary.text()).toContain('保留上次行情')
  expect(summary.get('time').text()).toBe('2026-11-03')
  await vi.advanceTimersByTimeAsync(60_000); await flushPromises()
  expect(request).toHaveBeenCalledTimes(2)
  expect(request.mock.calls.every(call => call.length === 1)).toBe(true)
  wrapper.unmount()
})

it('rejects mismatched identity, units, missing feeds and fabricated LBMA values', () => {
  const bad = references(); bad.data.items[0]!.unit = 'USD_PER_TROY_OUNCE'
  expect(() => decodeReferences(bad)).toThrow()
  const lbma = references(); lbma.data.items[3]!.source_url = 'https://www.lbma.org.uk/'
  expect(() => decodeReferences(lbma)).toThrow()
  const missing = references(); missing.data.items.pop()
  expect(() => decodeReferences(missing)).toThrow()
})

export function intradayReferences() {
  const old = references()
  return { schema_version: 'intraday-market-references-v1', data: { evaluated_at: '2026-11-06T02:47:31Z',
    items: old.data.items.map((row, i) => ({ key: row.key, name: row.name, group: row.group,
      unit: row.unit, source: row.source, source_url: i === 2 ? 'https://www.sge.com.cn/sjzx/yshqbg' : row.source_url,
      status: 'AVAILABLE', issue: null, price: '4060.82', change: i === 2 ? null : '-27.98',
      change_percent: i === 2 ? null : '-0.68431', source_at: i === 2 ? null : i < 2 ? '2026-11-05T21:00:00Z' : '2026-11-06T02:47:00Z',
      source_date: i < 2 ? '2026-11-05' : '2026-11-06', captured_at: '2026-11-06T02:47:31Z', precision: i === 2 ? 'DAY' : 'SECOND',
      delayed: i === 2, quote_kind: 'INTRADAY', market_state: 'OPEN', request_count: 15 })) } }
}

it('keeps the New York quote date when Shanghai has crossed midnight and capture is later', async () => {
  const wrapper = mount(MarketReferenceCards, { props: { group: 'equity', transport: reader(async () => intradayReferences()) } })
  await flushPromises()
  for (const card of wrapper.findAll('details')) {
    expect(card.attributes('open')).toBeUndefined()
    expect(card.get('summary time').text()).toBe('2026-11-05')
    expect(card.get('summary').text()).not.toContain('2026-11-06')
  }
  wrapper.unmount()
})

it('leaves the date unavailable in a folded card when the source has no quote', async () => {
  const body = intradayReferences()
  Object.assign(body.data.items[2]!, { price: null, status: 'MISSING', source_date: null, captured_at: null })
  const wrapper = mount(MarketReferenceCards, { props: { group: 'gold', transport: reader(async () => body) } })
  await flushPromises()
  const summary = wrapper.get('[data-reference-key="SGE_AU9999"] summary')
  expect(summary.text()).toContain('行情日期 未提供')
  expect(summary.find('time').exists()).toBe(false)
  wrapper.unmount()
})

it('shows intraday prices and distinguishes source time from date-only delayed SGE checks', async () => {
  const wrapper = mount(MarketReferenceCards, { props: { group: 'gold', transport: reader(async () => intradayReferences()) } })
  await flushPromises()
  expect(wrapper.text()).toContain('交易时段每30分钟更新')
  expect(wrapper.text()).toContain('4060.82')
  const sge = wrapper.get('[data-reference-key="SGE_AU9999"]')
  expect(wrapper.findAll('summary time').map(time => time.text())).toEqual(['2026-11-06', '2026-11-06'])
  expect(sge.text()).toContain('延时行情')
  expect(sge.text()).toContain('未提供具体时分')
  expect(sge.text()).toContain('最近抓取')
  expect(sge.text()).not.toContain('涨跌')
  expect(sge.find('summary .reference-change').exists()).toBe(false)
  expect(wrapper.get('[data-reference-key="XAU_CFD"]').text()).toContain('行情时间')
  wrapper.unmount()
})

it('rejects invented timestamp precision and excess intraday requests', () => {
  const bad = intradayReferences(); bad.data.items[2]!.source_at = '2026-11-06T02:47:00Z'
  expect(() => decodeReferences(bad)).toThrow()
  const count = intradayReferences(); count.data.items[0]!.request_count = 49
  expect(() => decodeReferences(count)).toThrow()
})

it('accepts only the matching Sina page for each formal index quote', () => {
  const body = intradayReferences()
  body.data.items[0]!.source_url = 'https://stock.finance.sina.com.cn/usstock/quotes/.INX.html'
  body.data.items[1]!.source_url = 'https://stock.finance.sina.com.cn/usstock/quotes/.NDX.html'
  expect(decodeReferences(body).items.slice(0, 2).map(item => item.key)).toEqual(['SP500', 'NASDAQ100'])
  body.data.items[0]!.source_url = body.data.items[1]!.source_url
  expect(() => decodeReferences(body)).toThrow()
})
