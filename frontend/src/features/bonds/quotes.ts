import { ApiError } from '../../api/client'
import { bondBankOptions, defaultBondBank, type BondBankCode } from '../../api/bond-banks'
import { pagination, readEnvelope, sameRun } from '../read/contracts'
import { list, record, type Decoder } from '../read/decode'
import { useResource, type ReadTransport } from '../read/resource'
import { bankQuoteRow, quoteRow } from './contracts'

export const bondTypes = [{ value: 'TREASURY', name: '国债' }, { value: 'LOCAL_GOVERNMENT', name: '地方政府债' },
  { value: 'CDB', name: '国家开发银行债' }, { value: 'ADBC', name: '农业发展银行债' }, { value: 'EXIMBANK', name: '进出口银行债' }]
export const bondTypeFilters = [{ value: 'ALL', name: '全部类型' }, ...bondTypes]
export const bondBankFilters = [{ value: 'ALL', name: '全部银行' }, ...bondBankOptions]
export const bondTypeName = (value: string) => bondTypes.find(t => t.value === value)?.name ?? value
type Quote = ReturnType<typeof quoteRow> & { bank_code?: BondBankCode }
async function readQuotePages<T extends Quote>(client: ReadTransport, decode: Decoder<T>, bank: BondBankCode | 'ALL') {
  async function readPage(offset: number) {
    const selector = bank === defaultBondBank ? '' : `&bank_code=${bank}`
    const raw = await client.request(`/api/v1/bonds/quotes/?limit=50&offset=${offset}${selector}`)
    const result = { ...readEnvelope(raw, 'asset-read-v1', list(decode)), pagination: pagination(record(raw).pagination) }
    if (result.snapshot && result.snapshot.state !== 'CURRENT') throw new ApiError(0, 'INCONSISTENT_RUN')
    if (result.pagination.offset !== offset || result.pagination.limit !== 50 || result.pagination.count > (bank === 'ALL' ? 6000 : 1000)
      || (bank !== 'ALL' && result.data.some(row => (row.bank_code ?? defaultBondBank) !== bank))
      || result.data.length !== Math.min(50, result.pagination.count - offset)) throw new ApiError(0, 'INVALID_RESPONSE')
    return result
  }
  const first = await readPage(0), data = [...first.data]
  while (data.length < first.pagination.count) {
    const size = Math.min(4, Math.ceil((first.pagination.count - data.length) / 50))
    const batch = await Promise.all(Array.from({ length: size }, (_, i) => readPage(data.length + i * 50)))
    for (const next of batch) {
      sameRun(first, next)
      if (next.snapshot?.version !== first.snapshot?.version || next.snapshot?.state !== first.snapshot?.state)
        throw new ApiError(0, 'INCONSISTENT_RUN')
      if (next.pagination.count !== first.pagination.count) throw new ApiError(0, 'INCONSISTENT_RUN')
      data.push(...next.data)
    }
  }
  if (new Set(data.map(r => `${r.instrument_code}:${r.bank_code}`)).size !== data.length) throw new ApiError(0, 'INVALID_RESPONSE')
  return { ...first, data }
}

export const readQuotes = (client: ReadTransport) => readQuotePages(client, quoteRow, defaultBondBank)
export const readBankQuotes = (client: ReadTransport, bank: BondBankCode | 'ALL') => readQuotePages(client, bankQuoteRow, bank)

export function useBondQuotes(transport: ReadTransport, bank = (): BondBankCode | 'ALL' | null => defaultBondBank) {
  return useResource(async () => {
    const selected = bank()
    return selected ? readBankQuotes(transport, selected) : null
  }, {
    key: () => bank() ? `bonds:bank-quotes:${bank()}` : '', transport,
  })
}

/** Exact signed decimal comparison, including yields differing beyond Number precision. */
export function compareYield(left: string, right: string) {
  const parts = (value: string) => { const [whole = '0', fraction = ''] = value.replace('-', '').split('.'); return { whole, fraction, negative: value.startsWith('-') } }
  const a = parts(left), b = parts(right), scale = Math.max(a.fraction.length, b.fraction.length)
  const n = BigInt(a.whole + a.fraction.padEnd(scale, '0')) * (a.negative ? -1n : 1n)
  const m = BigInt(b.whole + b.fraction.padEnd(scale, '0')) * (b.negative ? -1n : 1n)
  return n < m ? -1 : n > m ? 1 : 0
}

/** SOURCE05 bare numeric remaining term is years; textual year/month/day stays presentation-only. */
export function remainingYears(value: string | null): number | null {
  if (value === null) return null
  if (/^\d+(?:\.\d+)?$/.test(value)) return Number(value)
  const match = /^(?:(\d+(?:\.\d+)?)年)?(?:(\d+)个?月)?(?:(\d+)天)?$/.exec(value.replace(/\s/g, ''))
  if (!match || !match.slice(1).some(v => v !== undefined)) return null
  return Number(match[1] ?? 0) + Number(match[2] ?? 0) / 12 + Number(match[3] ?? 0) / 365
}

export function filterQuotes<T extends Quote>(rows: T[], type: string, term: string, sort: string) {
  const selected = rows.filter(row => {
    const years = remainingYears(row.remaining_maturity)
    const matches = term === 'ALL' || (term === 'UNKNOWN' ? years === null : years !== null && (
      term === 'UP_TO_ONE' ? years <= 1 : term === 'ONE_TO_THREE' ? years > 1 && years <= 3 :
        term === 'THREE_TO_FIVE' ? years > 3 && years <= 5 : term === 'FIVE_TO_SEVEN' ? years > 5 && years <= 7 :
          term === 'SEVEN_TO_TEN' ? years > 7 && years <= 10 : term === 'FIVE_TO_TEN' ? years > 5 && years <= 10 : years > 10))
    return (type === 'ALL' || row.type === type) && matches
  })
  return selected.sort((a, b) => {
    if (sort === 'BUY_ASC' || sort === 'BUY_DESC' || sort === 'DV01_ASC' || sort === 'DV01_DESC') {
      const field = sort.startsWith('DV01_') ? 'dv01_per_100' : 'value'
      const x = a.client_buy_ytm[field], y = b.client_buy_ytm[field]
      if (x === null || y === null) { if (x !== y) return x === null ? 1 : -1 }
      else { const order = compareYield(x, y) * (sort.endsWith('DESC') ? -1 : 1); if (order) return order }
    }
    return a.instrument_code.localeCompare(b.instrument_code) || (a.bank_code ?? defaultBondBank).localeCompare(b.bank_code ?? defaultBondBank)
  })
}
