import { bool, day, integer, invalid, list, nullable, oneOf, record, shape, text } from '../read/decode'

export const readMinor=(value:unknown):number|string=>typeof value==='number'&&Number.isSafeInteger(value)?value:
  typeof value==='string'&&/^-?(0|[1-9]\d{0,30})$/.test(value)?value:invalid()

export const installmentRow=shape({date:day,principal_minor:readMinor,interest_minor:readMinor})
export const installmentSchedule=shape({version:oneOf('MONTHLY_NOMINAL_HALF_UP_V1'),
  rule:oneOf('LEVEL_PAYMENT','LEVEL_PRINCIPAL','INTEREST_ONLY','CONTRACT'),opening_principal_minor:readMinor,
  annual_rate:nullable(text),rows:list(installmentRow)})
const legacyDebt=shape({id:text,name:text,principal_minor:nullable(readMinor),payment_minor:readMinor,first_due:day,count:integer,paid_count:integer})
export const debtDecoder=(v:unknown)=>({...legacyDebt(v),...(record(v).schedule===undefined?{}:{schedule:installmentSchedule(record(v).schedule)})})
export type Debt=ReturnType<typeof debtDecoder>
export const expenseItem=shape({id:text,name:text,amount_minor:readMinor,expense_event_ids:list(text),
  calibration_event_id:nullable(text),calibrated_paid_minor:readMinor})
export const expenseBudget=shape({month:text,items:list(expenseItem)})
const state=shape({as_of:day,liabilities_confirmed:bool,liabilities:list(debtDecoder),include_cash:bool,include_bonds:bool,
  salary_minor:nullable(readMinor),salary_day:nullable(integer),salary_in_balance:nullable(bool),
  salary_balance_month:value=>value===undefined?null:nullable(text)(value),monthly_dca_minor:nullable(readMinor),
  remaining_dca_minor:nullable(readMinor),remaining_dca_month:nullable(text)})
export const payloadDecoder=(v:unknown)=>({...state(v),...(record(v).expense_budget===undefined?{}:{expense_budget:expenseBudget(record(v).expense_budget)})})
type FinancialPayload = ReturnType<typeof payloadDecoder>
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
