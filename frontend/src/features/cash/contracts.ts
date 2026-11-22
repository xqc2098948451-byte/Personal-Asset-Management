import { confirmation, holding } from '../read/assets'
import { readMinor } from '../finance/contracts'
import { dataStatus, metric } from '../read/contracts'
import { bool, day, decimal, integer, invalid, list, nullable, oneOf, period, shape, text } from '../read/decode'

const budget=shape({month:period,basis:oneOf('CONFIRMED','LEGACY_ESTIMATE','UNKNOWN'),
  items:list(shape({name:text,amount_minor:readMinor,remaining_minor:readMinor})),total_minor:nullable(readMinor),
  remaining_fixed_minor:nullable(readMinor),remaining_dca_minor:nullable(readMinor),balance_minor:nullable(readMinor),
  available_minor:nullable(readMinor)})

export const cashCommandContext = shape({ schema_version: oneOf('cashflow-command-context-v1'), data_generation: integer,
  data: shape({ configured: bool, enabled_plan_ids: list(text), pending_simulation_ids: list(text),
    available_plans: list(shape({ plan_id: text, revision_id: text, fund_code: nullable(text), amount: decimal,
      active: bool, frequency_kind: text, effective_date: day })) }) })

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
export const cashData = shape({ total_cash: metric, emergency_cash: metric, investment_cash: metric,
  cash_budget:value=>value==null?null:budget(value),
  cashflow: value => value === undefined ? null : flow(value),
  pending_allocation_cash: metric, categories: list(cashPosition),
  monthly_fixed_expense: value => value === undefined ? null : metric(value),
  intended_asset: list(shape({ position_id: text, intended_asset: nullable(text) })), living_expense_coverage: metric,
  confirmation_date: list(confirmation), data_status: dataStatus,
  monthly_history: value => value === null ? null : invalid(), monthly_history_reason: text,
  emergency_in_strategic_denominator: bool })
