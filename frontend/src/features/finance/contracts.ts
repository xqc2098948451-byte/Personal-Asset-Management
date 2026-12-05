import { bool, day, integer, invalid, list, nullable, oneOf, record, shape, text } from '../read/decode'
import type { CommandIntent } from '../commands/intent'
import type { ReadTransport } from '../read/resource'
import type { Decoder } from '../read/decode'

export const readMinor=(value:unknown):number|string=>typeof value==='number'&&Number.isSafeInteger(value)?value:
  typeof value==='string'&&/^-?(0|[1-9]\d{0,30})$/.test(value)?value:invalid()

export const installmentRow=shape({date:day,principal_minor:readMinor,interest_minor:readMinor})
export const installmentSchedule=shape({version:oneOf('MONTHLY_NOMINAL_HALF_UP_V1'),
  rule:oneOf('LEVEL_PAYMENT','LEVEL_PRINCIPAL','INTEREST_ONLY','CONTRACT'),opening_principal_minor:readMinor,
  annual_rate:nullable(text),rows:list(installmentRow)})
const legacyDebt=shape({id:text,name:text,principal_minor:nullable(readMinor),payment_minor:readMinor,first_due:day,count:integer,paid_count:integer})
function optionalAccount<K extends string>(raw: Record<string, unknown>, key: K): Partial<Record<K, string | null>> {
  return raw[key] === undefined ? {} : { [key]: nullable(text)(raw[key]) } as Record<K, string | null>
}
export const debtDecoder=(v:unknown)=>({...legacyDebt(v),...optionalAccount(record(v),'cash_position_id'),
  ...(record(v).schedule===undefined?{}:{schedule:installmentSchedule(record(v).schedule)})})
export type Debt=ReturnType<typeof debtDecoder>
export const withDefault = <T>(decode: Decoder<T>, fallback: T): Decoder<T> =>
  value => value === undefined ? fallback : decode(value)

export const expenseCadence = oneOf('MONTHLY', 'ANNUAL')
export const expenseCurrency = oneOf('CNY', 'USD')
export const expenseStatus = oneOf('UNPAID', 'PARTIAL', 'PAID', 'DUE_THIS_MONTH', 'OVERDUE', 'UPCOMING')
export const dueMonth = nullable((value: unknown) => {
  const month = integer(value)
  return month >= 1 && month <= 12 ? month : invalid()
})
export const fxRate = withDefault(nullable(shape({ pair: text, rate: text,
  as_of_date: withDefault(nullable(day), null), published_at: withDefault(nullable(text), null),
  stale: withDefault(bool, false),
})), null)

const expenseCore = shape({ id: text, name: text, amount_minor: readMinor,
  expense_event_ids: value => value === undefined ? [] : list(text)(value),
  calibration_event_id: withDefault(nullable(text), null), calibrated_paid_minor: withDefault(readMinor, 0),
})
const recurringFields = {
  cadence: withDefault(expenseCadence, 'MONTHLY'), currency: withDefault(expenseCurrency, 'CNY'),
  due_month: withDefault(dueMonth, null), settled: withDefault(bool, false),
}
export const expensePeriod = (cadence: ReturnType<typeof expenseCadence>, month: string) =>
  cadence === 'ANNUAL' ? month.slice(0, 4) : month

export function expensePaymentPeriod(item: ReturnType<typeof expenseCore> & { cadence: ReturnType<typeof expenseCadence> }, month: string) {
  return BigInt(item.calibrated_paid_minor) > 0n || item.expense_event_ids.length || item.calibration_event_id
    ? expensePeriod(item.cadence, month) : null
}

export const expenseRecurrence = (value: unknown, amount: number | string) => {
  const raw = record(value)
  return { ...shape(recurringFields)(raw),
    original_amount_minor: withDefault(readMinor, amount)(raw.original_amount_minor),
    paid_period: withDefault(nullable(text), null)(raw.paid_period),
  }
}
function storedExpenseItem(value: unknown, month: string) {
  const raw = record(value), core = { ...expenseCore(raw), ...optionalAccount(raw, 'cash_position_id') }
  if (!['cadence', 'currency', 'due_month', 'original_amount_minor', 'settled', 'paid_period'].some(key => key in raw)) return core
  const recurring = expenseRecurrence(raw, core.amount_minor)
  return { ...core, ...recurring, paid_period: raw.paid_period === undefined
    ? expensePaymentPeriod({ ...core, ...recurring }, month) : recurring.paid_period }
}
const storedExpenseBudget = (value: unknown) => {
  const raw = record(value), month = text(raw.month)
  return { month, items: list(item => storedExpenseItem(item, month))(raw.items) }
}
export const expenseItem = (value: unknown, month = '') => {
  const raw = record(value), core = expenseCore(raw), recurring = expenseRecurrence(raw, core.amount_minor)
  return { ...core, ...recurring, paid_period: raw.paid_period === undefined && month
    ? expensePaymentPeriod({ ...core, ...recurring }, month) : recurring.paid_period,
    ...optionalAccount(raw, 'cash_position_id'),
    ...shape({ paid_minor: withDefault(nullable(readMinor), null), remaining_minor: withDefault(nullable(readMinor), null),
      status: withDefault(nullable(expenseStatus), null), fx_missing: withDefault(bool, false) })(raw),
  }
}
export const expenseBudget = (value: unknown) => {
  const raw = record(value), month = text(raw.month)
  return { month, items: list(item => expenseItem(item, month))(raw.items) }
}
export const expenseReceipt = shape({ id: text, kind: text, date: day, label: nullable(text), amount_minor: readMinor })
const state=shape({as_of:day,liabilities_confirmed:bool,liabilities:list(debtDecoder),include_cash:bool,include_bonds:bool,
  salary_minor:nullable(readMinor),salary_day:nullable(integer),salary_in_balance:nullable(bool),
  salary_balance_month:value=>value===undefined?null:nullable(text)(value),monthly_dca_minor:nullable(readMinor),
  remaining_dca_minor:nullable(readMinor),remaining_dca_month:nullable(text)})
export const payloadDecoder=(v:unknown)=>({...state(v),...optionalAccount(record(v),'salary_cash_position_id'),
  ...(record(v).expense_budget===undefined?{}:{expense_budget:storedExpenseBudget(record(v).expense_budget)})})
type FinancialPayload = ReturnType<typeof payloadDecoder>
export const financialRevision = shape({ id: text, payload: payloadDecoder, content_hash: text })
export type FinancialIntent = CommandIntent<{ payload: FinancialPayload; base_revision: string | null; base_generation: number }>

export const financialStatePath = '/api/v1/finance/state/'
export async function readFinancialState(transport: ReadTransport) {
  return record(await transport.request(financialStatePath))
}
export function normalizedFinancialPayload(value: FinancialPayload) {
  const result = payloadDecoder(value)
  result.liabilities.sort((a, b) => a.id.localeCompare(b.id))
  return result
}

export async function verifySavedFinancialPayload(sent: FinancialPayload, saved: { id: string; content_hash: string; payload: FinancialPayload },
  readBack: () => Promise<unknown>) {
  const actual = normalizedFinancialPayload(saved.payload)
  const serialized = JSON.stringify(actual)
  if (serialized === JSON.stringify(sent)) return
  const month = sent.as_of.slice(0, 7)
  if (!sent.expense_budget || sent.expense_budget.month <= month || (actual.expense_budget && actual.expense_budget.month !== month)) {
    throw new Error('saved financial payload mismatch')
  }
  const expected = { ...sent }
  if (actual.expense_budget) expected.expense_budget = actual.expense_budget
  else delete expected.expense_budget
  if (serialized !== JSON.stringify(expected)) throw new Error('saved financial fields mismatch')
  const current = record(record(await readBack()).data)
  if (current.id !== saved.id || current.content_hash !== saved.content_hash
      || JSON.stringify(normalizedFinancialPayload(payloadDecoder(current.payload))) !== serialized) {
    throw new Error('corrected financial budget readback mismatch')
  }
}

export const newState=(today:string):ReturnType<typeof payloadDecoder>=>({as_of:today,liabilities_confirmed:false,
  liabilities:[],include_cash:true,include_bonds:true,salary_minor:null,salary_day:null,salary_in_balance:null,
  salary_balance_month:null,monthly_dca_minor:null,remaining_dca_minor:null,remaining_dca_month:today.slice(0,7)})
export function showMinor(value:number|string|bigint|null){
  if(value===null)return '待核验'
  const signed=BigInt(value),n=signed<0n?-signed:signed
  return (signed<0n?'-':'')+String(n/100n)+'.'+String(n%100n).padStart(2,'0')
}
export function parseMinor(value:string){
  if(!/^\d+(\.\d{1,2})?$/.test(value))throw new Error('金额精确到分')
  const [whole,fraction='']=value.split('.')
  const n=BigInt(whole!)*100n+BigInt(fraction.padEnd(2,'0'))
  if(n>9223372036854775807n)throw new Error('金额超出输入范围')
  return n>BigInt(Number.MAX_SAFE_INTEGER)?n.toString():Number(n)
}

/** Match Phase 1 ROUND_HALF_UP on nonnegative minor amounts. Missing rates stay unknown. */
export function convertMinorToCny(originalMinor: number | string | bigint, currency: ReturnType<typeof expenseCurrency>, rateStr?: string | null): bigint | null {
  const original = BigInt(originalMinor)
  if (original < 0n) return null
  if (currency === 'CNY') return original
  if (!rateStr || !/^\d{1,9}(?:\.\d{1,8})?$/.test(rateStr)) return null
  const [whole, fraction = ''] = rateStr.split('.')
  const rate = BigInt(whole + fraction)
  if (rate === 0n) return null
  const scale = 10n ** BigInt(fraction.length)
  return (2n * original * rate + scale) / (2n * scale)
}
