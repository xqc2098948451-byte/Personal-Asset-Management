import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import GoldView from '../../views/GoldView.vue'
import { ApiError } from '../../api/client'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import { summaryFixture } from '../fund-fees/summary-fixtures'

function transportWithFees() {
  const base = fixtureTransport(), template = wire.assets.pool.data.members.find(row => row.currency === 'CNY')!
  const members = Array.from({ length: 57 }, (_, index) => ({ ...clone(template),
    share_code: String(500000 + index), target_index: 'sp500',
    purchase_status: index < 50 ? 'SUSPENDED' : 'LIMITED', limit_text: null,
  }))
  const rates: Record<string, string | null> = Object.fromEntries(members.map(row => [row.share_code, '1']))
  Object.assign(rates, { '500000': '10', '500001': '2', '500002': null,
    '500003': '0.66', '500004': '0.66', '500005': '0', '500056': '0.01' })
  const failed = new Set<string>()
  let active = 0, peak = 0
  return { calls: base.calls, failed, peak: () => peak, async request<T = unknown>(path: string, options?: unknown): Promise<T> {
    if (path.startsWith('/api/v1/equity/fund-pool/')) {
      base.calls.push({ path, options })
      const url = new URL(path, 'http://synthetic.invalid'), offset = Number(url.searchParams.get('offset')), limit = Number(url.searchParams.get('limit'))
      const selected = url.searchParams.get('bucket') === 'sp500' ? members
        : [{ ...members[0]!, share_code: '600000', target_index: 'nasdaq100' },
          { ...members[1]!, share_code: '600001', target_index: 'nasdaq100' }]
      const pool = clone(wire.assets.pool)
      pool.data.members = selected.slice(offset, offset + limit) as typeof pool.data.members
      pool.pagination = { limit, offset, count: selected.length }
      return pool as T
    }
    if (path.startsWith('/api/v1/fund-product-summary/')) {
      base.calls.push({ path, options }); active++; peak = Math.max(peak, active)
      try {
        await Promise.resolve()
        const code = new URL(path, 'http://synthetic.invalid').searchParams.get('code')!
        if (failed.has(code)) throw new ApiError(503, 'SOURCE_UNAVAILABLE')
        return { schema_version: 'fund-product-summary-v1', data: { code,
          summary: { ...summaryFixture(), code, comprehensive_rate: rates[code] ?? null }, issue: null } } as T
      } finally { active-- }
    }
    return base.request<T>(path, options)
  } }
}

const mountPool = (transport = transportWithFees()) => mount(EquityView, {
  props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } },
})
const activePool = (w: ReturnType<typeof mountPool>) => w.findAll('[data-fund-pool]').find(pool => (pool.element as HTMLElement).style.display !== 'none')!
const codes = (w: ReturnType<typeof mountPool>) => activePool(w).findAll('.pool-table tbody tr').map(row => row.get('th[scope="row"] small').text())
const feeReads = (transport: ReturnType<typeof transportWithFees>) => transport.calls.filter(call => call.path.startsWith('/api/v1/fund-product-summary/')).length
const sortHeader = (w: ReturnType<typeof mountPool>) => activePool(w).get('.pool-table th.pool-fee-column')
const toggleSort = (w: ReturnType<typeof mountPool>) => sortHeader(w).get('button').trigger('click')

describe('fund pool comprehensive annual fee sorting', () => {
  it('sorts the entire pool numerically before pagination, keeps ties stable and unknown fees last in both directions', async () => {
    const transport = transportWithFees(), w = mountPool(transport)
    await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(feeReads(transport)).toBe(57)
    expect(sortHeader(w).attributes('aria-sort')).toBe('none')
    expect(w.get('.pool-table tbody tr td.pool-fee-column').text()).toBe('10.00 %')
    expect(w.findAll('.pool-table tbody tr')[2]!.get('td.pool-fee-column').text()).toBe('—')
    expect(w.find('select[aria-label="基金池费率排序"]').exists()).toBe(false)
    expect(sortHeader(w).findAll('button')).toHaveLength(1)
    await toggleSort(w)
    await flushPromises()
    expect(sortHeader(w).attributes('aria-sort')).toBe('ascending')
    expect(codes(w).slice(0, 4)).toEqual(['500005', '500056', '500003', '500004'])
    expect(feeReads(transport)).toBe(57)
    expect(transport.peak()).toBeLessThanOrEqual(4)
    await w.get('[aria-label="基金池分页"]').findAll('button')[1]!.trigger('click')
    await toggleSort(w)
    await flushPromises()
    expect(sortHeader(w).attributes('aria-sort')).toBe('descending')
    expect(codes(w).slice(0, 2)).toEqual(['500000', '500001'])
    expect(w.get('[aria-label="基金池分页"]').text()).toContain('第 1 页')
    expect(feeReads(transport)).toBe(57)
    for (let index = 0; index < 5; index++) await w.get('[aria-label="基金池分页"]').findAll('button')[1]!.trigger('click')
    expect(codes(w).at(-1)).toBe('500002')
    await toggleSort(w)
    expect(codes(w).slice(0, 4)).toEqual(['500005', '500056', '500003', '500004'])
    w.unmount()
  })

  it('retains fee order while filtering without rereading fees and keeps sorting separate from clearing filters', async () => {
    const transport = transportWithFees(), w = mountPool(transport)
    await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    await toggleSort(w); await flushPromises()
    await w.get('select[aria-label="基金池申购状态"]').setValue('LIMITED')
    expect(codes(w)).toEqual(['500056', '500050', '500051', '500052', '500053', '500054', '500055'])
    expect(w.text()).toContain('筛选结果 7 / 57 份额')
    await w.findAll('button').find(button => button.text() === '清除筛选')!.trigger('click')
    expect(codes(w)[0]).toBe('500005')
    expect(feeReads(transport)).toBe(57)
    w.unmount()
  })

  it('keeps failed and unmeasured fees last and lets the user retry partial failures', async () => {
    const transport = transportWithFees(); transport.failed.add('500000')
    const w = mountPool(transport); await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(w.get('.pool-table tbody tr td.pool-fee-column').text()).toBe('—')
    expect(w.text()).toContain('部分费率读取失败；已有费率保留，缺失值为空。')
    await toggleSort(w); await toggleSort(w); await flushPromises()
    expect(codes(w)[0]).toBe('500001')
    expect(w.text()).toContain('部分费率读取失败')
    for (let index = 0; index < 5; index++) await w.get('[aria-label="基金池分页"]').findAll('button')[1]!.trigger('click')
    expect(codes(w).slice(-2)).toEqual(['500000', '500002'])
    transport.failed.clear()
    await w.get('button[aria-label="重新读取基金池费率"]').trigger('click'); await flushPromises()
    expect(codes(w)[0]).toBe('500000')
    expect(w.text()).not.toContain('部分费率读取失败')
    w.unmount()
  })

  it('loads a new index range without applying a previous index response to it', async () => {
    const transport = transportWithFees(), request = transport.request.bind(transport)
    let release: (() => void) | undefined
    const blocked = new Promise<void>(resolve => { release = resolve })
    const delayed = { ...transport, async request<T = unknown>(path: string, options?: unknown): Promise<T> {
      if (path.startsWith('/api/v1/fund-product-summary/?code=500')) await blocked
      return request<T>(path, options)
    } }
    const w = mountPool(delayed); await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    await toggleSort(w); await flushPromises()
    await w.get('[aria-label="基金池指数范围"] button:nth-of-type(2)').trigger('click'); await flushPromises()
    expect(codes(w)).toEqual(['600000', '600001'])
    release!(); await flushPromises()
    expect(codes(w)).toEqual(['600000', '600001'])
    expect(w.text()).toContain('筛选结果 2 / 2 份额')
    w.unmount()
  })

  it('preserves sorted cached results when returning to an index before the other index fees finish', async () => {
    const transport = transportWithFees(), request = transport.request.bind(transport)
    let release: (() => void) | undefined
    const blocked = new Promise<void>(resolve => { release = resolve })
    const delayed = { ...transport, async request<T = unknown>(path: string, options?: unknown): Promise<T> {
      if (path.startsWith('/api/v1/fund-product-summary/?code=600')) await blocked
      return request<T>(path, options)
    } }
    const w = mountPool(delayed); await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    await toggleSort(w); await flushPromises()
    expect(codes(w)[0]).toBe('500005')
    await w.get('[aria-label="基金池指数范围"] button:nth-of-type(2)').trigger('click'); await flushPromises()
    await w.get('[aria-label="基金池指数范围"] button:nth-of-type(1)').trigger('click'); await flushPromises()
    expect(codes(w)[0]).toBe('500005')
    release!(); await flushPromises()
    expect(codes(w)[0]).toBe('500005')
    expect(sortHeader(w).attributes('aria-sort')).toBe('ascending')
    w.unmount()
  })

  it('keeps at most four fee requests in flight across rapid index changes without repeating in-progress reads', async () => {
    const transport = transportWithFees(), request = transport.request.bind(transport), reads: string[] = []
    let release: (() => void) | undefined, active = 0, peak = 0
    const blocked = new Promise<void>(resolve => { release = resolve })
    const delayed = { ...transport, async request<T = unknown>(path: string, options?: unknown): Promise<T> {
      if (!path.startsWith('/api/v1/fund-product-summary/')) return request<T>(path, options)
      reads.push(path); active++; peak = Math.max(peak, active)
      try { await blocked; return await request<T>(path, options) }
      finally { active-- }
    } }
    const w = mountPool(delayed); await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    try {
      await toggleSort(w); await flushPromises()
      await w.get('[aria-label="基金池指数范围"] button:nth-of-type(2)').trigger('click'); await flushPromises()
      await w.get('[aria-label="基金池指数范围"] button:nth-of-type(1)').trigger('click'); await flushPromises()
      release!(); await flushPromises()
      expect(peak).toBeLessThanOrEqual(4)
      const indexReads = reads.filter(path => path.includes('code=500')).length
      expect(indexReads).toBe(57)
      expect(codes(w)[0]).toBe('500005')
    } finally { release!(); w.unmount() }
  })

  it('stops the remaining fee reads on authentication failure and releases its queue for retry', async () => {
    const transport = transportWithFees(), request = transport.request.bind(transport)
    let authenticated = false, reads = 0
    const guarded = { ...transport, async request<T = unknown>(path: string, options?: unknown): Promise<T> {
      if (path.startsWith('/api/v1/fund-product-summary/')) {
        reads++
        if (!authenticated) throw new ApiError(403, 'AUTH_REQUIRED')
      }
      return request<T>(path, options)
    } }
    const w = mountPool(guarded); await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    await toggleSort(w); await flushPromises()
    expect(w.text()).toContain('登录已失效或没有访问权限')
    expect(reads).toBeLessThanOrEqual(4)
    authenticated = true
    await w.get('button[aria-label="重新读取基金池费率"]').trigger('click'); await flushPromises()
    expect(codes(w)[0]).toBe('500005')
    expect(w.text()).not.toContain('登录已失效或没有访问权限')
    w.unmount()
  })

  it('stops queued automatic fee reads when the fund pool leaves the page', async () => {
    const transport = transportWithFees(), request = transport.request.bind(transport)
    let release: (() => void) | undefined, reads = 0
    const blocked = new Promise<void>(resolve => { release = resolve })
    const delayed = { ...transport, async request<T = unknown>(path: string, options?: unknown): Promise<T> {
      if (path.startsWith('/api/v1/fund-product-summary/')) { reads++; await blocked }
      return request<T>(path, options)
    } }
    const w = mountPool(delayed); await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(reads).toBe(4)
    w.unmount(); release!(); await flushPromises()
    expect(reads).toBe(4)
  })

  it.each([EquityView, GoldView])('keeps fee details out of holdings', async view => {
    const w = mount(view, { props: { transport: transportWithFees() },
      global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    expect(w.get('.holding-list').text()).not.toContain('费率')
    expect(w.get('.holding-list').findAll('button').some(button => button.text() === '管理持仓')).toBe(true)
    expect(w.get('.holding-list').findAll('button').some(button => button.text().includes('费率'))).toBe(false)
    w.unmount()
  })
})
