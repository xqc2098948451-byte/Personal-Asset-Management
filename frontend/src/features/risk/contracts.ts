import { ApiError } from '../../api/client'
import { coverage, dataStatus, finding, inputDate, pagination, reference, riskStatus } from '../read/contracts'
import { bool, day, invalid, list, nullable, oneOf, record, shape, text } from '../read/decode'
import type { Decoded } from '../read/decode'
const ruleKey = shape({ module: text, rule_id: text, rule_version: text, scope: text })
const dataIssue = shape({ affected_rule_keys: list(ruleKey), data_status: dataStatus, dependency_id: text,
  input_dates: list(inputDate), provenance: list(reference), reason: text, reliable_for_rule: bool })
function currentFinding(value: unknown) {
  const row = finding(value)
  if (row.lifecycle !== 'CURRENT') return invalid()
  return row
}
function knownFinding(value: unknown) {
  const row = currentFinding(value)
  oneOf('RED', 'YELLOW', 'GREEN')(row.status)
  if (!row.applicable) return invalid()
  return row
}
function unknownFinding(value: unknown) {
  const row = currentFinding(value)
  if (row.status !== 'NOT_EVALUATED' || !row.applicable) return invalid()
  return row
}
function notApplicable(value: unknown) {
  const row = record(value), status = nullable(text)(row.status)
  const result = currentFinding({ ...row, status: status ?? 'NOT_APPLICABLE' })
  if (result.applicable || status !== null) return invalid()
  return { ...result, status }
}
export const currentData = shape({ current_or_resolved: oneOf('current'), assessment_id: text,
  investment_risk_status: riskStatus, data_status: dataStatus, worst_known_risk: nullable(oneOf('RED', 'YELLOW', 'GREEN')),
  evaluation_coverage: coverage, unknown_rules: list(unknownFinding), known_findings: list(knownFinding),
  not_applicable_rules: list(notApplicable), info_items: list(shape({ item_id: text, reason: text,
    input_dates: list(inputDate), provenance: list(reference) })), data_issues: list(dataIssue), reason: nullable(text), input_hash: text })
const resolvedEvent = shape({ id: text, previous_finding_id: text, previous_assessment_id: text,
  previous_run_id: text, previous_strategy_version_id: text, rule_id: text, rule_version: text,
  module: text, scope: text, finding, resolution_reason: oneOf('MARKET_RECOVERED', 'STRATEGY_SUPERSEDED'),
  resolved_at: text, created_at: text, new_assessment_id: text, new_run_id: text,
  new_strategy_version_id: text, valuation_date: day, calculated_at: text })
const resolvedEnvelope = shape({ schema_version: text, run_id: nullable(text), strategy_version_id: nullable(text),
  calculated_at: nullable(text), valuation_date: nullable(day), input_dates: list(inputDate),
  pagination, data: shape({ current_or_resolved: oneOf('resolved'), resolved_findings: list(resolvedEvent) }) })
export type Resolved = Decoded<typeof resolvedEnvelope>
export function readResolved(value: unknown, offset: number): Resolved {
  const result = resolvedEnvelope(value)
  if (result.schema_version !== 'risk-goal-read-v1' || result.run_id !== null || result.strategy_version_id !== null
    || result.pagination.limit !== 50 || result.pagination.offset !== offset
    || result.data.resolved_findings.length > 50) throw new ApiError(0, 'INVALID_RESPONSE')
  return result
}
