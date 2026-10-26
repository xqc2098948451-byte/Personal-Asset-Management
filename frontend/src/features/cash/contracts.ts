import { confirmation, holding } from '../read/assets'
import { dataStatus, metric } from '../read/contracts'
import { bool, invalid, list, nullable, shape, text } from '../read/decode'

const cashPosition = (value: unknown) => {
  const row = holding(value)
  if (row.module !== 'cash' || !['EMERGENCY', 'INVESTMENT', 'PENDING_ALLOCATION'].includes(row.classification)) return invalid()
  return row
}
export const cashData = shape({ total_cash: metric, emergency_cash: metric, investment_cash: metric,
  pending_allocation_cash: metric, categories: list(cashPosition),
  intended_asset: list(shape({ position_id: text, intended_asset: nullable(text) })), living_expense_coverage: metric,
  confirmation_date: list(confirmation), data_status: dataStatus,
  monthly_history: value => value === null ? null : invalid(), monthly_history_reason: text,
  emergency_in_strategic_denominator: bool })
