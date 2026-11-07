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
        status: 'COLLECTED', issue: null, fund_name: '最新官方红利名称', manager_name: '官方管理人',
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
