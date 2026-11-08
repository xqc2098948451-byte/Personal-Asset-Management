import { bool, day, decimal, invalid, list, nullable, oneOf, shape, text } from '../read/decode'
import type { Decoded } from '../read/decode'
import labels from './code-labels.json'

const source = nullable(shape({ url: text, captured_at: text, observed_at: text, revision_id: text, body_sha256: text }))
const period = nullable(shape({ period: text, kind: oneOf('QUARTERLY', 'ANNUAL'), start: day, end: day, base: day }))
const column = { status: oneOf('AVAILABLE', 'PENDING'), deviation_pp: nullable(decimal), benchmark_return_pct: nullable(decimal), benchmark_name: nullable(text), reason: nullable(text), source }
// This official excerpt has its own nullable 20,000-character wire contract.
const feeExcerpt = nullable((value: unknown): string =>
  typeof value === 'string' && Array.from(value).length <= 20000 ? value : invalid())
const row = shape({ code: text, name: text, manager: nullable(text), parent_code: text, share_class: text,
  currency: oneOf('CNY'), group: oneOf('domestic_gold', 'shanghai_gold', 'gold_qdii'),
  profile_status: oneOf('ACCEPTED', 'PENDING_CURRENCY', 'MISSING'), profile_source: source,
  identity_status: oneOf('VERIFIED', 'PENDING'), identity_source: source, identity_reason: nullable(text),
  nav: nullable(shape({ unit_nav: decimal, cumulative_nav: nullable(decimal), as_of_date: day, currency: oneOf('CNY'), source_url: text, observed_at: text, observation_id: text })), nav_reason: nullable(text),
  fees: nullable(shape({ comprehensive_rate: nullable(decimal), reason: nullable(text), publication_date: day,
    document_url: text, document_sha256: text, legal_fee_excerpt: feeExcerpt, source })), fee_reason: nullable(text),
  comparison: shape({ period: nullable(text), publication_date: nullable(day), nav_return_pct: nullable(decimal), unit: oneOf('PERCENTAGE_POINT'),
    report: shape({ ...column, benchmark_version: nullable(text), benchmark_changed: nullable(bool), benchmark_change_note: nullable(text) }),
    common: shape({ ...column, endpoints: nullable(shape({ code: oneOf('Au99.99'), period: text, currency: oneOf('CNY'), unit: oneOf('CNY/gram'), base_date: day, base_value: decimal, end_date: day, end_value: decimal, return_pct: decimal, base_evidence_id: text })) }) }) })
const decode = shape({ schema_version: oneOf('gold-fund-pool-v1'), groups: list(shape({ key: text, name: text })),
  periods: shape({ quarter: period, annual: period }), selected_kind: oneOf('quarter', 'annual'), rows: list(row) })
export type GoldPool = Decoded<typeof decode>
export type GoldRow = GoldPool['rows'][number]
export function decodeGoldPool(value: unknown): GoldPool {
  const pool = decode(value), selected = pool.periods[pool.selected_kind]?.period ?? null
  const identities = labels as Record<string, { group: string; share_class: string }>
  if (new Set(pool.rows.map(r => r.code)).size !== pool.rows.length || pool.rows.some(r => r.comparison.period !== selected
    || identities[r.code]?.group !== r.group || identities[r.code]?.share_class !== r.share_class)) return invalid()
  return pool
}
export type Sort = 'fee' | 'report' | 'common'
export type Filters = { group: string; share: string; search: string; sort: Sort; direction: 1 | -1; reportMode?: 'absolute' | 'signed' }
function compare(a: string, b: string): number {
  const parts = (s: string) => { const [w, f = ''] = s.split('.'); return { w: w!, f } }
  const aa = parts(a), bb = parts(b), scale = Math.max(aa.f.length, bb.f.length)
  const scaled = (p: typeof aa) => BigInt(p.w) * 10n ** BigInt(scale) + BigInt(p.f.padEnd(scale, '0') || '0') * (p.w.startsWith('-') ? -1n : 1n)
  const av = scaled(aa), bv = scaled(bb)
  return av < bv ? -1 : av > bv ? 1 : 0
}
export function selectRows(rows: GoldRow[], f: Filters): GoldRow[] {
  const value = (r: GoldRow) => f.sort === 'fee' ? r.fees?.comprehensive_rate ?? null : r.comparison[f.sort].deviation_pp
  return rows.filter(r => (f.group === 'all' || r.group === f.group)
    && (f.share === 'all' || f.share === 'other' && !['A', 'C'].includes(r.share_class) || r.share_class === f.share)
    && `${r.code} ${r.name} ${r.manager ?? ''}`.toLowerCase().includes(f.search.trim().toLowerCase()))
    .sort((a, b) => {
      const av = value(a), bv = value(b)
      if (av === null || bv === null) return av === bv ? a.code.localeCompare(b.code) : av === null ? 1 : -1
      const absolute = f.sort === 'report' && (f.reportMode ?? 'absolute') === 'absolute'
      return compare(absolute ? av.replace(/^-/, '') : av, absolute ? bv.replace(/^-/, '') : bv) * f.direction || a.code.localeCompare(b.code)
    })
}
export function goldReason(reason: string | null): string {
  if (reason === null) return ''
  const labels: Record<string, string> = { OFFICIAL_NAV_NOT_COLLECTED: '官方净值待采集', OFFICIAL_FEE_NOT_COLLECTED: '官方费率待采集',
    OFFICIAL_REPORT_NOT_COLLECTED: '官方报告待采集', NO_COMPLETE_PERIOD_REPORT: '尚无已取得的完整报告',
    CURRENCY_EVIDENCE_NOT_COLLECTED: '人民币份额身份待核验', AU9999_HISTORY_NOT_COLLECTED: 'Au99.99历史收盘待采集',
    AU9999_HISTORY_CHECK_FAILED: 'Au99.99历史收盘读取失败', REPORT_NOT_DISCLOSED: '官方目录已检查，报告待披露',
    REPORT_DOCUMENT_PENDING: '已发现报告，原文待采集', REPORT_PARSE_FAILED: '报告解析待核验', REPORT_PARSE_UNVERIFIED: '报告解析待核验', REPORT_READ_FAILED: '报告原文读取失败', REPORT_DOCUMENT_FAILED: '报告原文读取失败',
    REPORT_SHARE_IDENTITY_UNVERIFIED: '报告人民币份额身份待核验',
    EID_COMPREHENSIVE_NOT_DISCLOSED: '官方未披露综合费率', EID_COMPREHENSIVE_NOT_MEASURED: '官方尚未测算综合费率', EID_COMPREHENSIVE_VALUE_AMBIGUOUS: '综合费率解析待核验', AMBIGUOUS_REPORT_TABLE: '报告表格解析待核验',
    FULL_PERIOD_RETURN_MISSING: '未覆盖完整报告期间', REPORT_INCOMPLETE: '未覆盖完整报告期间', REPORT_CONFLICT: '报告数据冲突，待核验',
    LATEST_REPORT_CHECK_FAILED: '最近报告检查失败', LATEST_SUMMARY_CHECK_FAILED: '最近概要读取失败', REPORT_BUDGET_EXHAUSTED: '本轮额度不足，待采集' }
  return labels[reason] ?? `待核验（${reason}）`
}
