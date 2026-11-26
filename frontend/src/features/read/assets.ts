import { bool, day, decimal, list, nullable, oneOf, record, shape, text } from './decode'
import { metric, reference } from './contracts'
import { decodePurchaseTerms } from '../fund-fees/contracts'
export const confirmation = shape({ id: text, module: text, as_of_date: day, confirmed_at: text })
export const nav = shape({ value: nullable(decimal), unit: text, as_of_date: value => value == null ? null : day(value), reason: nullable(text),
  valuation_binding: oneOf('IN_CURRENT_RUN', 'NOT_IN_CURRENT_RUN') })
const holdingBase = shape({ module: oneOf('equity', 'gold', 'bond', 'cash'), asset_id: text, asset_code: nullable(text), holding_id: text,
  position_id: nullable(text), revision_id: text, revision_reference: reference, confirmation_id: text, confirmation,
  as_of_date: day, units: nullable(decimal), face_amount: nullable(decimal), amount: nullable(decimal), total_cost: nullable(decimal),
  unit: text, classification: text, intended_asset: nullable(text), archived: bool, valuation_binding: oneOf('IN_CURRENT_RUN'),
  pending_fields: shape({ kind: nullable(text), amount: nullable(decimal), units: nullable(decimal), attribution: nullable(text),
    included_in_cash: nullable(text), included_in_total_cost: nullable(text) }) })
export function holding(value: unknown) {
  const base = holdingBase(value), input = record(value)
  return { ...base, storage_label: base.module === 'cash' && input.storage_label !== undefined
    ? nullable(text)(input.storage_label) : null,
    planned_use: base.module === 'cash' && input.planned_use !== undefined
      ? nullable(text)(input.planned_use) : null,
    market_value: base.module === 'cash' ? null : metric(input.market_value),
    unrealized_pl: base.module === 'cash' ? null : metric(input.unrealized_pl),
    unrealized_return: base.module === 'cash' ? null : metric(input.unrealized_return),
    nav: ['gold', 'equity'].includes(base.module) && input.nav != null ? nav(input.nav) : null,
    ytm: base.module === 'bond' ? metric(input.ytm) : null,
    cost_xirr: base.module === 'bond' && input.cost_xirr != null ? metric(input.cost_xirr) : null,
    modified_duration: base.module === 'bond' ? metric(input.modified_duration) : null,
    dv01: base.module === 'bond' ? metric(input.dv01) : null,
    maturity_reason: base.module === 'bond' && input.maturity_reason != null ? text(input.maturity_reason) : null,
    maturity_date: base.module === 'bond' && input.maturity_date != null ? day(input.maturity_date) : null,
    bond_type: base.module === 'bond' && input.bond_type !== undefined ? nullable(text)(input.bond_type) : null }
}
export type Holding = ReturnType<typeof holding>
const dcaBase = shape({ holding_id: nullable(text), plan_id: text, revision_id: text, amount: decimal, unit: text,
  frequency_kind: oneOf('DAILY', 'WORKDAY', 'WEEKLY', 'MONTHLY'), active: bool, effective_date: day, as_of_date: day,
  confirmation, valuation_binding: oneOf('IN_CURRENT_RUN') })
export function dca(value: unknown) {
  const base = dcaBase(value), input = record(value)
  return { ...base, fund_code: input.fund_code === undefined ? null : nullable(text)(input.fund_code),
    purchase_terms: input.purchase_terms === undefined || input.purchase_terms === null ? undefined : decodePurchaseTerms(input.purchase_terms) }
}
export type Dca = ReturnType<typeof dca>
export const holdings = list(holding)
