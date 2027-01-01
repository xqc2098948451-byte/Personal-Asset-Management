import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import ManualControls from '../read/ManualControls.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

function account() {
  const result = clone(wire.assets.equity), base = result.data.holdings[0]!
  result.data.holdings = Array.from({ length: 25 }, (_, i) => ({ ...clone(base), holding_id: `held-${i}`,
    asset_code: `HELD-${i.toString().padStart(2, '0')}`,
    classification: i < 12 ? 'sp500' : i < 19 ? 'nasdaq100' : 'china_low_vol_dividend' }))
  return result
}
const options = (transport: ReturnType<typeof fixtureTransport>) => ({ props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } })
const rows = (w: ReturnType<typeof mount>) => w.findAll('.holding-list .holding-row')
const choices = (w: ReturnType<typeof mount>) => w.get('[aria-label="持仓基金类别筛选"]').findAll('button')
const choose = (w: ReturnType<typeof mount>, name: string) => choices(w).find(button => button.text() === name)!

describe('equity held-fund bucket filter and ten-row pagination', () => {
  it('keeps the bucket in the filter and exposes only the available row actions', async () => {
    const w = mount(EquityView, options(fixtureTransport())); await flushPromises()
    expect(choices(w).map(button => button.text())).toEqual(['全部类别', '标普500', '纳斯达克100', 'A股红利'])
    expect(choose(w, '全部类别').attributes('aria-pressed')).toBe('true')
    expect(w.get('.holding-identity').text()).not.toContain('S&P 500')
    expect(w.findAll('button').some(b => b.text() === '归档')).toBe(false)
    expect(w.get('.holding-row').findAll('button').map(b => b.text())).toEqual(['壹', '管理持仓'])
    await w.get('.ledger-seal').trigger('click')
    expect(w.get('.ledger-seal').attributes('aria-expanded')).toBe('true')
    expect(w.get('.ledger-detail').text()).toContain('净值日期')
    expect(w.text()).not.toContain('归档需要预览和确认')
    expect(w.get('.holding-list').text()).not.toContain('人工确认'); w.unmount()
  })
  it('searches all local pages and restores default sorting', async () => {
    const pool = clone(wire.assets.pool)
    const source = pool.data.members.find(row => row.target_index === 'sp500' && row.currency === 'CNY')!
    pool.data.members = Array.from({ length: 13 }, (_, index) => ({
      ...source, share_code: String(500000 + index), comprehensive_rate: '0.35',
    }))
    pool.pagination.count = pool.data.members.length
    const transport = fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=sp500&limit=100&offset=0': pool })
    const w = mount(EquityView, options(transport))
    await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    const before = transport.calls.length
    await w.get('.pool-options input').setValue('500012')
    await flushPromises()
    expect(w.findAll('.pool-table tbody tr')).toHaveLength(1)
    expect(w.get('.pool-table tbody').text()).toContain('500012')
    await w.get('.pool-options select').setValue('fee')
    await flushPromises()
    expect(w.get('.pool-table tbody').text()).toContain('500012')
    expect(transport.calls).toHaveLength(before)
    await w.get('.pool-options button:last-child').trigger('click')
    await flushPromises()
    expect(w.findAll('.pool-table tbody tr')).toHaveLength(10)
    expect(w.get('.pool-table tbody').text()).not.toContain('500012')
    w.unmount()
  })
  it('shows 10/10/5 rows and bounds the first/last pages', async () => {
    const w = mount(EquityView, options(fixtureTransport({ '/api/v1/equity/': account() }))); await flushPromises()
    expect(w.text()).toContain('筛选结果 25 只 · 市值小计')
    const paging = () => w.get('[aria-label="持仓基金分页"]')
    expect(rows(w)).toHaveLength(10)
    expect(paging().findAll('button')[0]!.attributes('disabled')).toBeDefined()
    await paging().findAll('button')[1]!.trigger('click'); expect(rows(w)).toHaveLength(10)
    expect(rows(w)[0]!.text()).toContain('HELD-10')
    await paging().findAll('button')[1]!.trigger('click'); expect(rows(w)).toHaveLength(5)
    expect(paging().text()).toContain('第 3 页')
    expect(paging().findAll('button')[1]!.attributes('disabled')).toBeDefined(); w.unmount()
  })
  it.each([['标普500', 10, 'HELD-00'], ['纳斯达克100', 7, 'HELD-12'], ['A股红利', 6, 'HELD-19']])('filters %s locally and resets the page', async (name, count, first) => {
    const transport = fixtureTransport({ '/api/v1/equity/': account() }), w = mount(EquityView, options(transport)); await flushPromises()
    const before = transport.calls.length
    await w.get('[aria-label="持仓基金分页"]').findAll('button')[1]!.trigger('click')
    await choose(w, name).trigger('click')
    expect(rows(w)).toHaveLength(count as number); expect(rows(w)[0]!.text()).toContain(first as string)
    if (name === '标普500') {
      expect(w.get('[aria-label="持仓基金分页"]').text()).toContain('第 1 页')
    } else {
      expect(w.find('[aria-label="持仓基金分页"]').exists()).toBe(false)
    }
    expect(choices(w).filter(button => button.attributes('aria-pressed') === 'true').map(button => button.text())).toEqual([name])
    expect(transport.calls).toHaveLength(before)
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(w.get('[aria-label="基金池指数范围"] button').attributes('aria-pressed')).toBe('true'); w.unmount()
  })
  it('preserves bucket and page on a fresh read and recovers when results shrink', async () => {
    const a = account(), transport = fixtureTransport({ '/api/v1/equity/': a }), w = mount(EquityView, options(transport)); await flushPromises()
    await choose(w, '标普500').trigger('click')
    await w.get('[aria-label="持仓基金分页"]').findAll('button')[1]!.trigger('click')
    w.getComponent(ManualControls).vm.$emit('saved', 'synthetic-confirmation'); await flushPromises()
    expect(w.get('[aria-label="持仓基金分页"]').text()).toContain('第 2 页')
    expect(rows(w)).toHaveLength(2)
    a.data.holdings = a.data.holdings.slice(0, 3)
    w.getComponent(ManualControls).vm.$emit('saved', 'synthetic-confirmation'); await flushPromises()
    expect(w.find('[aria-label="持仓基金分页"]').exists()).toBe(false)
    expect(rows(w)[0]!.text()).toContain('HELD-00')
    expect(rows(w)).toHaveLength(3); w.unmount()
  })
  it('distinguishes an empty bucket from an empty account', async () => {
    const w = mount(EquityView, options(fixtureTransport())); await flushPromises()
    await choose(w, '纳斯达克100').trigger('click')
    expect(w.text()).toContain('该基金类别暂无持仓')
    expect(rows(w)).toHaveLength(0); w.unmount()
  })
})
