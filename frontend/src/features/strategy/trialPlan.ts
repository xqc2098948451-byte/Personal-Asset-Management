import { readMinor, withDefault } from '../finance/contracts'
import { bool, day, decimal, invalid, list, nullable, oneOf, period, record, shape, text } from '../read/decode'

const optionalMinor = withDefault(nullable(readMinor), null)
export const coverage = shape({
  horizon_end_date: withDefault(nullable(day), null),
  state: oneOf('READY','PARTIAL','UNAVAILABLE'), reason: nullable(text),
  earliest_shortfall_date: withDefault(nullable(day), null), earliest_shortfall_minor: optionalMinor,
  max_shortfall_minor: optionalMinor, lowest_intraday_minor: optionalMinor,
  first_unknown_month: withDefault(nullable(period), null),
  exclusions: list(oneOf('CASH_EXCLUDED','BONDS_EXCLUDED','BOND_BUY_CASHFLOWS_EXCLUDED')),
})
export const coverageComparison = withDefault(nullable(shape({
  baseline: coverage, after: coverage, cash_delta_minor: readMinor,
})), null)

const amount = (raw:unknown) => {
  const n = readMinor(raw)
  return BigInt(n) < 0n ? invalid() : n
}
const buckets = { sp500:amount, nasdaq100:amount, china_low_vol_dividend:amount }
const groups = { equity:amount, bond:amount, gold:amount }
const limits = shape({ sp500:withDefault(amount,0), nasdaq100:withDefault(amount,0) })
function stage(keys:typeof buckets | typeof groups) {
  const amounts = shape(keys)
  return shape({ deficits_minor:amounts, shares_minor:amounts, demand_minor:amount, budget_minor:amount })
}
const equityStage = withDefault(nullable(stage(buckets)),null)
const steps = shape({
  cash_total_minor:readMinor, floor_cash_minor:amount, tier1_gap_minor:amount, tactical_reserved_minor:amount,
  free_cash_minor:amount, budget_minor:amount, constraints_fresh:bool,
  savings_split:withDefault(nullable(shape({ top_up_minor:amount, tactical_minor:amount, strategic_minor:amount })),null),
  tactical_paused:withDefault(nullable(bool),null),
  allocation:shape({lower:stage(groups), midpoint:stage(groups)}),
  equity:shape({lower:equityStage, midpoint:equityStage, us_cap:withDefault(nullable(decimal),null),
    us_cap_room_minor:optionalMinor, before_cap_minor:withDefault(nullable(shape(buckets)),null) }),
  disabled_groups:list(oneOf('equity','bond','gold')), qdii_remaining_minor:limits,
  limit_conflicts:list(shape({reason:oneOf('FUND_BUCKET_CONFLICT'), codes:list(text), buckets:list(text)})),
})
const base = {
  mode:oneOf('EXISTING_CASH','HYPOTHETICAL_INFLOW'), hypothetical_inflow_minor:amount, parity_verified:nullable(bool),
}
const ready = shape({
  ...base, state:oneOf('READY'), steps, executable_minor:amount, handoff_executable_minor:amount,
  handoff_legs_minor:shape({...buckets, bond:amount, gold:amount, cash:readMinor}),
  plan:shape({buy_minor:shape(groups), equity_minor:shape(buckets), q1_minor:limits,
    unallocated_minor:amount, us_equity_capped:withDefault(bool,false)}),
})
const unavailable = shape({...base, state:oneOf('UNAVAILABLE'),
  reason:oneOf('CAPITAL_PLAN_MISMATCH','CAPITAL_PLAN_UNAVAILABLE','LEGACY_STRATEGY')})
export type ReadyPlan = ReturnType<typeof ready>
export type PlanOptions = { mode:ReadyPlan['mode']; inflow:string }
export const planPath = '/api/v1/portfolio/trial/plan/'
export function decodePlan(raw:unknown) {
  if (record(raw).state === 'UNAVAILABLE') return unavailable(raw)
  const data = ready(raw)
  const { cash, ...buys } = data.handoff_legs_minor
  const h = BigInt(data.hypothetical_inflow_minor), a = BigInt(data.handoff_executable_minor)
  const e = BigInt(data.executable_minor)
  const sum = (values:Record<string,string|number>) => Object.values(values).reduce<bigint>((s,v)=>s+BigInt(v),0n)
  if ((h === 0n) !== (data.mode === 'EXISTING_CASH') || (!h && !data.parity_verified) ||
    a > e || (e > 0n && !a) || sum(buys) !== a || BigInt(cash) !== h-a ||
    sum(data.plan.buy_minor) !== e || sum(data.plan.equity_minor) !== BigInt(data.plan.buy_minor.equity) ||
    e + sum(data.plan.q1_minor) + BigInt(data.plan.unallocated_minor) !== BigInt(data.steps.budget_minor)) invalid()
  return data
}
export function positiveMinor(input:string) {
  if (!/^[0-9]{1,16}(?:[.][0-9]{1,2})?$/.test(input)) return null
  const [whole, fraction=''] = input.split('.')
  return BigInt(whole+fraction.padEnd(2,'0')) || null
}
