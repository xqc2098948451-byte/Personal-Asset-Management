import { flushPromises, mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import DividendResearch from './DividendResearch.vue'

const methods = Array.from({ length: 24 }, (_, n) => ({ index_code: String(n + 1).padStart(6, '0'),
  index_name: `指数 ${n + 1}`, rule_group: n < 2 ? '历史高股息' : '高股息＋低波',
  methodology_url: 'https://www.csindex.com.cn/method.pdf' }))
const share = (code: string, rate: string | null) => ({ code, share_name: `红利指数 ${code}`,
  profile_status: 'ACCEPTED', nav: null,
  live_nav: { status: code === '000001' ? 'ACCEPTED' : 'MISSING',
    unit_nav: code === '000001' ? '1.2500' : null,
    as_of_date: code === '000001' ? '2026-11-07' : null,
    observation_id: code === '000001' ? 'a'.repeat(36) : null },
  fee: rate === null ? undefined : { comprehensive_rate: rate, reason: null,
    publication_date: '2026-10-20', document_url: 'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=123',
    document_sha256: 'a'.repeat(64) } })
const body = { schema_version: 'dividend-research-v1', operational: true, purpose: 'LIVE_OFFICIAL_DATA',
  observed_on: '2026-11-06', screening_date: '2026-11-06', candidate_leads: 74, collected_leads: 2, methods,
  records: [{ parent_code: '000001', index_code: '000001', eid_fund_id: '1', review_flag: false,
    status: 'COLLECTED', issue: null, fund_name: '红利基金 1', shares: [share('000001', '0.3'), share('000002', null)] },
  { parent_code: '000003', index_code: '000002', eid_fund_id: '2', review_flag: true,
    status: 'COLLECTED', issue: null, fund_name: '红利基金 2', shares: [share('000003', '0.2')] }] }
const returnsBody = { schema_version: 'dividend-unified-return-v2', period: '2026Q3',
  bounds: { kind: 'QUARTERLY', start: '2026-07-01', base: '2026-06-30', end: '2026-09-30' },
  benchmark_policy: 'TRACKED_TOTAL_RETURN', deviation_unit: 'PERCENTAGE_POINTS',
  rows: Array.from({ length: 149 }, (_, n) => ({ share_code: String(n + 1).padStart(6, '0'),
    share_name: `红利指数 ${n + 1}`, parent_code: '000001', index_code: '000001', index_name: '指数 1',
    period: '2026Q3', benchmark_basis: 'CNY_GROSS_TOTAL_RETURN', benchmark_code: 'H00922', benchmark_name: '中证红利全收益',
    report_benchmark_return_pct: n === 0 ? '8.91' : null, report_deviation_pp: n === 0 ? '1.45' : null,
    status: n === 0 ? 'AVAILABLE' : 'PENDING', nav_return_pct: n === 0 ? '10.36' : null,
    benchmark_return_pct: n === 0 ? '8.91' : null, deviation_pp: n === 0 ? '1.45' : null,
    reason: n === 0 ? null : 'OFFICIAL_REPORT_NOT_COLLECTED',
    publication_date: n === 0 ? '2026-10-27' : null,
    source_url: n === 0 ? 'http://eid.csrc.gov.cn/fund/disclose/instance_show_pdf_id.do?instanceid=1608323' : null,
    observation_id: n === 0 ? 'a'.repeat(36) : null,
    benchmark_source_url: n === 0 ? 'https://www.csindex.com.cn/csindex-home/perf/index-perf?indexCode=H00922' : null,
    benchmark_base_date: n === 0 ? '2026-06-30' : null, benchmark_end_date: n === 0 ? '2026-09-30' : null })) }

it('omits NAV and sorts comprehensive fees with unknown values last', async () => {
  const calls: string[] = []
  const transport = { async request<T = unknown>(path: string): Promise<T> {
    calls.push(path); return (path.includes('dividend-returns') ? returnsBody : body) as T } }
  const w = mount(DividendResearch, { props: { transport } })
  await flushPromises()
  expect(calls).toHaveLength(3)
  expect(w.text()).not.toContain('2026-11-06')
  expect(w.text()).not.toContain('1.2500')
  expect(w.text()).toContain('+1.45')
  expect(w.text()).toContain('报告待核验')
  const codes = () => w.findAll('tbody tr').map(row => row.get('th[scope="row"] small').text())
  expect(codes()).toEqual(['000001', '000002', '000003'])
  await w.get('button[aria-label="按基金运作综合费率升序排序"]').trigger('click')
  expect(codes()).toEqual(['000003', '000001', '000002'])
  await w.get('button[aria-label="按基金运作综合费率降序排序"]').trigger('click')
  expect(codes()).toEqual(['000001', '000003', '000002'])
  expect(w.get('button[aria-label="按基金运作综合费率升序排序"]').element.closest('th')?.getAttribute('aria-sort')).toBe('descending')
  w.unmount()
})

it('distinguishes pending collection, failed checks and official unmeasured fees', async () => {
  const data = structuredClone(body)
  Object.assign(data.records[0].shares[1], { fee_reason: 'LATEST_SUMMARY_CHECK_FAILED' })
  Object.assign(data.records[0].shares[0].fee!, { comprehensive_rate: null, reason: 'EID_COMPREHENSIVE_NOT_MEASURED' })
  data.records[1].shares[0].fee = undefined
  const transport = { async request<T = unknown>(path: string): Promise<T> {
    return (path.includes('dividend-returns') ? returnsBody : data) as T } }
  const w = mount(DividendResearch, { props: { transport } })
  await flushPromises()
  expect(w.text()).toContain('官方暂无测算')
  expect(w.text()).toContain('概要检查失败')
  expect(w.text()).toContain('待采集')
  w.unmount()
})

it('explains pending report and benchmark evidence per comparison', async () => {
  const track = structuredClone(returnsBody)
  track.rows[1].reason = 'TOTAL_RETURN_HISTORY_NOT_COLLECTED'
  const common = structuredClone(returnsBody)
  common.benchmark_policy = 'COMMON_TOTAL_RETURN'
  common.rows[2].reason = 'TOTAL_RETURN_MAPPING_UNVERIFIED'
  const transport = { async request<T = unknown>(path: string): Promise<T> {
    return (path.includes('TRACKED_TOTAL_RETURN') ? track : path.includes('COMMON_TOTAL_RETURN') ? common : body) as T
  } }
  const w = mount(DividendResearch, { props: { transport } })
  await flushPromises()
  expect(w.findAll('tbody tr')[1].text()).toContain('全收益指数待核验')
  expect(w.findAll('tbody tr')[1].text()).toContain('报告待核验')
  expect(w.findAll('tbody tr')[2].text()).toContain('指数口径待核验')
  w.unmount()
})
