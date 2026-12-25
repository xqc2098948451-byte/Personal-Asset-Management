import { ApiError } from '../../api/client'
import { pagination, readEnvelope, sameRun } from '../read/contracts'
import { record } from '../read/decode'
import type { ReadTransport } from '../read/resource'
import { cashflowsData } from './contracts'

export async function readCashflows(client: ReadTransport, bond: Parameters<typeof sameRun>[0]) {
  async function readPage(offset: number) {
    const raw = await client.request(`/api/v1/bonds/cashflows/?limit=50&offset=${offset}`)
    const result = readEnvelope(raw, 'asset-read-v1', cashflowsData)
    const position = pagination(record(raw).pagination)
    if (result.snapshot && result.snapshot.state !== 'CURRENT') throw new ApiError(0, 'INCONSISTENT_RUN')
    sameRun(bond, result)
    if (position.count > 20000 || position.offset !== offset || position.limit !== 50
      || result.data.cashflows.length !== Math.min(50, position.count - offset)) throw new Error('INVALID_CASHFLOW_PAGE')
    return { result, count: position.count }
  }
  const { result: first, count } = await readPage(0)
  const rows = [...first.data.cashflows]
  while (rows.length < count) {
    const size = Math.min(4, Math.ceil((count - rows.length) / 50))
    const batch = await Promise.all(Array.from({ length: size }, (_, i) => readPage(rows.length + i * 50)))
    for (const next of batch) {
      if (next.result.snapshot?.version !== first.snapshot?.version || next.result.snapshot?.state !== first.snapshot?.state)
        throw new ApiError(0, 'INCONSISTENT_RUN')
      if (next.count !== count) throw new Error('INCONSISTENT_CASHFLOW_PAGE')
      rows.push(...next.result.data.cashflows)
    }
  }
  return { ...first, data: { ...first.data, cashflows: rows } }
}
