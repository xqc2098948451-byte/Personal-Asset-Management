import { convertMinorToCny, parseMinor, showMinor } from '../finance/contracts'
import type { expenseCadence, expenseCurrency, expenseStatus } from '../finance/contracts'

type ExpenseStatus = ReturnType<typeof expenseStatus>
type Recurrence = { cadence: ReturnType<typeof expenseCadence>; due_month: number | null }
type ExpenseAmount = { currency: ReturnType<typeof expenseCurrency>; original_amount_minor: number | string; amount_minor: number | string }

export function expensePaymentStatus(item: Recurrence, month: string, settled: boolean, paid: bigint): ExpenseStatus {
  if (settled) return 'PAID'
  if (item.cadence === 'MONTHLY') return paid > 0n ? 'PARTIAL' : 'UNPAID'
  const current = Number(month.slice(5))
  if (item.due_month === current) return 'DUE_THIS_MONTH'
  return item.due_month !== null && item.due_month < current ? 'OVERDUE' : 'UPCOMING'
}

export function expenseStatusLabel(item: Recurrence, status: ExpenseStatus) {
  if (status === 'PAID') return item.cadence === 'ANNUAL' ? '本年已付' : '已结清'
  return { PARTIAL: '部分已付', UNPAID: '未付', DUE_THIS_MONTH: '本月到期', OVERDUE: '已过期未付', UPCOMING: '待支付' }[status]
}

export function expenseAmountLabel(item: ExpenseAmount, fxMissing: boolean) {
  const cny = '¥' + showMinor(item.amount_minor)
  if (item.currency === 'CNY') return cny
  return '$' + showMinor(item.original_amount_minor) + (fxMissing ? ' · 暂用参考价 ' + cny : ' · 约 ' + cny)
}

export function referenceAmount(item: ExpenseAmount, rate?: string | null) {
  return convertMinorToCny(item.original_amount_minor, item.currency, rate) ?? BigInt(item.amount_minor)
}

export function parseMoneyInput(value: string): bigint | null {
  try { return BigInt(parseMinor(value.trim())) } catch { return null }
}
