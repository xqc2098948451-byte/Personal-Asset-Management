import { day, decimal, integer, invalid, list, nullable, oneOf, shape, text } from '../read/decode'

const identity = [
  ['SP500', 'equity', 'POINTS', 'quote.eastmoney.com'],
  ['NASDAQ100', 'equity', 'POINTS', 'quote.eastmoney.com'],
  ['SGE_AU9999', 'gold', 'CNY_PER_GRAM', 'www.sge.com.cn'],
  ['XAU_CFD', 'gold', 'USD_PER_TROY_OUNCE', 'finance.sina.com.cn'],
]
const item = shape({ key: text, name: text, group: oneOf('equity', 'gold'),
  unit: oneOf('POINTS', 'CNY_PER_GRAM', 'USD_PER_TROY_OUNCE'), source: text, source_url: text,
  status: oneOf('AVAILABLE', 'STALE', 'MISSING', 'AWAITING_ACCESS'), issue: nullable(text),
  close: nullable(decimal), change: nullable(decimal), change_percent: nullable(decimal),
  business_date: nullable(day), captured_at: nullable(text), request_count: integer })
const envelope = shape({ schema_version: text, data: shape({ evaluated_at: text, items: list(item) }) })

export function decodeReferences(value: unknown) {
  const result = envelope(value)
  if (result.schema_version !== 'daily-market-references-v2' || result.data.items.length !== 4) return invalid()
  result.data.items.forEach((row, index) => {
    const pin = identity[index]!
    let url: URL
    try { url = new URL(row.source_url) } catch { return invalid() }
    const legacy = index < 2 && row.source_url === `https://fred.stlouisfed.org/series/${row.key}`
    if (row.key !== pin[0] || row.group !== pin[1] || row.unit !== pin[2]
      || url.protocol !== 'https:' || (!legacy && url.hostname !== pin[3]) || url.username || url.password || url.port
      || row.request_count > 2) return invalid()
    if (row.key === 'XAU_CFD' && (row.source_url !== 'https://finance.sina.com.cn/futures/quotes/XAU.shtml'
      || !row.name.includes('CFD') || !row.source.includes('CFD'))) return invalid()
    if (row.status === 'AWAITING_ACCESS' || (row.status === 'MISSING') !== (row.close === null)
      || (row.close !== null && (row.business_date === null || row.captured_at === null))) return invalid()
  })
  return result.data
}
