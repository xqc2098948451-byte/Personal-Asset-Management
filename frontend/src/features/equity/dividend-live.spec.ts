import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import DividendResearch from './DividendResearch.vue'
import { decodeDividendResearch } from './dividend-research'
import { decodeDividendReturns } from './dividend-returns'

const methods = Array.from({ length: 24 }, (_, n) => ({ index_code: String(n + 1).padStart(6, '0'),
  index_name: `指数 ${n + 1}`, rule_group: n < 2 ? '历史高股息' : '高股息＋低波',
  methodology_url: 'https://www.csindex.com.cn/method.pdf' }))
const share = (code: string, rate: string | null) => ({ code,
  share_name: code === '000001' ? '最新官方红利名称' : `${code}（资料待采集）`,
  profile_status: code === '000001' ? 'ACCEPTED' : 'MISSING', nav: null,
  live_nav: { status: code === '000001' ? 'ACCEPTED' : 'MISSING',
    unit_nav: code === '000001' ? '1.2500' : null,
    as_of_date: code === '000001' ? '2026-11-07' : null,
    observation_id: code === '000001' ? 'a'.repeat(36) : null },
  fee: rate === null ? null : { comprehensive_rate: rate, reason: null,
    publication_date: '2026-10-20', document_url: 'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=123',
    document_sha256: 'a'.repeat(64) } })
export function researchBody() {
  return { schema_version: 'dividend-research-v1', operational: true, purpose: 'LIVE_OFFICIAL_DATA',
    observed_on: null as string | null, screening_date: '2026-11-06', candidate_leads: 74, collected_leads: 3, methods,
    records: [
      { parent_code: '000001', index_code: '000001', eid_fund_id: '1', review_flag: false,
        status: 'COLLECTED', issue: null, fund_name: '最新官方红利名称',
        shares: Array.from({ length: 9 }, (_, n) => share(String(n + 1).padStart(6, '0'), n === 0 ? '0.3' : n === 2 ? '0.2' : null)) },
      { parent_code: '000010', index_code: '000002', eid_fund_id: '2', review_flag: false,
        status: 'UNVERIFIED', issue: 'PROFILE_NOT_COLLECTED', fund_name: null, shares: [share('000010', null), share('000011', null)] },
      { parent_code: '000012', index_code: '000003', eid_fund_id: '3', review_flag: false,
        status: 'UNVERIFIED', issue: 'PROFILE_NOT_COLLECTED', fund_name: null, shares: [share('000012', null), share('000013', null)] },
    ] }
}
export function returnsBody(mode = 'TRACKED_TOTAL_RETURN', kind = 'quarter') {
  const annual = kind === 'year', common = mode === 'COMMON_TOTAL_RETURN', period = annual ? '2025Y' : '2026Q3'
  const bounds = annual ? { kind: 'ANNUAL', start: '2025-01-01', base: '2024-12-31', end: '2025-12-31' }
    : { kind: 'QUARTERLY', start: '2026-07-01', base: '2026-06-30', end: '2026-09-30' }
  return { schema_version: 'dividend-unified-return-v2', period, bounds, benchmark_policy: mode,
    deviation_unit: 'PERCENTAGE_POINTS', rows: Array.from({ length: 149 }, (_, n) => {
      const available = n === 0 || n === 2
      return { share_code: String(n + 1).padStart(6, '0'), share_name: `红利指数 ${n + 1}`,
        parent_code: '000001', index_code: '000001', index_name: '指数 1', period,
        benchmark_code: common ? 'H00922' : 'H00001', benchmark_name: common ? '中证红利全收益' : '跟踪指数全收益',
        benchmark_basis: 'CNY_GROSS_TOTAL_RETURN', status: available ? 'AVAILABLE' : 'PENDING',
        nav_return_pct: available ? (n === 0 ? '10.36' : '8.16') : null,
        report_benchmark_return_pct: available ? '8.91' : null,
        report_deviation_pp: available ? (n === 0 ? '1.45' : '-0.75') : null,
        benchmark_return_pct: available ? (common ? '7' : '8.91') : null,
        deviation_pp: available ? (common ? (n === 0 ? '3.36' : '1.16') : (n === 0 ? '1.45' : '-0.75')) : null,
        reason: available ? null : n === 1 ? 'BENCHMARK_HISTORY_NOT_COLLECTED' : 'OFFICIAL_REPORT_NOT_COLLECTED',
        publication_date: available ? (annual ? '2026-03-27' : '2026-10-27') : null,
        source_url: available ? 'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1608323' : null,
        observation_id: available ? 'a'.repeat(36) : null,
        benchmark_source_url: available ? `https://www.csindex.com.cn/csindex-home/perf/index-perf?indexCode=${common ? 'H00922' : 'H00001'}` : null,
        benchmark_base_date: available ? bounds.base : null, benchmark_end_date: available ? bounds.end : null }
    }) }
}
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
    if (load) return await load(path) as T
    const query = new URL(path, 'https://fixture.invalid').searchParams
    return (path.includes('dividend-returns') ? returnsBody(query.get('mode') ?? undefined, query.get('kind') ?? undefined) : body) as T
  } }
  const wrapper = mount(DividendResearch, { props: { transport } }); mounted.push(wrapper)
  return { wrapper, calls, body }
}
const codes = (w: ReturnType<typeof mount>) => w.findAll('tbody tr').map(row => row.get('th').text().slice(0, 6))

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

it('shows accepted NAV, pending profile/fee reasons and exact source dates without snapshot values', async () => {
  const { wrapper: w, calls } = setup(); await flushPromises()
  expect(calls).toEqual(['/api/v1/equity/dividend-research/', '/api/v1/equity/dividend-returns/?kind=quarter&mode=TRACKED_TOTAL_RETURN'])
  for (const text of ['最新官方红利名称', '1.2500', '2026-11-07', '+1.45 个百分点', '全收益指数历史端点待采集', '资料待采集', '2026-06-30', '2026-09-30']) expect(w.text()).toContain(text)
  expect(w.findAll('a').some(a => a.text() === '全收益指数来源')).toBe(true)
  expect(w.text()).not.toContain('采集快照')
  expect(w.text()).not.toContain('研究快照')
  expect(w.findAll('tbody tr')).toHaveLength(10)
})

it('combines rule group and index filters and resets ten-row pagination', async () => {
  const { wrapper: w } = setup(); await flushPromises()
  await w.findAll('button').find(b => b.text() === '下一页')!.trigger('click')
  expect(codes(w)).toEqual(['000011', '000012', '000013'])
  await w.get('select[aria-label="红利编制规则组"]').setValue('历史高股息')
  expect(codes(w)).toHaveLength(10)
  await w.get('select[aria-label="红利跟踪指数"]').setValue('000002')
  expect(codes(w)).toEqual(['000010', '000011'])
  await w.get('select[aria-label="红利编制规则组"]').setValue('高股息＋低波')
  expect(codes(w)).toEqual(['000012', '000013'])
})

it('sorts deviations and fees in both directions while leaving unknown values last', async () => {
  const { wrapper: w } = setup(); await flushPromises()
  await w.get('button[aria-label="按跟踪偏差升序排序"]').trigger('click')
  expect(codes(w).slice(0, 3)).toEqual(['000003', '000001', '000002'])
  await w.get('button[aria-label="按跟踪偏差降序排序"]').trigger('click')
  expect(codes(w).slice(0, 3)).toEqual(['000001', '000003', '000002'])
  await w.get('button[aria-label="按基金运作综合费率升序排序"]').trigger('click')
  expect(codes(w).slice(0, 3)).toEqual(['000003', '000001', '000002'])
  await w.get('button[aria-label="按基金运作综合费率降序排序"]').trigger('click')
  expect(codes(w).slice(0, 3)).toEqual(['000001', '000003', '000002'])
})

it('switches both benchmark and period queries without labeling previous values as the new mode', async () => {
  let release!: (value: unknown) => void
  const { wrapper: w, calls } = setup(async path => {
    if (!path.includes('dividend-returns')) return researchBody()
    const query = new URL(path, 'https://fixture.invalid').searchParams
    if (query.get('mode') === 'COMMON_TOTAL_RETURN' && query.get('kind') === 'quarter') return await new Promise(resolve => { release = resolve })
    return returnsBody(query.get('mode') ?? undefined, query.get('kind') ?? undefined)
  })
  await flushPromises()
  await w.get('select[aria-label="红利比较基准"]').setValue('COMMON_TOTAL_RETURN'); await flushPromises()
  expect(w.text()).not.toContain('+1.45 个百分点')
  release(returnsBody('COMMON_TOTAL_RETURN')); await flushPromises()
  for (const text of ['相对收益', 'H00922', '+3.36 个百分点', '原报告基准']) expect(w.text()).toContain(text)
  await w.get('select[aria-label="红利收益期间"]').setValue('year'); await flushPromises()
  expect(w.text()).toContain('2025Y')
  expect(calls.slice(-2)).toEqual(['/api/v1/equity/dividend-returns/?kind=quarter&mode=COMMON_TOTAL_RETURN',
    '/api/v1/equity/dividend-returns/?kind=year&mode=COMMON_TOTAL_RETURN'])
})

it('refreshes live reads every sixty seconds only when visible and online, retaining filters and page', async () => {
  vi.useFakeTimers()
  const { wrapper: w, calls, body } = setup(); await flushPromises()
  await w.findAll('button').find(b => b.text() === '下一页')!.trigger('click')
  body.records[2]!.shares[0]!.share_name = '刷新后官方名称'
  await vi.advanceTimersByTimeAsync(60_000); await flushPromises()
  expect(w.text()).toContain('刷新后官方名称')
  expect(w.text()).toContain('第 2 页')
  expect(calls).toHaveLength(4)
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
  document.dispatchEvent(new Event('visibilitychange'))
  await vi.advanceTimersByTimeAsync(120_000); expect(calls).toHaveLength(4)
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  document.dispatchEvent(new Event('visibilitychange')); await flushPromises()
  expect(calls).toHaveLength(6)
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  window.dispatchEvent(new Event('offline'))
  await vi.advanceTimersByTimeAsync(120_000); expect(calls).toHaveLength(6)
  expect(calls.every(path => path.startsWith('/api/v1/equity/dividend-'))).toBe(true)
})

it('shows explicit fee components and escaped tier text without assuming missing fees are zero', async () => {
  const body = researchBody()
  const excerpt = '申购金额不足100万元：1.00%\n持有不足7日赎回：1.50%\n<script>alert("fee")</script>'
  Object.assign(body.records[0]!.shares[0]!.fee!, { management_fee: '0.50', custody_fee: '0.10',
    sales_service_fee: '0', legal_fee_excerpt: excerpt, catalog_row: { reportName: '内部目录字段不显示' } })
  const { wrapper: w } = setup(async path => path.includes('dividend-returns') ? returnsBody() : body)
  await flushPromises()
  const known = w.findAll('tbody tr')[0]!.get('details.fee-details')
  for (const text of ['管理费', '0.50%', '托管费', '0.10%', '销售服务费', '0.00%', '申购与赎回等费率条款（原文）']) expect(known.text()).toContain(text)
  expect(known.get('pre').element.textContent).toBe(excerpt)
  expect(known.find('script').exists()).toBe(false)
  expect(w.text()).not.toContain('内部目录字段不显示')
  const unknown = w.findAll('tbody tr')[2]!.get('details.fee-details')
  expect(unknown.findAll('dd').map(value => value.text())).toEqual(['未核验', '未核验', '未核验'])
  expect(unknown.find('pre').exists()).toBe(false)
})

it('accepts nullable optional fee data and the complete bounded official fee excerpt', () => {
  const body = researchBody(), source = body.records[0]!.shares[0]!.fee!
  Object.assign(source, { management_fee: '0.50', custody_fee: null, sales_service_fee: null,
    legal_fee_excerpt: null, catalog_row: { reportName: '内部目录字段不显示' } })
  const decoded = decodeDividendResearch(body).records[0]!.shares[0]!.fee!
  expect(decoded.management_fee).toBe('0.5')
  expect(decoded.custody_fee).toBeNull()
  expect(decoded.sales_service_fee).toBeNull()
  expect(decoded.legal_fee_excerpt).toBeNull()
  expect(decoded).not.toHaveProperty('catalog_row')
  Object.assign(source, { legal_fee_excerpt: '原文'.repeat(9000) })
  expect(decodeDividendResearch(body).records[0]!.shares[0]!.fee!.legal_fee_excerpt).toHaveLength(18000)
  Object.assign(source, { management_fee: '-0.1' })
  expect(() => decodeDividendResearch(body)).toThrow()
})

it.each([
  ['TOTAL_RETURN_HISTORY_NOT_COLLECTED', '全收益指数历史端点待采集'],
  ['TOTAL_RETURN_MAPPING_UNVERIFIED', '跟踪指数的全收益映射待核验'],
  ['BENCHMARK_CURRENCY_PENDING', '全收益指数的人民币币种待核验'],
  ['BENCHMARK_HISTORY_PENDING', '全收益指数历史数据待核验'],
  ['BENCHMARK_IDENTITY_PENDING', '全收益指数身份待核验'],
])('explains %s in Chinese without exposing the technical code', async (reason, expected) => {
  const body = returnsBody(); body.rows[1]!.reason = reason
  const { wrapper: w } = setup(async path => path.includes('dividend-returns') ? body : researchBody())
  await flushPromises()
  expect(w.findAll('tbody tr')[1]!.text()).toContain(expected)
  expect(w.text()).not.toContain(reason)
})

it.each([
  ['EID_COMPREHENSIVE_NOT_DISCLOSED', '概要未披露基金运作综合费率'],
  ['EID_COMPREHENSIVE_VALUE_AMBIGUOUS', '概要综合费率存在歧义，待核验'],
  ['EID_COMPREHENSIVE_NOT_MEASURED', '概要暂未测算基金运作综合费率'],
])('explains fee reason %s in Chinese', async (reason, expected) => {
  const body = researchBody()
  Object.assign(body.records[0]!.shares[0]!.fee!, { comprehensive_rate: null, reason })
  const { wrapper: w } = setup(async path => path.includes('dividend-returns') ? returnsBody() : body)
  await flushPromises()
  expect(w.findAll('tbody tr')[0]!.text()).toContain(expected)
  expect(w.text()).not.toContain(reason)
})
