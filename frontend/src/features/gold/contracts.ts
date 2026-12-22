import { navFields } from '../read/pool-nav'
import { assetDelta } from '../read/daily-assets'
import { confirmation, dca, holding, nav } from '../read/assets'
import { coverage, dataStatus, finding, metric, riskStatus, target } from '../read/contracts'
import type { Finding } from '../read/contracts'
import { day, decimal, invalid, list, nullable, oneOf, shape, text } from '../read/decode'

export const goldPoolNav = {
  ...navFields,
  nav: nullable(shape({ unit_nav: decimal, cumulative_nav: nullable(decimal), as_of_date: day,
    currency: oneOf('CNY'), source_url: text, observed_at: text, observation_id: text })),
}

const pending = shape({ holding_id: text, kind: nullable(text), amount: nullable(decimal), units: nullable(decimal),
  attribution: nullable(text), included_in_cash: nullable(text), included_in_total_cost: nullable(text) })
const fund = (value: unknown) => {
  const row = holding(value)
  if (row.module !== 'gold') return invalid()
  return row
}
export const goldData = shape({ previous_day_delta: assetDelta('gold'), funds: list(fund), units: metric, total_cost: metric, market_value: metric,
  unrealized_pl: metric, unrealized_return: metric, current_weight: metric, target_range: target,
  dca_plans: list(dca), nav: list(value => ({ ...shape({ holding_id: text })(value), ...nav(value) })),
  nav_date: list(nullable(day)), data_status: dataStatus, last_confirmation: list(confirmation), pending_fields: list(pending) })

/** This is the persisted portfolio aggregate, not an aggregate of the filtered gold table. */
export const goldRiskData = shape({ current_or_resolved: oneOf('current'), investment_risk_status: riskStatus,
  data_status: dataStatus, worst_known_risk: nullable(oneOf('GREEN', 'YELLOW', 'RED')),
  evaluation_coverage: coverage, known_findings: list(finding), unknown_rules: list(finding), reason: nullable(text) })

export function goldFinding(row: Finding, holdingIds: readonly string[]): boolean {
  return row.definition.module.toLowerCase() === 'gold' || row.definition.scope === 'gold'
    || holdingIds.some(id => row.definition.scope === `holding_${id.replaceAll('-', '')}` || row.definition.scope === `holding_${id}`)
}
