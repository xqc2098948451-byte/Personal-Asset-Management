import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { researchBody, returnsBody } from '../../../tests/fixtures/dividend'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import sample from '../../../../backend/tests/fixtures/gold-fund-pool-v1.json'
import DividendResearch from '../equity/DividendResearch.vue'
import UsFundPool from '../equity/UsFundPool.vue'
import { decodeDividendReturns } from '../equity/dividend-returns'
import { poolMember } from '../equity/contracts'
import GoldFundPool from '../gold/GoldFundPool.vue'
import { decodeGoldPool } from '../gold/pool'
import PurchaseFilters from './PurchaseFilters.vue'
import { presentation } from './purchase-monitor'
import { matchesPurchase } from '../equity/pool'

const channel = '[aria-label="基金池申购渠道"]'
const status = '[aria-label="基金池申购状态"]'
const demand = '省流量按需（未持仓不日更）'
const open = { operation: 'PURCHASE', channel: 'OTHER', customer: 'PERSONAL', effect: 'OPEN', limit: null,
  effective_date: '2026-12-01', end_date: null, inclusive: null, document_id: '1',
  aggregation: null, published_on: '2026-12-01' }
const notice = (code: string) => ({ code, check_status: 'CHECKED', checked_at: null, reason: null,
  events: [{ ...open, effect: 'SUSPENDED', channel: 'MANAGER_OWN_DIRECT' }, open] })
function transportFor(pool: unknown, code: string) {
  return { async request<T>(path: string) {
    if (path.includes('purchase-monitor')) return { schema_version: 'purchase-monitor-v1', data: { shares: [notice(code)] } } as T
    if (path.includes('dividend-returns')) return returnsBody('COMMON_TOTAL_RETURN') as T
    return pool as T
  } }
}

it('keeps status-only filters functional and ignores unverified channel notices', async () => {
  const w = mount(PurchaseFilters, { props: { status: 'OPEN' } })
  expect(w.find(channel).exists()).toBe(false)
  await w.get('button').trigger('click')
  expect(w.emitted('update:status')).toEqual([['ALL']])
  expect(w.emitted('update:channel')).toBeUndefined()
  w.unmount()
  const stale = presentation({ ...notice('000001'), check_status: 'CHECK_STALE' })
  expect(matchesPurchase(stale, 'UNKNOWN')).toBe(true)
  expect(matchesPurchase(stale, 'ALL', 'DIRECT_SUSPENDED')).toBe(false)
  expect(matchesPurchase(stale, 'ALL', 'SPLIT')).toBe(false)
})

it('decodes optional metadata, rejects invalid modes and supports legacy gold rows', () => {
  const raw = structuredClone(sample)
  for (const row of raw.rows) {
    for (const key of ['nav_collection_mode', 'nav_status', 'nav_reason']) Reflect.deleteProperty(row, key)
  }
  expect(decodeGoldPool(raw).rows[0]?.nav_collection_mode).toBeNull()
  Object.assign(raw.rows[0]!, { nav_collection_mode: 'OTHER' })
  expect(() => decodeGoldPool(raw)).toThrow()
  const returns = returnsBody()
  Object.assign(returns.rows[0]!, { nav_collection_mode: 'ON_DEMAND' })
  expect(decodeDividendReturns(returns).rows[0]?.nav_collection_mode).toBe('ON_DEMAND')
  expect(() => poolMember({ ...wire.assets.pool.data.members[0], nav_status: 'INVALID' })).toThrow()
})

it('shows distinct dividend NAV states and returns to page one after channel filtering', async () => {
  const data = researchBody()
  const shares = data.records[0]!.shares
  Object.assign(shares[1]!.live_nav, { reason: 'ON_DEMAND_NOT_HELD' })
  Object.assign(shares[2]!, { nav_collection_mode: 'SCHEDULED' })
  Object.assign(shares[3]!.live_nav, { status: 'CONFLICT', unit_nav: '9.9876' })
  const w = mount(DividendResearch, { props: { transport: transportFor(data, '000002') } })
  await flushPromises()
  expect(w.text()).toContain(demand)
  expect(w.text()).toContain('应采待取得')
  expect(w.text()).toContain('净值存在冲突')
  expect(w.text()).not.toContain('9.9876')
  await w.findAll('button').find(b => b.text() === '下一页')!.trigger('click')
  expect(w.text()).toContain('第 2 页')
  await w.get(channel).setValue('DIRECT_SUSPENDED')
  await w.get(status).setValue('OPEN')
  expect(w.findAll('tbody tr')).toHaveLength(1)
  expect(w.get('tbody').text()).toContain(demand)
  expect(w.get('tbody').text()).toMatch(/直销.*暂停申购.*代销.*正常申购/)
  await w.findAll('button').find(b => b.text() === '清除筛选')!.trigger('click')
  expect(w.findAll('tbody tr')).toHaveLength(10)
  w.unmount()
})

it('renders gold channel notices and skipped NAV in compact cards', async () => {
  vi.stubGlobal('matchMedia', () => ({ matches: true, addEventListener() {}, removeEventListener() {} }))
  try {
    const raw = structuredClone(sample)
    const row = raw.rows[0]!
    Object.assign(row, { nav: null, nav_status: 'MISSING', nav_collection_mode: 'ON_DEMAND', nav_reason: null })
    const w = mount(GoldFundPool, { props: { transport: transportFor(raw, row.code) } })
    await flushPromises()
    await w.get(channel).setValue('SPLIT')
    expect(w.findAll('.asset-list-card')).toHaveLength(1)
    expect(w.get('.asset-list-detail').text()).toContain(demand)
    expect(w.text()).toMatch(/直销.*暂停申购.*代销.*正常申购/)
    w.unmount()
  } finally { vi.unstubAllGlobals() }
})

it('filters US candidates by channel and displays nested on-demand NAV metadata', async () => {
  const pool = clone(wire.assets.pool)
  pool.data.members = pool.data.members.filter(row => row.currency === 'CNY' && row.target_index === 'sp500')
  pool.pagination.count = pool.data.members.length
  for (const row of pool.data.members) Object.assign(row, { channels: null, comprehensive_rate: null })
  Object.assign(pool.data.members[0]!, {
    channels: { direct: { status: 'SUSPENDED' }, agent: { status: 'OPEN' } },
    candidate_nav: { status: 'MISSING', nav_collection_mode: 'ON_DEMAND', value: null, unit: 'NAV_PER_FUND_UNIT',
      currency: 'CNY', as_of_date: null, fetched_at: null, observation_id: null, source_refs: [], used_in_current_run: false },
  })
  const transport = fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=sp500&limit=100&offset=0': pool })
  const w = mount(UsFundPool, { props: { transport, bucket: 'sp500', active: true, selected: true,
    kind: 'quarter', purchaseStatus: 'OPEN', readFees: vi.fn() } })
  await flushPromises()
  for (const filter of ['DIRECT_SUSPENDED', 'SPLIT']) {
    await w.get(channel).setValue(filter)
    expect(w.findAll('tbody tr')).toHaveLength(1)
    expect(w.get('tbody').text()).toContain(demand)
  }
  w.unmount()
})
