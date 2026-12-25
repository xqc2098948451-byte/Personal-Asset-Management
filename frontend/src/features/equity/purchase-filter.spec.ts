import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

function transportWithPool(changeSecondSnapshot = false, serverPageSize?: number) {
  const base = fixtureTransport(), template = wire.assets.pool.data.members.find(row => row.currency === 'CNY')!
  const members = Array.from({ length: 57 }, (_, index) => ({ ...clone(template),
    share_code: String(500000 + index), target_index: 'sp500',
    purchase_status: index < 50 || index === 52 ? 'SUSPENDED' : index === 53 ? 'UNKNOWN' : index === 54 ? null : index === 55 ? 'UNRECOGNIZED' : 'LIMITED',
    limit_text: index === 50 ? '100' : index === 51 ? '500' : null,
  }))
  return { calls: base.calls, async request<T = unknown>(path: string, options?: unknown): Promise<T> {
    if (!path.startsWith('/api/v1/equity/fund-pool/')) return base.request<T>(path, options)
    base.calls.push({ path, options })
    const url = new URL(path, 'http://synthetic.invalid'), offset = Number(url.searchParams.get('offset'))
    const limit = serverPageSize ?? Number(url.searchParams.get('limit')), pool = clone(wire.assets.pool)
    const selected = url.searchParams.get('bucket') === 'sp500' ? members : []
    pool.data.members = selected.slice(offset, offset + limit) as typeof pool.data.members
    pool.pagination = { limit, offset, count: selected.length }
    if (changeSecondSnapshot && offset > 0) pool.data.snapshot_version = 'changed-mid-read'
    return pool as T
  } }
}

const mountPool = (transport = transportWithPool()) => mount(EquityView, {
  props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } },
})

describe('fund pool purchase status filter', () => {
  it('filters across every API page and resets display pagination without more reads', async () => {
    const transport = transportWithPool(false, 50), w = mountPool(transport)
    await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(w.findAll('.pool-table tbody tr')).toHaveLength(10)
    expect(w.find('select[aria-label="基金池限额信息"]').exists()).toBe(false)
    await w.get('[aria-label="基金池分页"]').findAll('button')[1]!.trigger('click')
    await flushPromises()
    expect(w.findAll('.pool-table tbody tr')).toHaveLength(10)
    const reads = transport.calls.length
    await w.get('select[aria-label="基金池申购状态"]').setValue('LIMITED')
    const rows = w.findAll('.pool-table tbody tr')
    expect(rows.map(row => row.get('th[scope="row"] small').text())).toEqual(['500050', '500051', '500056'])
    expect(rows[0]!.get('.purchase-column').text()).toContain('100')
    expect(rows[2]!.get('.purchase-column').text()).toContain('限额未提供')
    expect(w.text()).toContain('筛选结果 3 / 57 份额')
    expect(w.text()).toContain('第 1 页')
    expect(transport.calls).toHaveLength(reads)
    await w.get('select[aria-label="基金池申购状态"]').setValue('UNKNOWN')
    expect(w.findAll('.pool-table tbody tr')).toHaveLength(3)
    await w.findAll('button').find(button => button.text() === '清除筛选')!.trigger('click')
    expect(w.findAll('.pool-table tbody tr')).toHaveLength(10)
    expect((w.get('select[aria-label="基金池申购状态"]').element as HTMLSelectElement).value).toBe('ALL')
    w.unmount()
  })

  it('distinguishes no filter match from an empty source and preserves source coverage', async () => {
    const w = mountPool()
    await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    await w.get('select[aria-label="基金池申购状态"]').setValue('OPEN')
    expect(w.text()).toContain('当前筛选条件下暂无份额')
    expect(w.text()).toContain('筛选结果 0 / 57 份额')
    expect(w.text()).not.toContain('当前范围暂无可展示份额')
    expect(w.text()).not.toContain('官方直销资格')
    await w.get('[aria-label="基金池指数范围"] button:nth-of-type(2)').trigger('click')
    await flushPromises()
    expect(w.text()).toContain('当前范围暂无可展示份额')
    w.unmount()
  })

  it('rejects mixed source snapshots instead of filtering a partial merged pool', async () => {
    const w = mountPool(transportWithPool(true, 50))
    await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(w.find('.pool-table').exists()).toBe(false)
    expect(w.text()).toContain('数据批次或策略不一致')
    expect(w.find('[aria-label="基金持仓明细"]').exists()).toBe(true)
    w.unmount()
  })

  it('bounds API reads when the server supplies unexpectedly small pages', async () => {
    const transport = transportWithPool(false, 1), w = mountPool(transport)
    await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(transport.calls.filter(call => call.path.startsWith('/api/v1/equity/fund-pool/')).length).toBeLessThanOrEqual(20)
    expect(w.find('.pool-table').exists()).toBe(false)
    expect(w.find('[role="alert"]').exists()).toBe(true)
    w.unmount()
  })
})
