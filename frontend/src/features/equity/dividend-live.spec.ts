import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import DividendResearch from './DividendResearch.vue'
import { decodeDividendResearch } from './dividend-research'
import { decodeDividendReturns } from './dividend-returns'

import { researchBody, returnsBody } from '../../../tests/fixtures/dividend'
const mounted: Array<{ unmount(): void }> = []
beforeEach(() => {
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
  api.state.authenticated = true
})
afterEach(() => { mounted.splice(0).forEach(w => w.unmount()); vi.useRealTimers(); vi.restoreAllMocks(); api.state.authenticated = null })
function setup(load?: (path: string) => Promise<unknown>) {
  const calls: string[] = [], body = researchBody()
  const transport = { async request<T = unknown>(path: string): Promise<T> {
    calls.push(path)
    if (path.includes('fund-purchase-monitor')) return { schema_version: 'purchase-monitor-v1', data: { shares: [] } } as T
    if (load) return await load(path) as T
    const query = new URL(path, 'https://fixture.invalid').searchParams
    return (path.includes('dividend-returns') ? returnsBody(query.get('mode') ?? undefined, query.get('kind') ?? undefined) : body) as T
  } }
  const wrapper = mount(DividendResearch, { props: { transport } }); mounted.push(wrapper)
  return { wrapper, calls, body }
}
const codes = (w: ReturnType<typeof mount>) => w.findAll('tbody tr').map(row => row.get('th[scope="row"] small').text())

describe('live dividend contracts', () => {
  it('accepts no collected profile or fee without falling back to dated research', () => {
    const decoded = decodeDividendResearch(researchBody())
    expect(decoded.observed_on).toBeNull()
    expect(decoded.records[0]!.shares[1]!.fee).toBeNull()
    expect(decoded.records[0]!.shares[0]!.profile_status).toBe('ACCEPTED')
    const snapshot = { ...researchBody(), operational: false, purpose: 'RESEARCH_CANDIDATES_WITH_ACCEPTED_NAV_INPUT' }
    expect(() => decodeDividendResearch(snapshot)).toThrow()
  })
  it('keeps the report comparison separate from the selected total-return comparison', () => {
    const result = decodeDividendReturns(returnsBody('COMMON_TOTAL_RETURN'))
    expect(result.benchmark_policy).toBe('COMMON_TOTAL_RETURN')
    expect(result.rows[0]!.report_deviation_pp).toBe('1.45')
    expect(result.rows[0]!.deviation_pp).toBe('3.36')
    expect(result.bounds.base).toBe('2026-06-30')
  })
  it('accepts bounded and archived Huazheng evidence only for T95082', () => {
    const endpoint = 'https://idmt.chindices.com/idmt-backend/api/index/detail/indexMovement?indexCode=995082'
    const tracked = returnsBody('TRACKED_TOTAL_RETURN')
    const row = tracked.rows[0]!
    row.index_code = 'HUAZHENG'
    row.benchmark_code = 'T95082'
    for (const range of ['&startTime=20260616&endTime=20260930', '&startTime=&endTime=']) {
      row.benchmark_source_url = endpoint + range + '&displayReturnIndex=true'
      expect(decodeDividendReturns(tracked).rows[0]?.deviation_pp).toBe('1.45')
    }
    row.benchmark_source_url = row.benchmark_source_url!.replace('displayReturnIndex=true', 'displayReturnIndex=false')
    expect(() => decodeDividendReturns(tracked)).toThrow()
    row.benchmark_source_url = endpoint + '&startTime=&endTime=&displayReturnIndex=true'
    row.benchmark_code = 'H00015'
    expect(() => decodeDividendReturns(tracked)).toThrow()
  })
  it('rejects wrong basis, incomplete available evidence, inconsistent period and duplicate shares', () => {
    const basis = returnsBody(); basis.rows[0]!.benchmark_basis = 'PRICE_RETURN'
    expect(() => decodeDividendReturns(basis)).toThrow()
    const evidence = returnsBody(); evidence.rows[0]!.benchmark_source_url = null
    expect(() => decodeDividendReturns(evidence)).toThrow()
    const period = returnsBody(); period.rows[0]!.period = '2025Y'
    expect(() => decodeDividendReturns(period)).toThrow()
    const duplicate = returnsBody(); duplicate.rows[1]!.share_code = '000001'
    expect(() => decodeDividendReturns(duplicate)).toThrow()
    const price = returnsBody('COMMON_TOTAL_RETURN'); price.rows[0]!.benchmark_code = '000922'
    expect(() => decodeDividendReturns(price)).toThrow()
  })
})

it('shows five columns with only the comparison for the selected scope', async () => {
  const { wrapper: w, calls } = setup(); await flushPromises()
  expect(calls).toHaveLength(3)
  expect(w.findAll('thead th')).toHaveLength(5)
  expect(w.findAll('thead th')[1]!.text()).toBe('管理公司')
  const cells = w.get('tbody tr').findAll('td').map(cell => cell.text())
  expect(cells.slice(0, 3)).toEqual(['官方管理人', '0.30 %', '+3.36'])
  expect(w.get('tbody tr').findAll('td')[2]!.classes()).toContain('positive')
  expect(w.findAll('tbody tr')[1]!.findAll('td').slice(0, 3).map(cell => cell.text())).toEqual(['官方管理人', '待采集', '待核验'])
  expect(w.findAll('thead th')[3]!.text()).toContain('相对收益')
  expect(calls.some(path => path.includes('TRACKED_TOTAL_RETURN'))).toBe(false)
  await w.get('[aria-label="红利跟踪指数"]').setValue('000001')
  await flushPromises()
  expect(w.findAll('thead th')[3]!.text()).toContain('跟踪偏差')
  expect(w.get('tbody tr').findAll('td')[2]!.text()).toBe('+1.45')
  expect(w.get('td.negative').text()).toBe('-0.75')
  expect(calls.filter(path => path.includes('TRACKED_TOTAL_RETURN'))).toHaveLength(1)
  expect(w.text()).toContain('最新净值 1.2500（2026-11-07）')
  for (const removed of ['报告发布', '费率明细与原文']) expect(w.text()).not.toContain(removed)
  expect(w.findAll('[aria-label="基金池筛选"]')).toHaveLength(1)
  expect(w.findAll('tbody tr')).toHaveLength(9)
})
it('shows the distinct cause of each unavailable return', async () => {
  const { wrapper: w } = setup(async path => {
    if (!path.includes('dividend-returns')) return researchBody()
    const query = new URL(path, 'https://fixture.invalid').searchParams
    const result = returnsBody(query.get('mode') ?? undefined, query.get('kind') ?? undefined)
    result.rows[1]!.reason = 'REPORT_PERIOD_NOT_COVERED'
    result.rows[3]!.reason = 'REPORT_TABLE_LAYOUT_UNSUPPORTED'
    return result
  })
  await flushPromises()
  const rows = w.findAll('tbody tr')
  expect(rows[1]!.findAll('td')[2]!.text()).toBe('报告未覆盖完整期间')
  expect(rows[3]!.findAll('td')[2]!.text()).toBe('报告版式待解析')
})
it('filters by both index and rule group, resetting pagination before filtering', async () => {
  const { wrapper: w } = setup(); await flushPromises()
  await w.get('[aria-label="红利候选分页"]').findAll('button')[1]!.trigger('click')
  expect(codes(w)).toEqual(['000011','000012','000013'])
  await w.get('[aria-label="红利编制规则组"]').setValue('高股息＋低波')
  expect(codes(w)).toEqual(['000012','000013'])
  await w.get('[aria-label="红利跟踪指数"]').setValue('000003')
  await w.get('[aria-label="红利编制规则组"]').setValue('历史高股息')
  expect((w.get('[aria-label="红利跟踪指数"]').element as HTMLSelectElement).value).toBe('ALL')
  expect(codes(w)).toHaveLength(10)
})
it('sorts the visible metric and resets the hidden comparison order on scope changes', async () => {
  const { wrapper: w } = setup(); await flushPromises()
  await w.get('[aria-label="红利跟踪指数"]').setValue('000001')
  await flushPromises()
  await w.get('[aria-label="按跟踪偏差升序排序"]').trigger('click')
  expect(codes(w).slice(0,2)).toEqual(['000003','000001'])
  await w.get('[aria-label="按跟踪偏差降序排序"]').trigger('click')
  expect(codes(w).slice(0,2)).toEqual(['000001','000003'])
  await w.get('[aria-label="红利跟踪指数"]').setValue('ALL')
  await flushPromises()
  expect(w.find('[aria-label*="按跟踪偏差"]').exists()).toBe(false)
  expect(w.findAll('thead th')[3]!.attributes('aria-sort')).toBe('none')
  await w.get('[aria-label="按相对收益升序排序"]').trigger('click')
  expect(codes(w).slice(0,2)).toEqual(['000003','000001'])
  expect(w.findAll('thead th')[3]!.attributes('aria-sort')).toBe('ascending')
  await w.get('[aria-label="按相对收益降序排序"]').trigger('click')
  expect(codes(w).slice(0,2)).toEqual(['000001','000003'])
})
it('clears the comparison during mode and period changes and ignores late replies', async () => {
  const waiting: Array<{mode:string,kind:string,resolve:(v:unknown)=>void}> = []
  let defer = false
  const { wrapper: w } = setup(async path => {
    if (!path.includes('dividend-returns')) return researchBody()
    const q = new URL(path, 'https://fixture.invalid').searchParams, mode=q.get('mode')!, kind=q.get('kind')!
    if (!defer) return returnsBody(mode,kind)
    return new Promise(resolve => waiting.push({mode,kind,resolve}))
  }); await flushPromises(); defer=true
  await w.get('[aria-label="基金池偏差数据"]').setValue('year'); await flushPromises()
  expect(w.get('tbody tr').findAll('td')[2]!.text()).toBe('—')
  await w.get('[aria-label="红利跟踪指数"]').setValue('000001'); await flushPromises()
  expect(w.get('tbody tr').findAll('td')[2]!.text()).toBe('—')
  await w.get('[aria-label="基金池偏差数据"]').setValue('quarter'); await flushPromises()
  waiting.filter(r=>r.kind==='quarter').forEach(r=>r.resolve(returnsBody(r.mode,r.kind)))
  await flushPromises()
  waiting.filter(r=>r.kind==='year').forEach(r=>r.resolve(returnsBody(r.mode,r.kind)))
  await flushPromises()
  expect(w.get('tbody tr').findAll('td')[2]!.text()).toBe('+1.45')
  expect(w.text()).toContain('2026')
  expect(w.text()).not.toContain('2025')
})
it('does not substitute the other benchmark when the visible comparison fails', async () => {
  const { wrapper:w } = setup(async path => {
    if (!path.includes('dividend-returns')) return researchBody()
    if (path.includes('COMMON_TOTAL_RETURN')) throw new Error('network')
    return returnsBody()
  }); await flushPromises()
  expect(w.get('tbody tr').findAll('td')[2]!.text()).toBe('—')
  expect(w.find('[role="alert"]').exists()).toBe(true)
  await w.get('[aria-label="红利跟踪指数"]').setValue('000001')
  await flushPromises()
  expect(w.get('tbody tr').findAll('td')[2]!.text()).toBe('+1.45')
  expect(w.find('[role="alert"]').exists()).toBe(false)
})
it('resets an out-of-range dividend page when the refreshed share list shrinks', async () => {
  vi.useFakeTimers()
  const { wrapper, body } = setup()
  await flushPromises()
  await wrapper.get('[aria-label="红利候选分页"]').findAll('button')[1]!.trigger('click')
  expect(codes(wrapper)).toEqual(['000011', '000012', '000013'])
  body.records.splice(1)
  body.collected_leads = body.records.length
  await vi.advanceTimersByTimeAsync(60_000)
  await flushPromises()
  expect(codes(wrapper)).toHaveLength(9)
  expect(codes(wrapper)[0]).toBe('000001')
})

it('refreshes three resources while visible and online, retaining page and filters', async () => {
  vi.useFakeTimers()
  const { wrapper:w,calls,body } = setup(); await flushPromises()
  await w.get('[aria-label="红利候选分页"]').findAll('button')[1]!.trigger('click')
  body.records[2]!.shares[0]!.share_name='刷新后官方名称'
  await vi.advanceTimersByTimeAsync(60_000); await flushPromises()
  expect(w.text()).toContain('刷新后官方名称'); expect(w.text()).toContain('第 2 页'); expect(calls).toHaveLength(6)
  vi.spyOn(document,'visibilityState','get').mockReturnValue('hidden'); document.dispatchEvent(new Event('visibilitychange'))
  await vi.advanceTimersByTimeAsync(120_000); expect(calls).toHaveLength(6)
  vi.spyOn(document,'visibilityState','get').mockReturnValue('visible'); document.dispatchEvent(new Event('visibilitychange')); await flushPromises()
  expect(calls).toHaveLength(9)
  vi.spyOn(navigator,'onLine','get').mockReturnValue(false); window.dispatchEvent(new Event('offline'))
  await vi.advanceTimersByTimeAsync(120_000); expect(calls).toHaveLength(9)
})
