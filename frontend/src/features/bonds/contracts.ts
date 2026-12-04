import { assetDelta } from '../read/daily-assets'
import { bool, day, decimal, dictionary, invalid, json, list, nullable, oneOf, shape, text } from '../read/decode'
import { coverage, dataStatus, finding, metric, rebalance, riskStatus, unavailable } from '../read/contracts'
import { holdings } from '../read/assets'
function referenceMetric(key: string, unit: string, missingReason: string) {
  return (value: unknown) => {
    const result = metric(value === undefined ? { metric_key: key, value: null, unit, state: 'NOT_EVALUATED',
      as_of_date: null, input_dates: [], provenance: [], data_status: 'MISSING',
      data_status_reason: missingReason, not_evaluated_reason: missingReason } : value)
    if (result.metric_key !== key || ![unit, ...(unit === 'fraction' ? ['DECIMAL_RATE'] : [])].includes(result.unit)) return invalid()
    return result
  }
}
export const bondsData = shape({ previous_day_delta: assetDelta('bond'), data_status: (value: unknown) => value === undefined ? null : nullable(dataStatus)(value), holdings, face_amount: metric, total_cost: metric, market_value: metric,
  presentation: (value: unknown) => value === undefined ? null : shape({
    bands: list(shape({ key: text, proportion: metric })),
    positions: list(shape({ holding_id: text, code: text, duration_contribution: metric, dv01: metric, risk_share: metric })) })(value),
  cost_xirr: referenceMetric('bond_portfolio.cost_xirr','DECIMAL_RATE','COST_BASIS_UNRESOLVED'),
  portfolio_ytm: metric, modified_duration: metric, dv01: metric,
  weighted_benchmark: referenceMetric('bond_reference.weighted_ytm', 'fraction', 'YIELD_NO_COMPLETE_BUNDLE'),
  duration_target: referenceMetric('bond_reference.duration_target', 'years', 'DURATION_BOUNDS_UNSET'), maturity_structure: unavailable,
  duration_contribution: unavailable, dv01_contribution: unavailable,
  coverage, rebalance_assessment: rebalance, target_parameters: dictionary(shape({ type: text, unit: text, value: json })), cashflows: unavailable })
function priceSide(side: 'CLIENT_BUY' | 'CLIENT_SELL') {
  return shape({ value: nullable(decimal), unit: oneOf('CNY_PER_100_FACE'), side: oneOf(side), price_basis: oneOf('DIRTY'),
    currency: oneOf('CNY'), quote_id: nullable(text), snapshot_id: nullable(text), quote_date: nullable(day),
    availability: oneOf('CURRENT', 'FALLBACK', 'MISSING'), fallback_reason: nullable(text), used_in_current_run: bool,
    valuation_input_binding: oneOf('IN_CURRENT_RUN', 'NOT_IN_CURRENT_RUN'), fetched_at: nullable(text), not_evaluated_reason: nullable(text) })
}
const ytm = shape({ value: nullable(decimal), unit: oneOf('DECIMAL_RATE'), origin: oneOf('SYSTEM_CALCULATED'),
  status: oneOf('EVALUATED', 'NOT_EVALUATED'), reason: nullable(text), quote_id: nullable(text), quote_date: nullable(day), used_in_current_run: bool,
  modified_duration: (v: unknown) => v === undefined ? null : nullable(decimal)(v),
  dv01_per_100: (v: unknown) => v === undefined ? null : nullable(decimal)(v) })
export const quoteRow = shape({ instrument_code: text, name: text, type: text, coupon: nullable(decimal), coupon_unit: oneOf('PERCENT'),
  maturity: nullable(day), maturity_reason: nullable(text), maturity_contract_revision_id: nullable(text),
  remaining_maturity: nullable(text), remaining_maturity_reason: nullable(text),
  client_buy_price: priceSide('CLIENT_BUY'), client_sell_price: priceSide('CLIENT_SELL'), client_buy_ytm: ytm, client_sell_ytm: ytm,
  coverage: shape({ scope: text, available_sides: list(oneOf('CLIENT_BUY', 'CLIENT_SELL')), full_market_coverage: text }),
  data_status: nullable(dataStatus), data_status_reason: nullable(text), used_in_current_run: bool })
export const cashflowsData = shape({ cashflows: list(shape({ instrument_code: text, date: day, amount: metric, date_basis: text, received: bool })), coverage: text, status: text, reason: text,
  contract_revisions: list(shape({ instrument_code: text, contract_revision_id: text })), run_id: text, valuation_binding: text, unit: text })
export const bondRiskData = shape({ investment_risk_status: riskStatus, data_status: dataStatus, evaluation_coverage: coverage,
  unknown_rules: list(finding), known_findings: list(finding), worst_known_risk: nullable(oneOf('GREEN', 'YELLOW', 'RED')) })
