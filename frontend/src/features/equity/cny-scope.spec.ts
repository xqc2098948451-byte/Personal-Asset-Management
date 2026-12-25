import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'

describe('Owner CNY-only fund display', () => {
  it('excludes USD pool rows and counts only the displayed CNY scope', async () => {
    const pool = clone(wire.assets.pool)
    pool.data.members = [clone(pool.data.members.find(r => r.currency === 'CNY')!)]
    pool.data.members.push({ ...clone(pool.data.members[0]!), share_code: '000055', currency: 'USD' })
    pool.pagination.count = 2
    const w = mount(EquityView, { props: { transport: fixtureTransport({
      '/api/v1/equity/fund-pool/?bucket=sp500&limit=100&offset=0': pool,
    }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(w.text()).not.toContain('000055')
    expect(w.get('[aria-label="基金池筛选"]').text()).toContain('筛选结果 1 / 1 份额')
    w.unmount()
  })

  it('excludes known USD holdings while keeping CNY and unknown-code facts visible', async () => {
    const equity = clone(wire.assets.equity), base = clone(equity.data.holdings[0]!)
    equity.data.holdings = [
      { ...clone(base), asset_code: '017641', holding_id: 'cny' },
      { ...clone(base), asset_code: '017642', holding_id: 'usd' },
      { ...clone(base), asset_code: 'UNKNOWN-CODE', holding_id: 'unknown' },
    ]
    const w = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/': equity }) },
      global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    const table = w.get('.holding-list')
    expect(table.text()).toContain('017641')
    expect(table.text()).toContain('UNKNOWN-CODE')
    expect(table.text()).not.toContain('017642')
    expect(table.findAll('.holding-row')).toHaveLength(2)
    w.unmount()
  })
})
