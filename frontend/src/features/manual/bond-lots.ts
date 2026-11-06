import { isBusinessDate } from './protocol-time'
import { copy, money } from './types'
import type { BondChange, BondPurchaseLot } from './types'

/** All account amount arithmetic stays in integer cents. */
export function cents(raw: string): bigint | null {
  if (raw.length > 128 || !/^\+?\d+(?:\.\d*)?$/.test(raw.trim())) return null
  const [whole, tail = ''] = raw.trim().replace(/^\+/, '').split('.')
  const fraction = tail.replace(/0+$/, '')
  if (fraction.length > 2) return null
  const amount = BigInt(whole! + fraction.padEnd(2, '0'))
  return amount <= 9223372036854775807n ? amount : null
}
export function centsText(value: bigint): string {
  return `${value / 100n}.${(value % 100n).toString().padStart(2, '0')}`.replace(/\.?0+$/, '')
}
export function historicalLots(lots: BondPurchaseLot[] | null | undefined, face: string, cost: string): BondPurchaseLot[] {
  return lots ? copy(lots) : [{ settlement_date: null, face_amount: money(face), total_cost: money(cost) }]
}
export function settlementError(date: string | undefined, asOf?: string): string | null {
  if (!date) return '请填写本次买入的真实结算日，不使用确认日代替。'
  if (!isBusinessDate(date)) return '结算日须为有效的 YYYY-MM-DD 日期。'
  if (asOf && date > asOf) return '结算日不能晚于事实截至日期。'
  return null
}
export function lotErrors(change: BondChange, asOf?: string): Record<string, string> {
  const lots = change.purchase_lots
  if (lots == null) return change.operation === 'CREATE' ? { purchase_lots: '新增债券持仓须填写真实结算日和买入批次。' } : {}
  if (!lots.length || lots.length > 128) return { purchase_lots: '买入批次须为1至128笔。' }
  let face = 0n, cost = 0n
  for (const [index, lot] of lots.entries()) {
    if (lot.settlement_date === null && change.operation === 'CREATE') return { purchase_lots: '新增债券持仓须填写真实结算日。' }
    if (lot.settlement_date !== null) {
      const error = settlementError(lot.settlement_date, asOf)
      if (error) return { purchase_lots: `批次${index + 1}：${error}` }
    }
    const f = cents(lot.face_amount.value), c = cents(lot.total_cost.value)
    if (f === null || c === null) return { purchase_lots: `批次${index + 1}面额和实付成本须为非负金额，最多2位小数，且不超出系统范围。` }
    face += f; cost += c
  }
  return face !== cents(change.quantity.face_amount.value) || cost !== cents(change.total_cost.value)
    ? { purchase_lots: '各批次面额和实付成本合计必须分别等于当前持仓面额和总成本。' } : {}
}
export function unknownRemainder(change: BondChange): BondPurchaseLot | null {
  let face = cents(change.quantity.face_amount.value), cost = cents(change.total_cost.value)
  if (face === null || cost === null) return null
  for (const lot of change.purchase_lots ?? []) {
    const f = cents(lot.face_amount.value), c = cents(lot.total_cost.value)
    if (f === null || c === null) return null
    face -= f; cost -= c
  }
  return face >= 0n && cost >= 0n && (face > 0n || cost > 0n)
    ? { settlement_date: null, face_amount: money(centsText(face)), total_cost: money(centsText(cost)) } : null
}
