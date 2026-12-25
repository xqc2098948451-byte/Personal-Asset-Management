import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import EquityView from '../../views/EquityView.vue'
import { clone, fixtureTransport, wire } from '../../../tests/fixtures/read'
import comparisons from '../../../tests/fixtures/fund-returns-accepted-response.json' with { type: 'json' }

const mountPage = () => mount(EquityView, { props: { transport: fixtureTransport() },
  global: { stubs: { ManualConfirmationDrawer: true } } })

describe('unified fund pool', () => {
  it('uses inline rates including null and requests only missing legacy fields', async () => {
    const pool = clone(wire.assets.pool)
    pool.data.members = pool.data.members.filter(row => row.target_index === 'sp500' && row.currency === 'CNY').slice(0, 3)
    Object.assign(pool.data.members[0]!, { comprehensive_rate: '0.45' })
    Object.assign(pool.data.members[1]!, { comprehensive_rate: null })
    pool.pagination.count = 3
    const transport = fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=sp500&limit=100&offset=0': pool })
    const view = mount(EquityView, { props: { transport } })
    await flushPromises()
    await view.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(view.findAll('.pool-table tbody td.pool-fee-column').slice(0, 2).map(cell => cell.text())).toEqual(['0.45 %', '—'])
    expect(transport.calls.filter(call => call.path.startsWith('/api/v1/fund-product-summary/')).map(call => call.path))
      .toEqual([`/api/v1/fund-product-summary/?code=${pool.data.members[2]!.share_code}`])
    view.unmount()
  })
  it('shows unknown when the current official metadata has no manager', async () => {
    const pool = clone(wire.assets.pool)
    pool.data.members = pool.data.members.filter(row => row.target_index === 'sp500' && row.currency === 'CNY').slice(0,1)
    ;(pool.data.members[0] as unknown as Record<string,unknown>).manager_name = null
    ;(pool.data.members[0] as unknown as Record<string,unknown>).share_name = '当前官方基金名称'
    pool.pagination.count = 1
    const view = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=sp500&limit=100&offset=0': pool }) } })
    await flushPromises()
    await view.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(view.get('.pool-table tbody tr td').text()).toBe('未提供')
    expect(view.get('.pool-table tbody tr th').text()).toContain('当前官方基金名称')
    view.unmount()
  })
  it('shows only five US columns and one shared latest-period filter bar', async () => {
    const returns = comparisons.find(response => response.data.index === 'SP500' && response.data.period === '2026Q3')
    const view = mount(EquityView, { props: { transport: fixtureTransport({
      '/api/v1/equity/fund-returns/?index=SP500&kind=quarter': returns,
    }) }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    await view.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(view.get('.pool-table thead').findAll('th').map(node => node.text().replace(/[↕↑↓]/g, '').trim()))
      .toEqual(['基金代码 / 基金名称', '管理公司', '综合费率（年化）', '收益偏差百分点', '当前申购状态 / 限额'])
    expect(view.get('tbody td.pool-return-column.negative').text()).toMatch(/^-/)
    expect(view.findAll('[aria-label="基金池筛选"]')).toHaveLength(1)
    expect(view.get('[aria-label="基金池偏差数据"]').findAll('option').map(node => node.text()))
      .toEqual(['最近完整季度', '最近完整年度'])
    expect(view.find('[aria-label="收益对比报告期"]').exists()).toBe(false)
    for (const text of ['官方直销资格', '业务可购状态', '当前可申购证据']) expect(view.text()).not.toContain(text)
    view.unmount()
  })

  it('places the dividend direction in the same pool instead of a second research section', async () => {
    const view = mountPage()
    await flushPromises()
    await view.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(view.get('[aria-label="基金池指数范围"]').findAll('button').map(button => button.text()))
      .toEqual(['标普500', '纳斯达克100', 'A股红利'])
    expect(view.findAll('h2').map(node => node.text())).not.toContain('A 股红利指数候选')
    view.unmount()
  })

  it('displays parallel direct and agent lines when channels differ and matches either on filter', async () => {
    const pool = clone(wire.assets.pool)
    pool.data.members = pool.data.members.filter(row => row.target_index === 'sp500' && row.currency === 'CNY').slice(0, 2)
    Object.assign(pool.data.members[0]!, {
      purchase_status: 'SUSPENDED',
      channels: {
        direct: { status: 'SUSPENDED', limit_text: null, limit_unit: null, channel: 'MANAGER_OWN_DIRECT',
          scope: 'SUBSCRIPTION_AND_DCA', threshold_inclusive: null, aggregation_codes: [pool.data.members[0]!.share_code],
          effective_date: '2026-12-18', source_date: '2026-12-18', reason: null, notes: {} },
        agent: { status: 'LIMITED', limit_text: '1', limit_unit: 'CURRENCY_AMOUNT', channel: 'OTHER',
          scope: 'DAILY_SINGLE_ACCOUNT_AGGREGATE', threshold_inclusive: true, aggregation_codes: [pool.data.members[0]!.share_code],
          effective_date: '2026-12-18', source_date: '2026-12-18', reason: null, notes: {} },
      },
    })
    Object.assign(pool.data.members[1]!, {
      purchase_status: 'SUSPENDED',
      channels: {
        direct: { status: 'SUSPENDED', limit_text: null, limit_unit: null, channel: 'ALL_CHANNELS',
          scope: 'SUBSCRIPTION_AND_DCA', threshold_inclusive: null, aggregation_codes: [pool.data.members[1]!.share_code],
          effective_date: '2026-10-18', source_date: '2026-10-18', reason: null, notes: {} },
        agent: { status: 'SUSPENDED', limit_text: null, limit_unit: null, channel: 'ALL_CHANNELS',
          scope: 'SUBSCRIPTION_AND_DCA', threshold_inclusive: null, aggregation_codes: [pool.data.members[1]!.share_code],
          effective_date: '2026-10-18', source_date: '2026-10-18', reason: null, notes: {} },
      },
    })
    pool.pagination.count = 2
    const view = mount(EquityView, { props: { transport: fixtureTransport({ '/api/v1/equity/fund-pool/?bucket=sp500&limit=100&offset=0': pool }) },
      global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    await view.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    const cells = view.findAll('.pool-table tbody td.purchase-column')
    expect(cells[0]!.findAll('.purchase-channel-line').map(node => node.text())).toEqual([
      '直销：暂停申购',
      '代销：限额申购 · 单日单个基金账户累计申购限额：不超过1元（人民币）；本份额单独计算',
    ])
    expect(cells[1]!.findAll('.purchase-channel-line')).toHaveLength(0)
    expect(cells[1]!.text()).toContain('全渠道 · 暂停申购')
    await view.get('select[aria-label="基金池申购状态"]').setValue('LIMITED')
    expect(view.findAll('.pool-table tbody tr')).toHaveLength(1)
    view.unmount()
  })
})
