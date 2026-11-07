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
const row = shape({ share_code: code, share_name: text, parent_code: code, index_code: text,
  index_name: text, period, benchmark_basis: oneOf('OFFICIAL_FUND_REPORT_PERFORMANCE_TABLE_COLUMN_3'),
  status: oneOf('AVAILABLE', 'PENDING'), nav_return_pct: nullable(decimal),
  benchmark_return_pct: nullable(decimal), deviation_pp: nullable(decimal), reason: nullable(text),
  publication_date: nullable(day), source_url: nullable(source), observation_id: nullable(text) })

export function decodeDividendReturns(value: unknown) {
  const input = record(value)
  if (input.schema_version !== 'dividend-report-deviation-v1'
    || input.benchmark_policy !== 'PER_FUND_OFFICIAL_REPORT_COLUMN_3'
    || input.deviation_unit !== 'PERCENTAGE_POINTS') return invalid()
  const selected = period(input.period), rows = list(row)(input.rows)
  if (rows.length !== 149 || rows.some(r => r.period !== selected)) return invalid()
  const seen = new Set<string>()
  for (const r of rows) {
    if (seen.has(r.share_code)) return invalid()
    seen.add(r.share_code)
    if (r.status === 'AVAILABLE' && (r.nav_return_pct === null || r.benchmark_return_pct === null
      || r.deviation_pp === null || r.reason !== null || r.source_url === null || r.publication_date === null)
      || r.status === 'PENDING' && r.deviation_pp !== null) return invalid()
  }
  return { period: selected, rows }
}
