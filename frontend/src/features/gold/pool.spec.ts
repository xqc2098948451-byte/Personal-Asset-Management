import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import sample from '../../../../backend/tests/fixtures/gold-fund-pool-v1.json'
import GoldFundPool from './GoldFundPool.vue'
import { decodeGoldPool, selectRows } from './pool'
import { holdingFundName } from '../equity/fund-names'
import ManualFactFields from '../manual/ManualFactFields.vue'
import { fundUnits, money } from '../manual/types'
import { fixtureTransport, wire } from '../../../tests/fixtures/read'
import GoldView from '../../views/GoldView.vue'
import { shallowRef } from 'vue'
import { goldMetadata } from './names'

const clone = () => structuredClone(sample)
function mixedComparisons() {
  const raw = clone()
  raw.rows = raw.rows.slice(0, 13)
  const values = ['0.20', '-0.10', '0.30', '-0.43', '0.50', '-0.60', '0.70', '-0.80', '0.90', '-1.00', '-9.00', '8.00', null]
  raw.rows.forEach((row, index) => {
    for (const column of [row.comparison.report, row.comparison.common]) Object.assign(column,
      { deviation_pp: values[index], status: values[index] === null ? 'PENDING' : 'AVAILABLE' })
  })
  return raw
}
describe('gold pool readonly contract and presentation', () => {
  it.each([null, '条'.repeat(16385), '条'.repeat(20000), '🟡'.repeat(20000)])('accepts the gold-only nullable bounded legal excerpt', excerpt => {
    const raw = clone(), row = raw.rows.find(r => r.fees)!
    row.fees!.legal_fee_excerpt = excerpt as never
    expect(decodeGoldPool(raw).rows.find(r => r.code === row.code)!.fees!.legal_fee_excerpt).toBe(excerpt)
  })
  it.each(['条'.repeat(20001), 123, {}, false])('rejects invalid gold fee excerpts without broadening shared text or numbers', excerpt => {
    const raw = clone(); raw.rows.find(r => r.fees)!.fees!.legal_fee_excerpt = excerpt as never
    expect(() => decodeGoldPool(raw)).toThrow()
  })
  it('keeps valid independent comparisons visible when legal fee text is not yet verified', async () => {
    const raw = clone(); raw.rows.find(r => r.code === '161116')!.fees!.legal_fee_excerpt = null as never
    const w = mount(GoldFundPool, { props: { transport: { request: async <T,>() => raw as T } } })
    await flushPromises()
    await w.findAll('button').find(button => button.text() === '黄金QDII')!.trigger('click')
    expect(w.findAll('thead th')[1]!.text()).toBe('管理公司')
    expect(w.get('tbody').text()).toContain('-0.43')
    expect(w.get('tbody').text()).not.toContain('查看费率')
    w.unmount()
  })
  it('keeps default absolute ranking but sorts signed mixed deviations across the whole set with missing last', () => {
    const rows = decodeGoldPool(mixedComparisons()).rows
    const filters = { group: 'all', sort: 'report' as const, direction: 1 as const }
    expect(selectRows(rows, filters).slice(0, 3).map(row => row.code)).toEqual(['000217', '000216', '000218'])
    for (const sort of ['report', 'common'] as const) {
      const ascending = selectRows(rows, { ...filters, sort, reportMode: 'signed' })
      expect(ascending.map(row => row.code)).toEqual(['008143', '008142', '004253', '002611', '000307', '000217', '000216', '000218', '002610', '002963', '007976', '008701', '008702'])
      const descending = selectRows(rows, { ...filters, sort, reportMode: 'signed', direction: -1 })
      expect(descending.map(row => row.code)).toEqual(['008701', '007976', '002963', '002610', '000218', '000216', '000217', '000307', '002611', '004253', '008142', '008143', '008702'])
    }
  })
  it('offers explicit signed deviation orders and resets pagination before displaying globally sorted rows', async () => {
    const w = mount(GoldFundPool, { props: { transport: { request: async <T,>() => mixedComparisons() as T } } })
    await flushPromises()
    expect(w.findAll('tbody tr')).toHaveLength(10)
    expect(w.findAll('tbody tr')[0]!.text()).toContain('008701')
    await w.findAll('button').find(button => button.text() === '下一页')!.trigger('click')
    expect(w.text()).toContain('第 2 / 2 页')
    expect(w.find('[aria-label="黄金基金排序"]').exists()).toBe(false)
    for (const column of ['common', 'report']) {
      const header = w.findAll('thead th').find(cell => cell.text().includes(column === 'report' ? '报告基准偏差' : 'Au99.99'))!
      await header.get('button').trigger('click')
      if (header.attributes('aria-sort') !== 'ascending') await header.get('button').trigger('click')
      expect(w.text()).toContain('第 1 / 2 页')
      expect(w.findAll('tbody tr')[0]!.text()).toContain('008143')
      await w.findAll('button').find(button => button.text() === '下一页')!.trigger('click')
      expect(w.findAll('tbody tr').at(-1)!.text()).toContain('008702')
      await header.get('button').trigger('click')
      expect(w.findAll('tbody tr')[0]!.text()).toContain('008701')
      if (column === 'common') {
        await w.findAll('button').find(button => button.text() === '国内黄金')!.trigger('click')
        expect(w.findAll('tbody tr')[0]!.text()).toContain('000217')
      }
    }
    w.unmount()
  })
  it('rejects numeric wire financial values and preserves unknown independently', () => {
    const raw = clone(); raw.rows[0]!.fees = { ...raw.rows.find(r => r.fees)!.fees!, comprehensive_rate: 0 as never }
    expect(() => decodeGoldPool(raw)).toThrow()
    const pool = decodeGoldPool(sample)
    expect(pool.rows[0]!.fees).toBeNull()
    expect(pool.periods.annual).toBeNull()
  })
  it('rejects a fabricated A class for the unclassified exact 160719 code', () => {
    const raw = clone(); raw.rows.find(r => r.code === '160719')!.share_class = 'A'
    expect(() => decodeGoldPool(raw)).toThrow()
  })
  it('filters by gold group and sorts fees with missing last in both directions', () => {
    const pool = decodeGoldPool(sample)
    const rows = selectRows(pool.rows, { group: 'gold_qdii', sort: 'fee', direction: 1 })
    expect(rows.map(r => r.code)).toEqual(['161116', '007976', '018543', '027784', '160719', '164701', '320013'])
    for (const direction of [1, -1] as const) {
      const result = selectRows(pool.rows, { group: 'all', sort: 'fee', direction })
      expect(result[0]!.code).toBe(direction === 1 ? '161116' : '007976')
      expect(result.at(-1)!.fees?.comprehensive_rate ?? null).toBeNull()
    }
  })
  it('switches the comparison by gold group and retains the annual fee in the same row', async () => {
    const w = mount(GoldFundPool, { props: { transport: { request: async <T,>() => clone() as T } } })
    await flushPromises()
    expect(w.get('[aria-label="黄金报告期"]').findAll('option')).toHaveLength(2)
    expect(w.get('tbody tr th').text()).toContain('161116')
    const cells = w.get('tbody tr').findAll('td')
    expect(cells[0]!.text()).toBe(sample.rows.find(row => row.code === '161116')!.manager ?? '管理公司待采集')
    expect(w.get('[aria-label="黄金基金分类"]').text()).toContain('黄金QDII')
    expect(cells[2]!.text()).toBe('-8.47')
    expect(cells[2]!.classes()).toContain('negative')
    expect(w.findAll('thead th')[3]!.text()).toContain('Au99.99相对收益')
    await w.findAll('button').find(button => button.text() === '黄金QDII')!.trigger('click')
    const comparison = w.get('tbody tr').findAll('td')[2]!
    expect(comparison.text()).toContain('-0.43')
    expect(comparison.classes()).toContain('negative')
    expect(comparison.find('a').exists()).toBe(false)
    expect(comparison.text()).toContain('期间基准变更')
    expect(comparison.text()).not.toContain(sample.rows.find(row => row.code === '161116')!.comparison.report.benchmark_name)
    expect(w.findAll('thead th')[3]!.text()).toContain('报告基准偏差')
    expect(w.get('tbody').text()).not.toContain('查看费率')
    expect(w.get('tbody td.numeric').text()).toContain('%')
    expect(w.findAll('tbody tr')).toHaveLength(7)
    w.unmount()
  })
  it('keeps missing relative returns distinct from available report deviations', async () => {
    const raw = clone(), row = raw.rows.find(r => r.code === '161116')!
    Object.assign(row.comparison.common, { status: 'PENDING', deviation_pp: null, reason: 'AU9999_HISTORY_NOT_COLLECTED' })
    raw.rows = [row]
    const w = mount(GoldFundPool, { props: { transport: { request: async <T,>() => raw as T } } })
    await flushPromises()
    expect(w.findAll('tbody tr')).toHaveLength(1)
    const cells = w.findAll('tbody td')
    expect(cells[2]!.text()).toContain('—')
    expect(cells[2]!.text()).toContain('Au99.99历史收盘待采集')
    await w.findAll('button').find(button => button.text() === '黄金QDII')!.trigger('click')
    expect(w.get('tbody tr').findAll('td')[2]!.text()).toContain('-0.43')
    w.unmount()
  })
  it('enriches captured holding names from current metadata without substituting current pool NAV', async () => {
    const gold = structuredClone(wire.assets.gold), raw = clone()
    gold.data.funds[0]!.asset_code = '161116'
    gold.data.dca_plans = [{ holding_id: gold.data.funds[0]!.holding_id, plan_id: 'gold-plan', revision_id: 'gold-plan-revision', amount: '55.25', unit: 'CNY', frequency_kind: 'MONTHLY', active: true, effective_date: '2026-09-01', as_of_date: '2026-10-12', confirmation: gold.data.last_confirmation[0], valuation_binding: 'IN_CURRENT_RUN' }] as never
    raw.rows.find(r => r.code === '161116')!.name = '官方当前黄金名称'
    const path = '/api/v1/gold/fund-pool/?kind=quarter'
    const transport = fixtureTransport({ '/api/v1/gold/': gold, [path]: raw })
    const w = mount(GoldView, { props: { transport }, global: { stubs: { ManualConfirmationDrawer: true } } })
    await flushPromises()
    expect(w.find('.gold-fund-pool').exists()).toBe(false)
    expect(w.get('.holding-list').text()).toContain('官方当前黄金名称')
    expect(w.get('.holding-list').text()).toContain('黄金QDII')
    expect(w.get('.holding-list').text()).not.toContain('1.4996')
    expect(w.get('.dca-table').text()).toContain('官方当前黄金名称')
    expect(w.get('.dca-table').text()).toContain('黄金QDII')
    expect(w.get('.dca-table').text()).toContain('55.25')
    await w.get('[data-tab="pool"]').trigger('click')
    await flushPromises()
    expect(w.find('.gold-fund-pool').exists()).toBe(true)
    expect(transport.calls.filter(call => call.path === path)).toHaveLength(1)
    w.unmount()
  })
  it('maps exact held share codes without inventing A for BASE or changing 000307', () => {
    expect(holdingFundName('007976')).toContain('C')
    expect(holdingFundName('160719')).toContain('嘉实黄金')
    expect(holdingFundName('160719')).not.toMatch(/A$/)
    expect(holdingFundName('000307')).toBe('易方达黄金ETF联接A')
    expect(holdingFundName('7976')).toBe('名称未提供')
  })
  it('shows exact gold name and category as code changes without filling personal amounts', async () => {
    const change = { operation: 'CREATE', fund_code: '007976', units: fundUnits(), total_cost: money(), in_transit: { kind: 'NONE' } }
    const metadata = shallowRef(decodeGoldPool(sample))
    metadata.value.rows.find(r => r.code === '007976')!.name = '已取得的最新份额名称'
    const w = mount(ManualFactFields, { props: { module: 'gold', change: change as never }, global: { provide: { [goldMetadata as symbol]: metadata } } })
    expect(w.text()).toContain('已取得的最新份额名称')
    expect(w.text()).toContain('黄金QDII')
    expect(w.text()).toContain('2026-11-07 UTC')
    await w.get('[aria-label="基金代码"]').setValue('160719')
    expect(w.text()).toContain('未分级')
    expect(w.text()).toContain('目录名称，当前资料待采集')
    expect(change.units.value).toBe('')
    expect(change.total_cost.value).toBe('')
    w.unmount()
  })
})
