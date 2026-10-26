/** Display contracts; the server owns financial calculations and classifications. */
export type InvestmentRiskStatus = 'GREEN' | 'YELLOW' | 'RED' | 'NOT_EVALUATED'
export type DataStatus = 'FRESH' | 'STALE' | 'MISSING' | 'CONFLICT'
export type GoalPathStatus = 'AHEAD' | 'ON_TRACK' | 'BEHIND' | 'NOT_EVALUATED'

export interface DisplayReference { entity_type: string; id: string; version: number | null }
export interface ProvenanceDTO { source_kind: string; reference: DisplayReference }

export interface EvaluationCoverage {
  complete: boolean
  evaluable: number
  applicable: number
  unknown_rules: readonly { rule_id: string; label?: string; reason: string; critical: boolean }[]
}
export interface MetricDTO {
  value: string | null
  unit: string
  as_of_date: string | null
  data_status: DataStatus | null
  not_evaluated_reason: string | null
  provenance: readonly (ProvenanceDTO | DisplayReference)[]
}
export interface ChartData {
  title: string
  description: string
  unit: string
  dates: readonly string[]
  series: readonly { name: string; values: readonly (string | null)[] }[]
  provenance: readonly ProvenanceDTO[]
  basis: string
  strategy_version_ref: DisplayReference | null
}
