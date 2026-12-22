import { navFields } from '../read/pool-nav'
import { day, invalid, list, nullable, oneOf, record, shape, text } from '../read/decode'

const code = (value: unknown) => /^\d{6}$/.test(text(value)) ? value as string : invalid()
const decimal = (value: unknown) => {
  const s = text(value)
  return /^-?(0|[1-9]\d*)(\.\d{1,40})?$/.test(s) && Number.isFinite(Number(s)) ? s : invalid()
}
const source = (value: unknown) => {
  const s = text(value)
  return /^https?:\/\/eid\.csrc\.gov\.cn\/fund\/disclose\/instance_show_pdf_id\.do\?instanceid=[1-9]\d{0,8}$/.test(s) ? s : invalid()
}
const period = (value: unknown) => /^20\d{2}(Q[1-4]|Y)$/.test(text(value)) ? value as string : invalid()
export type DividendBenchmarkMode = 'TRACKED_TOTAL_RETURN' | 'COMMON_TOTAL_RETURN'
const mode = oneOf('TRACKED_TOTAL_RETURN', 'COMMON_TOTAL_RETURN')
const bounds = shape({ kind: oneOf('QUARTERLY', 'ANNUAL'), start: day, base: day, end: day })
const huazhengPrefix = 'https://idmt.chindices.com/idmt-backend/api/index/detail/indexMovement?indexCode=995082'
const huazhengSource = (url: string) => url.startsWith(huazhengPrefix)
  && /^&startTime=(?:\d{8}&endTime=\d{8}|&endTime=)&displayReturnIndex=true$/.test(url.slice(huazhengPrefix.length))
const benchmarkSource = (value: unknown) => {
  const s = text(value)
  if (huazhengSource(s)) return s
  try {
    const url = new URL(s)
    if (url.protocol === 'https:' && url.host === 'www.csindex.com.cn' && !url.username && !url.password
      && url.pathname === '/csindex-home/perf/index-perf' && url.search && !url.hash) return s
  } catch { /* Invalid URLs are rejected below. */ }
  return invalid()
}
const row = shape({ ...navFields, share_code: code, share_name: text, parent_code: code, index_code: text,
  index_name: text, period, benchmark_basis: oneOf('CNY_GROSS_TOTAL_RETURN'),
  benchmark_code: nullable(text), benchmark_name: nullable(text),
  report_benchmark_return_pct: nullable(decimal), report_deviation_pp: nullable(decimal),
  status: oneOf('AVAILABLE', 'PENDING'), nav_return_pct: nullable(decimal),
  benchmark_return_pct: nullable(decimal), deviation_pp: nullable(decimal), reason: nullable(text),
  publication_date: nullable(day), source_url: nullable(source), observation_id: nullable(text),
  benchmark_source_url: nullable(benchmarkSource), benchmark_base_date: nullable(day), benchmark_end_date: nullable(day) })

export function decodeDividendReturns(value: unknown, expectedMode?: DividendBenchmarkMode) {
  const input = record(value)
  if (input.schema_version !== 'dividend-unified-return-v2' || input.deviation_unit !== 'PERCENTAGE_POINTS') return invalid()
  const benchmark_policy = mode(input.benchmark_policy)
  if (expectedMode !== undefined && benchmark_policy !== expectedMode) return invalid()
  const selected = period(input.period), rows = list(row)(input.rows), selectedBounds = bounds(input.bounds)
  const year = Number(selected.slice(0, 4)), annual = selected.endsWith('Y')
  const month = annual ? 0 : (Number(selected.slice(-1)) - 1) * 3
  const start = Date.UTC(year, month, 1), end = Date.UTC(annual ? year + 1 : year, annual ? 0 : month + 3, 1) - 86_400_000
  const iso = (time: number) => new Date(time).toISOString().slice(0, 10)
  if (selectedBounds.kind !== (annual ? 'ANNUAL' : 'QUARTERLY') || selectedBounds.start !== iso(start)
    || selectedBounds.base !== iso(start - 86_400_000) || selectedBounds.end !== iso(end)) return invalid()
  if (rows.length !== 149 || rows.some(r => r.period !== selected)) return invalid()
  const endpoint = (actual: string | null, target: string) => actual !== null
    && actual <= target && Date.parse(target) - Date.parse(actual) <= 14 * 86_400_000
  const seen = new Set<string>()
  for (const r of rows) {
    if (seen.has(r.share_code)) return invalid()
    seen.add(r.share_code)
    if (benchmark_policy === 'COMMON_TOTAL_RETURN' && r.benchmark_code !== null && r.benchmark_code !== 'H00922') return invalid()
    if (r.benchmark_code === 'T95082' && r.index_code !== 'HUAZHENG'
      || r.benchmark_source_url !== null && huazhengSource(r.benchmark_source_url) !== (r.benchmark_code === 'T95082')) return invalid()
    if (r.status === 'AVAILABLE' && (r.nav_return_pct === null || r.benchmark_return_pct === null
      || r.deviation_pp === null || r.reason !== null || r.source_url === null || r.publication_date === null
      || r.observation_id === null || !r.benchmark_code || !r.benchmark_name || r.benchmark_source_url === null
      || !endpoint(r.benchmark_base_date, selectedBounds.base) || !endpoint(r.benchmark_end_date, selectedBounds.end))
      || r.status === 'PENDING' && (r.deviation_pp !== null || !r.reason)) return invalid()
  }
  return { period: selected, bounds: selectedBounds, benchmark_policy, rows }
}
