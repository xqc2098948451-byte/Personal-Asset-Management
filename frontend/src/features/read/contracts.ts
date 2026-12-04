import { overviewDelta, dailySeries } from './daily-assets'
import { snapshotMetadata } from './display-snapshot'
import type { DisplaySnapshot } from './display-snapshot'
import { bool, day, decimal, dictionary, integer, json, list, nullable, oneOf, shape, text } from './decode'
import type { Decoder, Decoded } from './decode'
import { ApiError } from '../../api/client'

export const dataStatus = oneOf('FRESH', 'STALE', 'MISSING', 'CONFLICT')
export const riskStatus = oneOf('GREEN', 'YELLOW', 'RED', 'NOT_EVALUATED')
export const reference = shape({ entity_type: text, id: text, version: nullable(integer) })
export const inputDate = shape({ kind: text, as_of_date: day, reference })
export const metric = shape({ metric_key: text, value: nullable(decimal), unit: text,
  state: oneOf('EVALUATED', 'NOT_EVALUATED'), as_of_date: nullable(day), input_dates: list(inputDate),
  provenance: list(reference), data_status: nullable(dataStatus), data_status_reason: nullable(text), not_evaluated_reason: nullable(text) })
export type Metric = Decoded<typeof metric>
export const target = shape({ lower: nullable(decimal), upper: nullable(decimal), lower_tolerance: nullable(decimal), upper_tolerance: nullable(decimal) })
export const coverage = shape({ complete: bool, total_current_rules: integer, applicable_rules: integer,
  evaluable_applicable_rules: integer, critical_unknown_rules: integer })
export const finding = shape({ definition: shape({ rule_id: text, rule_version: text, module: text, scope: text, critical: bool, unit: text }),
  strategy_version_ref: reference, lifecycle: text, applicable: bool, status: text, current: json, target: json,
  reason: nullable(text), missing_dependency_ids: list(text), input_dates: list(inputDate), provenance: list(reference), input_hash: text })
export type Finding = Decoded<typeof finding>
export const deviation = shape({ scope: text, status: text, reason: nullable(text), current: nullable(decimal), deviation: nullable(decimal), target })
export const constraint = shape({ code: text, channel: nullable(text), constraint_scope: nullable(text), identity: nullable(text),
  limit_text: nullable(text), limit_unit: nullable(text), reason: nullable(text), state: nullable(text),
  threshold_inclusive: (v: unknown) => v === undefined ? null : nullable(bool)(v),
  aggregation_codes: (v: unknown) => v === undefined ? null : nullable(list(text))(v) })
export const rebalance = shape({ assessment_only: bool, cashflows_received: bool, strategy_version_id: text,
  deviations: list(deviation), execution_constraints: list(constraint), funding_order: list(text), major_risks: list(json) })
export const summaryFields = { investment_risk_status: riskStatus, data_status: dataStatus, evaluation_coverage: coverage,
  unknown_rules: list(finding), known_findings: list(finding), worst_known_risk: nullable(oneOf('GREEN', 'YELLOW', 'RED')), rebalance_assessment: rebalance }
export const summary = shape(summaryFields)
export type Summary = Decoded<typeof summary>
export const pagination = shape({ limit: integer, offset: integer, count: integer })
export const envelopeFields = { schema_version: text, run_id: text, strategy_version_id: text, data_generation: integer,
  calculated_at: text, valuation_date: day, input_dates: list(inputDate) }
export function readEnvelope<T>(value: unknown, schema: string, decode: Decoder<T>) {
  const body = shape({ ...envelopeFields, data: decode })(value)
  if (body.schema_version !== schema || !body.run_id || !body.strategy_version_id) throw new ApiError(0, 'INVALID_RESPONSE')
  const snapshot = snapshotMetadata(value)
  return { ...body, snapshot }
}
export type Envelope<T> = { [K in keyof typeof envelopeFields]: Decoded<(typeof envelopeFields)[K]> } & { data: T; snapshot?: DisplaySnapshot | null }
export function sameRun(a: Pick<Envelope<unknown>, 'run_id' | 'strategy_version_id' | 'data_generation'>,
  b: Pick<Envelope<unknown>, 'run_id' | 'strategy_version_id' | 'data_generation'>): void {
  if (a.run_id !== b.run_id || a.strategy_version_id !== b.strategy_version_id || a.data_generation !== b.data_generation) throw new ApiError(0, 'INCONSISTENT_RUN')
}
export const unavailable = shape({ value: nullable(decimal), state: oneOf('NOT_EVALUATED'), reason: text })
export const overviewData = shape({ previous_day_delta: overviewDelta, daily_series: dailySeries, personal_total: metric, strategic_base: metric, equity: metric, bond: metric, gold: metric,
  net_assets: value => value === undefined ? null : metric(value),
  target_ranges: value => value === undefined ? {} : dictionary(target)(value),
  nav_disclosure_policy: value => value === undefined ? null : nullable(oneOf('nav-disclosure-not-assessed-v1'))(value),
  cash_balance: value => value === undefined ? null : metric(value),
  pending_investment: value => value === undefined ? null : metric(value),
  emergency_cash: metric, investment_cash: metric, pending_allocation_cash: metric, cash_total: metric,
  top_level_weights: shape({ equity: metric, bond: metric, gold: metric, cash: metric }), ...summaryFields })
export const assumptions = shape({ enabled: bool, target_age: nullable(integer), age_reference_age: nullable(integer),
  age_reference_date: nullable(day), target_date: nullable(day), currency: text, target_assets: nullable(decimal),
  monthly_living_expense: nullable(decimal), planning_return: nullable(decimal), annual_contribution: nullable(decimal) })
export const goalData = shape({ current_assets: metric, target_assets: metric, completion: metric,
  emergency_coverage_months: metric, remaining_years: metric, projected_assets: metric,
  path_status: oneOf('AHEAD', 'ON_TRACK', 'BEHIND', 'NOT_EVALUATED'), not_evaluated_reason: nullable(text),
  path_points: list(shape({ years: decimal, assets: metric })), planning_basis: text, assumptions,
  investment_risk_status: riskStatus, data_status: dataStatus, strategy_version_id: text, strategy_hash: text })
export type Goal = Decoded<typeof goalData>
export const metricMap = dictionary(metric)
