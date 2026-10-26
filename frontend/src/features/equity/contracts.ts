import { bool, day, dictionary, list, nullable, record, shape, text } from '../read/decode'
import { constraint, deviation, metric, summaryFields, target, unavailable } from '../read/contracts'
import { dca, holdings } from '../read/assets'
export const equityData = shape({ market_value: metric, total_cost: metric, unrealized_pl: metric, unrealized_return: metric,
  current_weight: metric, bucket_weights: dictionary(metric), target_ranges: dictionary(target), target_range: target,
  deviations: list(deviation), holdings, dca_plans: list(dca), pending_allocation: holdings,
  execution_constraints: list(constraint), index_data: unavailable, ...summaryFields })
export const poolMember = shape({ share_code: text, parent_code: text, share_class: text, currency: text,
  target_index: text, manager_name: text, business_state: text, direct_sales_eligibility: text,
  direct_sales_evidence_basis: text, availability_evidence_basis: text, policy_id: nullable(text), policy_version: nullable(text),
  policy_effective_date: nullable(day), official_source_claim: bool, purchase_status: nullable(text), limit_text: nullable(text),
  limit_unit: nullable(text), effective_date: nullable(day), source_date: nullable(day), checked_at: nullable(text), fetched_at: nullable(text),
  purchase_status_reason: nullable(text), valuation_input_binding: shape({ universe_member: text,
    purchase_constraint_used_in_current_run: bool, purchase_constraint_identity: nullable(text) }) })
const poolBase = shape({ members: list(poolMember), coverage: shape({ state: text, complete: bool }),
  snapshot_version: nullable(text), manifest_hash: nullable(text), official_dates: list(shape({ share_code: text,
    field_group: text, document_date: nullable(day), effective_date: nullable(day), retrieved_at: nullable(text) })), evaluated_at: nullable(text),
  evaluated_at_reason: nullable(text), source_snapshot_created_at: nullable(text), valuation_input_binding: text })
export function poolData(value: unknown) {
  const base = poolBase(value), input = record(value)
  return { ...base, publication_version_date: base.snapshot_version === null ? null : day(input.publication_version_date),
    assessment_cutoff: base.snapshot_version === null ? null : day(input.assessment_cutoff),
    constraint_source: base.snapshot_version === null ? null : shape({ snapshot_version: nullable(text), manifest_hash: nullable(text),
      coverage: text, coverage_basis: nullable(text) })(input.constraint_source) }
}
export function eligibility(row: ReturnType<typeof poolMember>) {
  if (row.direct_sales_evidence_basis === 'OWNER_POLICY_DEFAULT') return 'V1 规则默认 · 非官网当前确认'
  if (row.official_source_claim && row.direct_sales_eligibility === 'ELIGIBLE') return '官方资料已确认直销资格'
  return '直销资格未决'
}
export function availability(row: ReturnType<typeof poolMember>) {
  const labels: Record<string, string> = { OFFICIAL_CURRENT_POSITIVE: '可申购 · 官网当前已确认',
    NO_CURRENT_RESTRICTION_PUBLISHED: '可申购 · 官网未见限购/暂停公告', OFFICIAL_CURRENT_SUSPENSION: '官网当前暂停 · 临时排除',
    OFFICIAL_PERSONAL_MANAGER_DIRECT_QUALIFICATION_EXCLUSION: '不合格 · 官方个人投资者直销资格排除' }
  return labels[row.availability_evidence_basis] ?? '当前可申购证据未决'
}
export function businessState(value: string) {
  const labels: Record<string, string> = { CURRENTLY_AVAILABLE: '当前可购', TEMPORARY_CURRENT_EXCLUSION: '临时排除', INELIGIBLE: '不合格' }
  return labels[value] ?? '未决'
}
