import { describe, expect, it } from 'vitest'
import { clone, fixtureTransport } from '../../../tests/fixtures/read'
import { quotedBonds } from '../../../tests/fixtures/bond-quotes'
import { compareYield, filterQuotes, readQuotes, remainingYears } from './quotes'
import { quoteRow } from './contracts'

describe('bounded complete quote reads and exact ordering', () => {
  it('reads later API pages before filtering, and rejects changing totals or duplicate identities', async () => {
    const first = quotedBonds(), second = quotedBonds()
    first.data = Array.from({ length: 50 }, (_, i) => ({ ...clone(first.data[0]!), instrument_code: `S${i}` }))
    first.pagination.count = 51
    second.data[0]!.instrument_code = 'LAST'; second.data[0]!.type = 'CDB'
    second.pagination = { limit: 50, offset: 50, count: 51 }
    const transport = fixtureTransport({ '/api/v1/bonds/quotes/?limit=50&offset=0': first, '/api/v1/bonds/quotes/?limit=50&offset=50': second })
    expect(filterQuotes((await readQuotes(transport)).data, 'CDB', 'ALL', 'CODE')).toHaveLength(1)
    second.pagination.count = 52; await expect(readQuotes(transport)).rejects.toThrow()
    second.pagination.count = 51; second.data[0]!.instrument_code = 'S0'; await expect(readQuotes(transport)).rejects.toThrow()
  })
  it.each([['0.030000000000000001', '0.030000000000000002', -1], ['-0.01', '0', -1], ['0.0100', '0.01', 0]])('compares %s and %s exactly', (a, b, expected) => {
    expect(compareYield(a as string, b as string)).toBe(expected)
  })
  it.each([['9.5000', 9.5], ['1年6个月', 1.5], ['30天', 30 / 365], ['', null], ['待披露', null]])('recognises bounded source term %s', (term, expected) => {
    expect(remainingYears(term as string)).toBe(expected)
  })
  it('keeps missing yields last for both ascending and descending order', () => {
    const rows = quotedBonds().data.map(quoteRow), missing = clone(rows[0]!)
    missing.instrument_code = 'A'; missing.client_buy_ytm.value = null
    for (const sort of ['BUY_ASC', 'BUY_DESC']) expect(filterQuotes([missing, ...rows], 'ALL', 'ALL', sort).at(-1)!.instrument_code).toBe('A')
  })
})
