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
  return { schema_version: 'daily-market-references-v1', data: { evaluated_at: '2026-11-04T10:00:00Z', items:
    ['SP500', 'NASDAQ100', 'SGE_AU9999', 'LBMA_GOLD_PM'].map((key, i) => ({ key,
      name: ['标普500', '纳斯达克100', '国内黄金 Au99.99', '国际黄金 LBMA PM'][i],
      group: i < 2 ? 'equity' : 'gold', unit: i < 2 ? 'POINTS' : i === 2 ? 'CNY_PER_GRAM' : 'USD_PER_TROY_OUNCE',
      source: i < 2 ? 'FRED' : i === 2 ? '上海黄金交易所' : 'LBMA Gold Price PM',
      source_url: i < 2 ? `https://fred.stlouisfed.org/series/${key}` : i === 2 ? 'https://www.sge.com.cn/sjzx/quotation_daily_new' : 'https://www.lbma.org.uk/prices-and-data/lbma-precious-metal-prices',
      status: i === 3 ? 'AWAITING_ACCESS' : 'AVAILABLE', issue: i === 3 ? 'LBMA_AUTHORIZED_ACCESS_REQUIRED' : null,
      close: i === 3 ? null : i === 2 ? '840.01' : '7541.40', change: i === 3 ? null : '-38.67',
      change_percent: i === 3 ? null : '-0.510153600165', business_date: i === 3 ? null : '2026-11-03',
      captured_at: i === 3 ? null : '2026-11-04T10:00:00Z', request_count: i === 3 ? 0 : 1 })) } }
}

afterEach(() => { api.state.authenticated = null; vi.useRealTimers() })

it('shows exact closes with two decimals, date and source without a valuation run', async () => {
  const request = vi.fn(async (_path: string) => references())
  const wrapper = mount(MarketReferenceCards, { props: { group: 'equity', transport: reader(request) } })
  await flushPromises()
  for (const text of ['标普500', '纳斯达克100', '7541.40', '-0.51%', '2026-11-03', 'FRED', '点']) expect(wrapper.text()).toContain(text)
  expect(wrapper.findAll('[data-reference-key]').length).toBe(2)
  expect(request).toHaveBeenCalledWith('/api/v1/market-references/')
  wrapper.unmount()
})

it('shows SGE and explicit LBMA pending with no made-up date or price', async () => {
  const wrapper = mount(MarketReferenceCards, { props: { group: 'gold', transport: reader(async () => references()) } })
  await flushPromises()
  expect(wrapper.text()).toContain('840.01')
  expect(wrapper.text()).toContain('元/克')
  const lbma = wrapper.get('[data-reference-key="LBMA_GOLD_PM"]')
  expect(lbma.text()).toContain('待接入')
  expect(lbma.text()).not.toContain('2026-11-03')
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
  expect(wrapper.text()).toContain('保留上次行情')
  expect(wrapper.text()).toContain('2026-11-03')
  await vi.advanceTimersByTimeAsync(60_000); await flushPromises()
  expect(request).toHaveBeenCalledTimes(2)
  expect(request.mock.calls.every(call => call.length === 1)).toBe(true)
  wrapper.unmount()
})

it('rejects mismatched identity, units, missing feeds and fabricated LBMA values', () => {
  const bad = references(); bad.data.items[0]!.unit = 'USD_PER_TROY_OUNCE'
  expect(() => decodeReferences(bad)).toThrow()
  const lbma = references(); lbma.data.items[3]!.close = '10'
  expect(() => decodeReferences(lbma)).toThrow()
  const missing = references(); missing.data.items.pop()
  expect(() => decodeReferences(missing)).toThrow()
})
