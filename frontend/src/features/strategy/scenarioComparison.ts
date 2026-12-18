import { readMinor, withDefault } from '../finance/contracts'
import { bool, day, invalid, list, nullable, oneOf, shape, text } from '../read/decode'
import { coverage } from './trialPlan'

export const names = {
  BASELINE:'基准', INCOME_INTERRUPTION:'收入中断', RATE_UP_150BP:'利率上升 150 bp',
  EQUITY_DRAWDOWN_40:'股票下跌 40%', COMBINED_WITH_DCA:'组合冲击 · 继续定投', COMBINED_PAUSE_DCA:'组合冲击 · 暂停定投',
} as const
const keys = Object.keys(names) as (keyof typeof names)[]
const optional = nullable(readMinor)
const shock = shape({
  holding_id:text, bond_code:text, status:oneOf('SKIPPED','REPRICED'), reason:nullable(text),
  quote_date:withDefault(nullable(day),null), delta_minor:withDefault(optional,null),
})
const row = shape({
  scenario:oneOf(...keys), personal_total_minor:readMinor, net_assets_minor:optional,
  strategic_base_minor:optional, cash_available_minor:optional, floor_shortfall_minor:optional,
  eligible_bond_minor:optional, coverage, caveats:list(nullable(text)), exclusions:list(text),
  rate_shock_details:list(shock),
})
const decode = shape({
  baseline_parity_ok:bool, parity_mismatches:list(text), interruption_end_date:day, scenarios:list(row),
})
export function decodeScenarios(raw:unknown) {
  const result = decode(raw)
  const rows = new Map(result.scenarios.map(item => [item.scenario,item]))
  if (rows.size !== keys.length || result.scenarios.length !== keys.length) invalid()
  return {...result, scenarios:keys.map(key => rows.get(key)!)}
}
