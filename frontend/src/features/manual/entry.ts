/** Entry helpers only. The existing signed confirmation still stores units/face and cost. */
import type { ManualChange } from './types'

export type EntryInput = { kind: 'FUND_REPORTED_VALUE'; reportedValue: string; reportedProfit: string }
  | { kind: 'BOND_TRADE'; unitPrice: string }
export interface EntryCalculation {
  totalCost: string | null; faceAmount: string | null; referenceTotal: string | null
  difference: string | null; errors: Record<string, string>
}
const MAX = 9223372036854775807n
function text(integer: bigint, scale = 2): string {
  const digits = (integer < 0n ? -integer : integer).toString().padStart(scale + 1, '0')
  const fraction = digits.slice(-scale).replace(/0+$/, '')
  return (integer < 0n ? '-' : '') + digits.slice(0, -scale) + (fraction ? '.' + fraction : '')
}
export function calculateEntry(change: ManualChange, input: EntryInput): EntryCalculation {
  const result: EntryCalculation = { totalCost: null, faceAmount: null, referenceTotal: null, difference: null, errors: {} }
  function parse(key: string, label: string, raw: string, scale: number, signed = false): bigint | null {
    if (!raw.trim()) { result.errors[key] = `请填写${label}。`; return null }
    const match = /^([+-]?)(\d+)(?:\.(\d*))?$/.exec(raw.trim())
    if (raw.length > 128 || !match || (!signed && match[1] === '-')) {
      result.errors[key] = `${label}须为${signed ? '有效' : '非负'}十进制数${signed ? '，亏损填负数' : ''}。`; return null
    }
    const fraction = (match[3] ?? '').replace(/0+$/, '')
    if (fraction.length > scale) { result.errors[key] = `${label}最多保留${scale}位小数。`; return null }
    const integer = BigInt(match[2]! + fraction.padEnd(scale, '0'))
    if (integer > MAX) { result.errors[key] = `${label}超出系统可保存范围，请核对。`; return null }
    return match[1] === '-' ? -integer : integer
  }
  if ('units' in change && input.kind === 'FUND_REPORTED_VALUE') {
    parse('units', '已持有份额', change.units.value, 6)
    const value = parse('reportedValue', '基金总价/持仓市值', input.reportedValue, 2)
    const profit = parse('reportedProfit', '持仓收益', input.reportedProfit, 2, true)
    if (value !== null && profit !== null) {
      const cost = value - profit
      if (cost < 0n) result.errors.reportedProfit = '推算总成本为负，请核对基金总价与持仓收益是否属于同一笔持仓。'
      else if (cost > MAX) result.errors.reportedValue = '推算总成本超出系统可保存范围，请核对基金总价与持仓收益。'
      else result.totalCost = text(cost)
    }
  } else if ('quantity' in change && input.kind === 'BOND_TRADE') {
    const units = parse('units', '成交份额', change.quantity.basis === 'UNITS_CONVERSION' ? change.quantity.original_units.value : '', 6)
    const price = parse('unitPrice', '交易单价', input.unitPrice, 6)
    const total = parse('totalPrice', '交易总价', change.total_cost.value, 2)
    if (total !== null) result.totalCost = text(total)
    if (units !== null) {
      // Owner confirmed CNY100 face per share; preserve the existing exact face conversion.
      const numerator = units * 10000n
      if (numerator % 1000000n) result.errors.units = '成交份额无法精确换算为分单位的面额，请核对份额精度。'
      else if (numerator / 1000000n > MAX) result.errors.units = '换算后的债券面额超出系统可保存范围。'
      else result.faceAmount = text(numerator / 1000000n)
    }
    if (units !== null && price !== null) {
      // Display-only half-up rounding. The actual total is never replaced by this product.
      const reference = (units * price + 5000000000n) / 10000000000n
      result.referenceTotal = text(reference)
      if (total !== null) result.difference = text(total - reference)
    }
  }
  return result
}
