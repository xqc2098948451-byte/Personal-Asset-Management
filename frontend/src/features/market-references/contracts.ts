import { bool, day, decimal, integer, invalid, list, nullable, oneOf, record, shape, text } from '../read/decode'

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
const intradayItem = shape({ key: text, name: text, group: oneOf('equity', 'gold'),
  unit: oneOf('POINTS', 'CNY_PER_GRAM', 'USD_PER_TROY_OUNCE'), source: text, source_url: text,
  status: oneOf('AVAILABLE', 'STALE', 'MISSING'), issue: nullable(text),
  price: nullable(decimal), change: nullable(decimal), change_percent: nullable(decimal),
  source_at: nullable(text), source_date: nullable(day), captured_at: nullable(text),
  precision: oneOf('SECOND', 'DAY'), delayed: bool, quote_kind: oneOf('INTRADAY', 'DAILY_CLOSE'),
  market_state: oneOf('OPEN', 'CLOSED'), request_count: integer })
const intradayEnvelope = shape({ schema_version: text, data: shape({ evaluated_at: text, items: list(intradayItem) }) })

function decodeIntraday(value: unknown) {
  const result = intradayEnvelope(value)
  if (result.data.items.length !== 4) return invalid()
  result.data.items.forEach((row, index) => {
    const pin = identity[index]!
    const expectedUrl = ['https://quote.eastmoney.com/gb/zsSPX.html', 'https://quote.eastmoney.com/gb/zsNDX100.html',
      'https://www.sge.com.cn/sjzx/yshqbg', 'https://finance.sina.com.cn/futures/quotes/XAU.shtml'][index]
    const sinaUrl = ['https://stock.finance.sina.com.cn/usstock/quotes/.INX.html', 'https://stock.finance.sina.com.cn/usstock/quotes/.NDX.html'][index]
    if (row.key !== pin[0] || row.group !== pin[1] || row.unit !== pin[2]
      || (row.source_url !== expectedUrl && !(row.quote_kind === 'INTRADAY' && row.source_url === sinaUrl))
      || row.request_count > 48 || (row.status === 'MISSING') !== (row.price === null)
      || (row.price !== null && (row.source_date === null || row.captured_at === null))) return invalid()
    if (row.key === 'XAU_CFD' && (!row.name.includes('CFD') || !row.source.includes('CFD'))) return invalid()
    if ((row.precision === 'DAY') !== (row.source_at === null) || row.delayed !== (index === 2)
      || (row.source_at !== null && !Number.isFinite(Date.parse(row.source_at)))
      || (row.captured_at !== null && !Number.isFinite(Date.parse(row.captured_at)))
      || (row.quote_kind === 'INTRADAY' && index === 2 && (row.change !== null || row.change_percent !== null))) return invalid()
  })
  return { ...result.data, items: result.data.items.map(row => ({ ...row, close: row.price, business_date: row.source_date })) }
}

export function decodeReferences(value: unknown) {
  if (record(value).schema_version === 'intraday-market-references-v1') return decodeIntraday(value)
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
  return { ...result.data, items: result.data.items.map(row => ({ ...row, price: row.close,
    source_at: null as string | null, source_date: row.business_date, precision: 'DAY' as const,
    delayed: false, quote_kind: 'DAILY_CLOSE' as const, market_state: 'CLOSED' as const })) }
}
