import { ApiError } from '../../api/client'
import { decodeProductSummary } from '../fund-fees/contracts'
import type { ReadTransport } from '../read/resource'
import type { poolMember } from './contracts'

export type FeeOrder = 'DEFAULT' | 'ASC' | 'DESC'
type Member = ReturnType<typeof poolMember>
type FeeRates = Record<string, string | null>

/** One per-view queue also bounds requests while changing index ranges. */
export function createPoolFeeReader(client: ReadTransport) {
  const waiting: Array<() => void> = []
  let active = 0
  async function acquire() {
    if (active < 4) { active++; return }
    await new Promise<void>(resolve => waiting.push(resolve))
  }
  function release() {
    const next = waiting.shift()
    if (next) next()
    else active--
  }
  return async function readPoolFeeRates(members: Member[], current = () => true) {
    const rates: FeeRates = {}, failed: string[] = []
    let index = 0, stopped = false
    async function worker() {
      while (!stopped && current()) {
        const row = members[index++]
        if (!row) return
        await acquire()
        try {
          if (stopped || !current()) return
          const result = decodeProductSummary(await client.request(
            `/api/v1/fund-product-summary/?code=${encodeURIComponent(row.share_code)}`), row.share_code)
          rates[row.share_code] = result.summary?.comprehensive_rate ?? null
        } catch (cause) {
          if (cause instanceof ApiError && ['AUTH_REQUIRED', 'SESSION_EXPIRED', 'OWNER_REQUIRED'].includes(cause.code)) {
            stopped = true
            throw cause
          }
          rates[row.share_code] = null
          failed.push(row.share_code)
        } finally { release() }
      }
    }
    await Promise.all(Array.from({ length: Math.min(4, members.length) }, worker))
    return { rates, failed }
  }
}

export function sortPoolByFee<T extends { share_code: string }>(members: T[], rates: FeeRates, order: FeeOrder): T[] {
  if (order === 'DEFAULT') return members
  return [...members].sort((left, right) => {
    const a = rates[left.share_code], b = rates[right.share_code]
    if (a == null || b == null) return a == null ? (b == null ? 0 : 1) : -1
    // The contract bounds rates to 0–100 with eight decimal places. Compare
    // the actual numeric values, not their display strings or rounded labels.
    return (Number(a) - Number(b)) * (order === 'ASC' ? 1 : -1)
  })
}
