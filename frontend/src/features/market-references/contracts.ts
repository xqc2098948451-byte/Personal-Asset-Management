import { day, decimal, integer, invalid, list, nullable, oneOf, shape, text } from '../read/decode'

const identity = [
  ['SP500', 'equity', 'POINTS', 'fred.stlouisfed.org'],
  ['NASDAQ100', 'equity', 'POINTS', 'fred.stlouisfed.org'],
  ['SGE_AU9999', 'gold', 'CNY_PER_GRAM', 'www.sge.com.cn'],
  ['LBMA_GOLD_PM', 'gold', 'USD_PER_TROY_OUNCE', 'www.lbma.org.uk'],
]
const item = shape({ key: text, name: text, group: oneOf('equity', 'gold'),
  unit: oneOf('POINTS', 'CNY_PER_GRAM', 'USD_PER_TROY_OUNCE'), source: text, source_url: text,
  status: oneOf('AVAILABLE', 'STALE', 'MISSING', 'AWAITING_ACCESS'), issue: nullable(text),
  close: nullable(decimal), change: nullable(decimal), change_percent: nullable(decimal),
  business_date: nullable(day), captured_at: nullable(text), request_count: integer })
const envelope = shape({ schema_version: text, data: shape({ evaluated_at: text, items: list(item) }) })

export function decodeReferences(value: unknown) {
  const result = envelope(value)
  if (result.schema_version !== 'daily-market-references-v1' || result.data.items.length !== 4) return invalid()
  result.data.items.forEach((row, index) => {
    const pin = identity[index]!
    let url: URL
    try { url = new URL(row.source_url) } catch { return invalid() }
    if (row.key !== pin[0] || row.group !== pin[1] || row.unit !== pin[2]
      || url.protocol !== 'https:' || url.hostname !== pin[3] || url.username || url.password || url.port
      || row.request_count > 2) return invalid()
    if (row.key === 'LBMA_GOLD_PM') {
      if (row.status !== 'AWAITING_ACCESS' || row.close !== null || row.change !== null
        || row.change_percent !== null || row.business_date !== null || row.captured_at !== null || row.request_count !== 0) return invalid()
    } else if (row.status === 'AWAITING_ACCESS' || (row.status === 'MISSING') !== (row.close === null)
      || (row.close !== null && (row.business_date === null || row.captured_at === null))) return invalid()
  })
  return result.data
}
