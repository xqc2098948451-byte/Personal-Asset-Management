import type * as Wire from '../../api/generated'
import type { bondsData, quoteRow } from '../bonds/contracts'
import type { readQuotes } from '../bonds/quotes'
import type { cashData } from '../cash/contracts'
import type { equityData } from '../equity/contracts'
import type { goldData } from '../gold/contracts'
import type { dca, holding } from './assets'
import type { metric, overviewData, readEnvelope } from './contracts'

// These projections describe the decoder outputs, including fields stripped
// from the wire and compatibility defaults inserted for older responses.
type Replace<T, R> = Omit<T, keyof R> & R
type Present<T, K extends keyof T> = Omit<T, K> & Required<Pick<T, K>>
type Maybe<T> = T | null

type Metric = Omit<Wire.Metric, 'source_refs'>
type DecodeMetric<T> = T extends Wire.Metric ? Omit<T, 'source_refs'> : T
type MetricFields<T> = { [K in keyof T]: DecodeMetric<T[K]> }
type NullableFields<T> = { [K in keyof T]: Maybe<T[K]> }
type Unavailable = Replace<Wire.Unavailable, { value: Wire.Metric['value'] }>
type Constraint = Present<Wire.Constraint, 'threshold_inclusive' | 'aggregation_codes'>
type Deviation = Replace<Wire.Deviation, { target: Omit<Wire.DeviationTarget, 'unit'> }>
type Coverage = Omit<Wire.Coverage, 'current_rule_keys' | 'applicable_rule_keys' | 'evaluable_rule_keys'
  | 'unknown_rule_keys' | 'critical_unknown_rule_keys' | 'not_applicable_rule_keys'>
type Rebalance = Replace<Omit<Wire.Rebalance,
  'context_hash' | 'enabled' | 'cash_settings_enabled' | 'intended_attributions'>, {
    execution_constraints: Constraint[]; deviations: Deviation[]; major_risks: Wire.JsonValue[]
  }>
type Finding = Replace<Wire.Finding, { definition: Omit<Wire.RuleDefinition,
  'dependency_ids' | 'applicability' | 'applicability_reason'> }>
type SummaryFields = { unknown_rules: Finding[]; known_findings: Finding[]; rebalance_assessment: Rebalance; evaluation_coverage: Coverage }

type Nav = Omit<Wire.Nav, 'source_refs' | 'observation_id' | 'currency'>
type HoldingNav = Omit<Wire.HoldingNav, 'source_refs' | 'observation_id' | 'currency'>
type Holding = Replace<Omit<Wire.HoldingBase, 'data_status' | 'data_status_reason'>, {
  module: Wire.Holding['module']; pending_fields: Omit<Wire.PendingFields, 'automatic_amount'>
  nav: Maybe<Nav>
}> & NullableFields<MetricFields<Pick<Wire.FundHolding, 'market_value' | 'unrealized_pl' | 'unrealized_return'>>>
  & NullableFields<MetricFields<Pick<Wire.BondHolding, 'ytm' | 'cost_xirr' | 'modified_duration' | 'dv01'>>>
  & Pick<Wire.CashHolding, 'storage_label' | 'planned_use'>
  & Pick<Wire.BondHolding, 'maturity_date' | 'maturity_reason' | 'bond_type'>
type PurchaseTerms<T> = T extends { channel: 'OTHER'; official_summary: infer Summary }
  ? Omit<T, 'official_summary'> & { official_summary?: Summary }
  : T
type Dca = Replace<Wire.Dca, { purchase_terms: PurchaseTerms<Wire.Dca['purchase_terms']> }>

type Overview = Replace<Omit<MetricFields<Wire.OverviewData>, 'equity_bucket_weights' | 'valuation_date_vector'
  | 'goal_summary' | 'goal_summary_reason' | 'monthly_trend' | 'monthly_trend_reason'>, SummaryFields & {
    top_level_weights: MetricFields<Wire.OverviewData['top_level_weights']>
  } & NullableFields<MetricFields<Pick<Wire.OverviewData, 'net_assets' | 'cash_balance' | 'pending_investment'>>>>
type Equity = Replace<Omit<MetricFields<Wire.EquityData>, 'nav'>, SummaryFields & {
  bucket_weights: MetricFields<Wire.EquityData['bucket_weights']>; execution_constraints: Constraint[]; index_data: Unavailable
  holdings: Holding[]; pending_allocation: Holding[]; dca_plans: Dca[]; deviations: Deviation[]
}>
type Presentation = Replace<Wire.BondsData['presentation'], {
  bands: Array<MetricFields<Wire.BondsData['presentation']['bands'][number]>>
  positions: Array<MetricFields<Wire.BondsData['presentation']['positions'][number]>>
}>
type Bonds = Replace<Omit<MetricFields<Wire.BondsData>, 'data_date' | 'liquidity_status'>, {
  data_status: Maybe<Wire.DataStatus>; holdings: Holding[]; presentation: Maybe<Presentation>
  maturity_structure: Unavailable; duration_contribution: Unavailable; dv01_contribution: Unavailable
  rebalance_assessment: Rebalance; cashflows: Unavailable; coverage: Coverage
}>
type Gold = Replace<MetricFields<Wire.GoldData>, {
  funds: Holding[]; nav: HoldingNav[]; dca_plans: Dca[]
  pending_fields: Array<Omit<Wire.HoldingPendingFields, 'automatic_amount'>>
}>

type ExpenseItem = Required<Omit<Wire.CashExpenseItem, 'cash_position_id'>>
type FxRate = Required<Omit<Wire.FxRate, 'observation_id'>>
type Budget = Replace<Required<Wire.CashBudget>, { items: ExpenseItem[]; fx_rate: Maybe<FxRate> }>
type CashFlow = Replace<MetricFields<Wire.CashFlow>, {
  available_plans: Array<Replace<Omit<Wire.CashAvailablePlan, 'holding_id' | 'unit' | 'as_of_date'
    | 'confirmation' | 'purchase_terms' | 'valuation_binding'>, { module: string; frequency_kind: string }>>
}>
type Cash = Replace<MetricFields<Wire.CashData>, {
  categories: Holding[]; cash_budget: Maybe<Budget>; cashflow: Maybe<CashFlow>
  monthly_fixed_expense: Maybe<DecodeMetric<Wire.CashData['monthly_fixed_expense']>>
}>

type QuoteYield = Omit<Wire.QuoteYield, 'source_refs' | 'metric_snapshot_id' | 'reference_observed_at' | 'computed_at' | 'scope'>
type QuotePrice<T> = Replace<Omit<T, 'source_refs' | 'quote_timestamp'>, { side: Wire.BuyPrice['side'] | Wire.SellPrice['side'] }>
type Quote = Replace<Omit<Wire.QuoteRow, 'quote_date' | 'bank_code' | 'bank_name'>, {
  client_buy_price: QuotePrice<Wire.BuyPrice>; client_sell_price: QuotePrice<Wire.SellPrice>
  client_buy_ytm: QuoteYield; client_sell_ytm: QuoteYield
  coverage: Replace<Wire.QuoteRow['coverage'], { scope: string; full_market_coverage: string }>
}>
type Envelope<T> = Replace<Omit<Wire.Envelope, 'request_id' | 'display_snapshot'>, {
  schema_version: string; data: T; snapshot: Maybe<Wire.DisplaySnapshot>
}>
type Quotes = Envelope<Quote[]> & Pick<Wire.BondQuotesResponse, 'pagination'>

type Same<A, B> = [A, keyof A] extends [B, keyof B] ? [B, keyof B] extends [A, keyof A] ? true : false : false
type Assert<T extends true> = T

export type ReadContractChecks = [
  Assert<Same<ReturnType<typeof metric>, Metric>>,
  Assert<Same<ReturnType<typeof holding>, Holding>>,
  Assert<Same<ReturnType<typeof dca>, Dca>>,
  Assert<Same<ReturnType<typeof readEnvelope<unknown>>, Envelope<unknown>>>,
  Assert<Same<ReturnType<typeof overviewData>, Overview>>,
  Assert<Same<ReturnType<typeof equityData>, Equity>>,
  Assert<Same<ReturnType<typeof bondsData>, Bonds>>,
  Assert<Same<ReturnType<typeof goldData>, Gold>>,
  Assert<Same<ReturnType<typeof cashData>, Cash>>,
  Assert<Same<ReturnType<typeof quoteRow>, Quote>>,
  Assert<Same<Awaited<ReturnType<typeof readQuotes>>, Quotes>>,
]
