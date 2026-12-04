import { dailySeries } from '../read/daily-assets'
import { ApiError } from '../../api/client'
import { bool, day, decimal, dictionary, integer, json, list, nullable, oneOf, period, record, shape, text } from '../read/decode'
import type { Decoded, Decoder, Json } from '../read/decode'
import { constraint, coverage, dataStatus, finding, inputDate, pagination, reference, riskStatus, target } from '../read/contracts'

export const validId = (value: string) => /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value) && value !== '00000000-0000-0000-0000-000000000000'
const uuid = (value: unknown): string => { const result = text(value); if (!validId(result)) throw new ApiError(0, 'INVALID_RESPONSE'); return result }
const hash = (value: unknown): string => { const result = text(value); if (!/^[0-9a-f]{64}$/.test(result)) throw new ApiError(0, 'INVALID_RESPONSE'); return result }
export const strategy = shape({ id: uuid, content_hash: hash, created_at: text, effective_at: text, activated_at: text, activation_effective_at: text, activation_id: uuid, schema_version: integer })
const bindings = dictionary(nullable(strategy))
const kind = oneOf('SNAPSHOT', 'REPORT'), reportKind = oneOf('SEMIANNUAL', 'ANNUAL')
const fields = { artifact_kind: kind, artifact_id: uuid, original_hash: hash, manifest_hash: hash, coverage_status: oneOf('COMPLETE', 'INCOMPLETE'), strategy_bindings: bindings }
const meta = shape(fields)
const listSummary = shape({ valuation_date: nullable(day), personal_total: nullable(decimal),
  trend_metrics: dictionary(nullable(decimal)), data_status: nullable(dataStatus),
  investment_risk_status: nullable(riskStatus), missing_reasons: list(text) })
export function readListSummary(row: Record<string, unknown>) {
  return row.valuation_date === undefined || row.personal_total === undefined ? null : listSummary({
    trend_metrics: {}, data_status: null, investment_risk_status: null, missing_reasons: [], ...row,
  })
}
export function readIndex(value: unknown) {
  const body = shape({ schema_version: oneOf('history-read-v1'), data: list(record), pagination })(value)
  return { ...body, data: body.data.map(r => {
    const common = { ...meta(r), ...shape({ has_corrections: bool, amendment_count: integer, integrity_status: oneOf('VALID', 'INVALID') })(r),
      summary: readListSummary(r) }
    return common.artifact_kind === 'SNAPSHOT' ? { ...common, ...shape({ period, period_end: day, captured_at: text })(r), report_kind: null, report_start_period: null, report_end_period: null, created_at: null }
      : { ...common, ...shape({ report_kind: reportKind, report_start_period: period, report_end_period: period, created_at: text })(r), period: null, period_end: null, captured_at: null }
  }) }
}
export type HistoryItem = ReturnType<typeof readIndex>['data'][number]
/** Stored history uses canonical tagged dates, decimals and references. Unwrap only these tags. */
function canonical(value: Json): Json {
  if (value === null || typeof value !== 'object') return value
  if (Array.isArray(value)) return value.map(canonical)
  const keys = Object.keys(value)
  if (keys.length === 1 && ['$date', '$decimal', '$ref'].includes(keys[0]!)) return canonical(value[keys[0]!]!)
  return Object.fromEntries(Object.entries(value).map(([key, child]) => [key, canonical(child)]))
}
// Decode canonical evidence per frozen record, including the full legacy response.
const frozenJson = (value: unknown) => canonical(json(value))
const frozen = <T>(decode: Decoder<T>): Decoder<T> => value => decode(frozenJson(value))
const historicMetric = frozen(shape({ metric_key: text, value: nullable(decimal), unit: text, state: oneOf('EVALUATED', 'NOT_EVALUATED'), as_of_date: nullable(day), not_evaluated_reason: nullable(text), input_dates: list(inputDate), provenance: list(reference), input_hash: hash, calculator_version: text }))
const notApplicable = (value: unknown) => { const row = record(value); return finding({ ...row, status: row.status === null ? 'NOT_APPLICABLE' : text(row.status) }) }
const assessment = shape({ investment_risk_status: riskStatus, data_status: dataStatus, worst_known_risk: nullable(oneOf('GREEN', 'YELLOW', 'RED')), coverage,
  known_findings: list(frozen(finding)), unknown_rules: list(frozen(finding)), not_applicable_rules: list(frozen(notApplicable)), info_items: list(frozenJson) })
const rebalance = shape({ strategy_version_id: uuid, assessment_only: bool, cashflows_received: bool,
  deviations: list(frozen(shape({ scope: text, status: nullable(text), reason: nullable(text), current: nullable(decimal), deviation: nullable(decimal), target }))),
  funding_order: list(text), execution_constraints: list(frozen(constraint)), major_risks: list(frozenJson) })
export const snapshot = shape({ period, period_end: day, captured_at: text, strategy: nullable(strategy), coverage_status: oneOf('COMPLETE', 'INCOMPLETE'), missing_reasons: list(text), data_status: dataStatus, investment_risk_status: riskStatus,
  accounts: list(shape({ module: text, confirmed_at: text, reference, data: frozenJson })), confirmations: list(shape({ id: uuid, module: text, as_of_date: day, confirmed_at: text, source_kind: text })),
  publication: nullable(shape({ run_id: uuid, valuation_date: day, valuation_at: text, metrics: list(historicMetric), coverage, risk_assessment: assessment, rebalance_assessment: rebalance })) })
export type Snapshot = Decoded<typeof snapshot>
const report = shape({ report_kind: reportKind, report_start_period: period, report_end_period: period, created_at: text, coverage_status: oneOf('COMPLETE', 'INCOMPLETE'), expected_periods: list(period), expected_snapshot_count: integer, present_snapshot_count: integer,
  missing_periods: list(period), incomplete_snapshot_periods: list(period), reasons: list(text), attribution: oneOf('NO_INVESTMENT_RETURN_ATTRIBUTION'), strategy_bindings_by_period: bindings,
  periods: dictionary(shape({ period, snapshot_id: uuid, snapshot_manifest_hash: hash, snapshot_payload_hash: hash, snapshot_amendment_id: nullable(uuid), snapshot_amendment_hash: nullable(hash), snapshot_coverage_status: text, strategy: nullable(strategy), frozen_payload: snapshot })) })
export type Report = Decoded<typeof report>
export const amendment = shape({ id: uuid, previous_amendment_id: nullable(uuid), correction_run_id: uuid, corrected_at: text, reason: text, manifest_hash: hash, original_value_hash: hash, corrected_payload_hash: hash })
export type Amendment = Decoded<typeof amendment>
export type Mode = 'ORIGINAL' | 'CURRENT_CORRECTED_VIEW'
const reviewAmounts = shape({ opening: nullable(decimal), closing: nullable(decimal), change: nullable(decimal) })
const optionalReviewAmounts = (value: unknown) => value == null ? null : reviewAmounts(value)
const review = frozen(shape({
  daily_series: dailySeries,
  opening_period: period, closing_period: period, opening_date: nullable(day), closing_date: nullable(day),
  movement_after: day, opening_hash: nullable(hash), assets: list(shape({
    scope: oneOf('equity','bond','gold','cash'), opening: nullable(decimal), closing: nullable(decimal),
    change: nullable(decimal), strategy_weight: nullable(decimal), target: nullable(target), status: nullable(text),
  })), cash_movements: nullable(dictionary(decimal)), unexplained_cash_change: nullable(decimal),
  pending_investment: optionalReviewAmounts, simulated_pending_investment: optionalReviewAmounts,
  cash_reconciliation: optionalReviewAmounts,
  totals: shape({ gross: shape({ closing: nullable(decimal), change: nullable(decimal) }), net: shape({ closing: nullable(decimal), change: nullable(decimal) }) }),
  liabilities: nullable(list(shape({ name: text, first_due: day, paid: integer, periods: integer, principal: nullable(decimal) }))),
}))
export function readDetail(value: unknown, expected: HistoryItem, mode: Mode, offset: number) {
  const { data: raw } = shape({ schema_version: oneOf('history-read-v1'), data: record })(value)
  const body = shape({ ...fields, mode: oneOf('ORIGINAL', 'CURRENT_CORRECTED_VIEW'), effective_hash: nullable(hash), integrity_status: oneOf('VALID', 'INVALID'), integrity_reason: nullable(text), replay_availability: oneOf('AVAILABLE', 'UNAVAILABLE'), evidence_availability: oneOf('AVAILABLE', 'UNAVAILABLE', 'NOT_REQUIRED'),
    correction_scope: nullable(oneOf('EXPLICIT_VERIFIABLE_CORRECTION_INPUT')), calculation_reproduced: bool, amendment_chain: list(amendment), amendment_pagination: pagination })(raw)
  const orig = record(raw.original)
  if (body.artifact_id !== expected.artifact_id || body.artifact_kind !== expected.artifact_kind || body.mode !== mode || body.original_hash !== expected.original_hash
    || JSON.stringify(body.strategy_bindings) !== JSON.stringify(expected.strategy_bindings)
    || orig.original_hash !== body.original_hash || orig.artifact_id !== body.artifact_id || orig.artifact_kind !== body.artifact_kind || body.amendment_pagination.offset !== offset
    || (mode === 'ORIGINAL' && body.effective_hash !== null && body.effective_hash !== body.original_hash)) throw new ApiError(0, 'INVALID_RESPONSE')
  const decode = body.artifact_kind === 'SNAPSHOT' ? snapshot : report
  const periodReview = raw.period_review == null ? null : review(raw.period_review)
  const effective = raw.effective === null ? null : decode(raw.effective)
  const sharedPayload = orig.payload_matches_effective === true
  if (sharedPayload && (mode !== 'ORIGINAL' || body.integrity_status !== 'VALID' || !periodReview || !effective
    || orig.payload !== null || body.effective_hash !== body.original_hash)) throw new ApiError(0, 'INVALID_RESPONSE')
  const original = sharedPayload && effective ? effective : decode(orig.payload)
  for (const payload of sharedPayload ? [original] : [original, effective]) {
    if (!payload) continue
    if ('period' in payload) {
      if (payload.period !== expected.period || JSON.stringify(payload.strategy) !== JSON.stringify(body.strategy_bindings[payload.period])) throw new ApiError(0, 'INVALID_RESPONSE')
    } else {
      if (payload.report_kind !== expected.report_kind || payload.report_start_period !== expected.report_start_period || payload.report_end_period !== expected.report_end_period) throw new ApiError(0, 'INVALID_RESPONSE')
      for (const [p, source] of Object.entries(payload.periods)) if (source.period !== p || source.frozen_payload.period !== p || JSON.stringify(source.strategy) !== JSON.stringify(payload.strategy_bindings_by_period[p]) || JSON.stringify(source.frozen_payload.strategy) !== JSON.stringify(source.strategy)) throw new ApiError(0, 'INVALID_RESPONSE')
    }
  }
  if (body.integrity_status === 'VALID' && effective === null) throw new ApiError(0, 'INVALID_RESPONSE')
  return { ...body, original, effective, review: periodReview }
}
export type Detail = ReturnType<typeof readDetail>
export type Correction = { entity_type: 'cash_position' | 'holding' | 'bond_holding' | 'dca_plan'; revision_id: string; field: 'amount_minor' | 'units_scaled' | 'total_cost_minor' | 'face_amount_minor' }
export type CorrectionRequest = { base_latest_amendment_id: string | null; reason: string; requires_recompute: boolean } & ({ corrections: Correction[] } | { snapshot_amendment_ids: string[]; include_new_snapshots: boolean })
const previewData = shape({ owner_id: integer, artifact_kind: kind, artifact_id: uuid, base_latest_amendment_id: nullable(uuid), original_effective_view_hash: hash, original_strategy_bindings: json,
  preview_hash: hash, corrected_payload_hash: hash, manifest_hash: hash, correction_input_hash: hash, corrected_at: text, reason: text, status: oneOf('READY', 'RECOMPUTE_UNAVAILABLE'),
  correction_scope: oneOf('EXPLICIT_VERIFIABLE_CORRECTION_INPUT'), calculation_reproduced: oneOfFalse, calculator_versions: json, rule_versions: json,
  correction_version: oneOf('wu023-verified-facts-v1'), schema_version: oneOf('wu023-correction-v1'), canonicalization_version: oneOf('sorted-ascii-json-v1'), hash_algorithm_version: oneOf('sha256-v1'),
  original_schema_version: oneOf('wu022-snapshot-v1', 'wu023-report-v1'), domain_token: text, challenge: text, challenge_expires_at: text })
function oneOfFalse(value: unknown): false { if (value !== false) throw new ApiError(0, 'INVALID_RESPONSE'); return false }
export type Preview = Decoded<typeof previewData>
export function readPreview(value: unknown, selected: HistoryItem, request: CorrectionRequest, baseHash: string): Preview {
  const result = shape({ schema_version: oneOf('history-read-v1'), data: previewData })(value).data
  if (result.artifact_kind !== selected.artifact_kind || result.artifact_id !== selected.artifact_id || result.reason !== request.reason || result.base_latest_amendment_id !== request.base_latest_amendment_id || result.original_effective_view_hash !== baseHash || JSON.stringify(bindings(result.original_strategy_bindings)) !== JSON.stringify(selected.strategy_bindings) || !result.domain_token || !result.challenge || !Number.isFinite(Date.parse(result.challenge_expires_at))) throw new ApiError(0, 'INVALID_RESPONSE')
  return result
}
export function readCommit(value: unknown, selected: HistoryItem, preview: Preview) {
  const result = shape({ schema_version: oneOf('history-read-v1'), replayed: bool, data: shape({ id: uuid, artifact_kind: kind, artifact_id: uuid, corrected_payload_hash: hash, manifest_hash: hash, corrected_at: text, reason: text }) })(value)
  if (result.data.artifact_id !== selected.artifact_id || result.data.artifact_kind !== selected.artifact_kind || result.data.corrected_payload_hash !== preview.corrected_payload_hash || result.data.manifest_hash !== preview.manifest_hash) throw new ApiError(0, 'INVALID_RESPONSE')
  return result
}
