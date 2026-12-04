import { assetDelta } from '../read/daily-assets'
import { confirmation, holding } from '../read/assets'
import { expenseRecurrence, expenseStatus, fxRate, readMinor, withDefault } from '../finance/contracts'
import { dataStatus, metric } from '../read/contracts'
import { bool, day, decimal, integer, invalid, list, nullable, oneOf, period, record, shape, text } from '../read/decode'
import type { Decoder } from '../read/decode'

const optionalMinor = withDefault(nullable(readMinor), null)
export const fixedExpenseItem = (value: unknown) => {
  const item = shape({ id: withDefault(nullable(text), null), name: text, amount_minor: readMinor,
    remaining_minor: optionalMinor, paid_minor: optionalMinor,
    status: withDefault(nullable(expenseStatus), null), fx_missing: withDefault(bool, false),
  })(value)
  return { ...item, ...expenseRecurrence(value, item.amount_minor) }
}
const budget=shape({month:period,basis:oneOf('CONFIRMED','LEGACY_ESTIMATE','UNKNOWN'),
  items:list(fixedExpenseItem),total_minor:nullable(readMinor),
  remaining_fixed_minor:nullable(readMinor),remaining_dca_minor:nullable(readMinor),balance_minor:nullable(readMinor),
  available_minor:nullable(readMinor), fx_rate:fxRate, fx_missing:withDefault(bool,false),
  monthly_total_minor:optionalMinor, annual_due_total_minor:optionalMinor, annual_total_minor:optionalMinor,
  annual_monthly_equivalent_minor:optionalMinor, coverage_monthly_minor:optionalMinor,
  remaining_monthly_minor:optionalMinor, remaining_annual_due_minor:optionalMinor,
})

const position = shape({ position_id: text, revision_id: text, cash_kind: text, storage_label: nullable(text),
  as_of_date: day, amount: shape({ value: text, unit: text, scale: integer }),
})
const delta = shape({ name: text, before_minor: text, actual_minor: text, difference_minor: text, position_id: text })
export const calibrationContext = shape({ today: day, last_calibration_date: nullable(day), salary_day: nullable(integer),
  salary_in_balance: nullable(bool), salary_balance_month: withDefault(nullable(text), null), cash_positions: list(position),
  last_account_check: withDefault(nullable(shape({ date: day, rows: list(delta) })), null),
  fixed_expense_items: value => value == null ? [] : list(value => {
    const row = fixedExpenseItem(value)
    return { ...row, id: text(row.id) }
  })(value),
  fx_rate: fxRate, today_dca_deductions: withDefault(nullable(shape({ count: integer, total_minor: readMinor })), null),
})

export function remainingDcaBudget(value: unknown, month: string) {
  if (value == null) return undefined
  const row = record(record(value).months)[month]
  return row === undefined ? undefined : nullable(readMinor)(record(row).remaining_minor)
}

const uuid = (value: unknown) => typeof value === 'string' &&
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value) ? value : invalid()
const scaledInteger = (value: unknown) => typeof value === 'string' &&
  /^-?(?:0|[1-9]\d{0,19})$/.test(value) ? value : invalid()

function deductionEnvelope<T>(data: Decoder<T>) {
  return shape({ schema_version: oneOf('dca-deductions-v1'), request_id: text, data_generation: integer, data })
}

const bindingFields = { plan_id: uuid, cash_position_id: nullable(uuid) }
const deductionRecord = shape({
  id: uuid, plan_id: uuid, fund_code: text, cash_position_id: uuid, cash_account_name: text,
  deduction_date: day, amount_minor: scaledInteger,
  status: oneOf('PENDING_NAV', 'CONFIRMED', 'REVERSED', 'SKIPPED'),
  skip_reason: nullable(text), confirmation_nav_date: nullable(day),
  pending_reason: value => value === undefined ? null : nullable(text)(value),
  expected_confirmation_date: value => value === undefined ? null : nullable(day)(value),
  confirmed_date: withDefault(nullable(day), null),
  confirmed_units_micro: nullable(scaledInteger),
  net_amount_minor: nullable(scaledInteger), fee_minor: nullable(scaledInteger),
  created_at: text, reversed_at: nullable(text), reversible: bool,
})
export const dcaBindingResult = deductionEnvelope(shape(bindingFields))
export const dcaReversalResult = deductionEnvelope(deductionRecord)
export const dcaDeductions = deductionEnvelope(shape({
  plans: list(shape({ ...bindingFields, fund_code: text,
    frequency_kind: oneOf('DAILY', 'WORKDAY', 'WEEKLY', 'MONTHLY'), amount_minor: scaledInteger })),
  cash_accounts: list(shape({ id: uuid, name: text, cash_kind: text })),
  records: list(deductionRecord),
}))

const flow = shape({ schema_version: oneOf('cashflow-v1'), state: oneOf('READY', 'UNSET', 'UNAVAILABLE'),
  missing_reasons: list(text), balance: metric, monthly_income: metric, monthly_expense: metric,
  pending_investment: metric,
  last_check: nullable(shape({ as_of_date: day, actual: decimal, simulated: decimal, difference: decimal })),
  simulation_plan: nullable(shape({ as_of_date: day, amount: decimal })),
  simulation_plans: list(shape({ plan_id: text, plan_revision_id: text, amount: decimal, as_of_date: day, enabled: bool })),
  available_plans: list(shape({ plan_id: text, revision_id: text, fund_code: nullable(text), module: text,
    amount: decimal, active: bool, frequency_kind: text, effective_date: day })), pending_simulation_ids: list(text) })

const cashPosition = (value: unknown) => {
  const row = holding(value)
  if (row.module !== 'cash' || !['EMERGENCY', 'INVESTMENT', 'PENDING_ALLOCATION', 'FIXED_EXPENSE'].includes(row.classification)) return invalid()
  return row
}
export const cashData = shape({ previous_day_delta: assetDelta('cash'), total_cash: metric, emergency_cash: metric, investment_cash: metric,
  cash_budget:value=>value==null?null:budget(value),
  cashflow: value => value === undefined ? null : flow(value),
  pending_allocation_cash: metric, categories: list(cashPosition),
  monthly_fixed_expense: value => value === undefined ? null : metric(value),
  intended_asset: list(shape({ position_id: text, intended_asset: nullable(text) })), living_expense_coverage: metric,
  confirmation_date: list(confirmation), data_status: dataStatus,
  monthly_history: value => value === null ? null : invalid(), monthly_history_reason: text,
  emergency_in_strategic_denominator: bool })
