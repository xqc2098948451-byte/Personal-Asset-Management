import { ApiError } from '../../api/client'
import { bool, day, decimal, integer, invalid, list, nullable, oneOf, period, record, shape, text } from '../read/decode'
import type { Decoder, Decoded } from '../read/decode'
import { bondQuoteScopes, bondQuoteSources } from './bond-collection'

// Only named operational fields are admitted. No raw configuration object reaches a template.
const identity: Decoder<string> = value => typeof value === 'string' && /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/.test(value) ? value : invalid()
const appVersion: Decoder<string> = value => typeof value === 'string' && /^v\d+\.\d+\.\d+$/.test(value) ? value : invalid()
const category: Decoder<string> = value => typeof value === 'string' && /^[A-Z][A-Z0-9_]{0,63}$/.test(value) ? value : invalid()
const laneReason: Decoder<string> = value => typeof value === 'string'
  && (/^[A-Z][A-Z0-9_]{0,63}$/.test(value) || /^CALENDAR_REVISION_UNRESOLVED:[A-Za-z0-9_@.,-]{1,128}$/.test(value))
  ? value : invalid()
const timestamp: Decoder<string> = value => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value) && Number.isFinite(Date.parse(value)) ? value : invalid()
const timezone: Decoder<string> = value => typeof value === 'string' && /^[A-Za-z_+-]+(?:\/[A-Za-z_+-]+){0,2}$/.test(value) ? value : invalid()
const time: Decoder<string> = value => typeof value === 'string' && /^\d{2}:\d{2}:\d{2}$/.test(value) ? value : invalid()
const milliseconds: Decoder<number> = value => typeof value === 'number' && value >= 0 && Number.isFinite(value) ? value : invalid()
const optional = <T>(decode: Decoder<T>): Decoder<T | null> => value => value === undefined || value === null ? null : decode(value)
function withSummary<T extends object, K extends 'error_summary' | 'detail'>(decode: Decoder<T>, key: K, maximum: number):
  Decoder<T & Partial<Record<K, string>>> {
  return value => {
    const fields: Partial<Record<K, string>> = {}
    const input = record(value)[key]
    if (input != null) {
      const summary = text(input)
      if (!summary || /[\r\n\u0085\u2028\u2029]/.test(summary) || [...summary].length > maximum) return invalid()
      fields[key] = summary
    }
    return { ...decode(value), ...fields }
  }
}
function namedMap<const K extends string, T>(keys: readonly K[], decode: Decoder<T>): Decoder<Partial<Record<K, T>>> {
  return value => { const row = record(value), result: Partial<Record<K, T>> = {}
    for (const key of keys) if (Object.hasOwn(row, key)) result[key] = decode(row[key])
    return result }
}
export const kinds = ['nav', 'fx', 'index', 'gold', 'quote', 'constraint', 'metadata_status'] as const
const statuses = oneOf('HEALTHY', 'UNKNOWN', 'DEGRADED', 'PARTIAL', 'RUNNING', 'SUCCEEDED', 'FAILED', 'SKIPPED', 'QUEUED', 'NOT_AVAILABLE')
const sourceStatuses = oneOf('HEALTHY', 'UNKNOWN', 'DEGRADED', 'PARTIAL', 'RUNNING', 'SUCCEEDED', 'FAILED', 'SKIPPED', 'QUEUED', 'NOT_AVAILABLE', 'STALE', 'DISABLED', 'NEVER_RUN')
const stateFields = { status: statuses, reason: nullable(category) }
const policyConfig = shape({ version: identity, observation_days: integer, raw_body_days: integer, superseded_universe_days: integer,
  timezone, calendar: oneOf('GREGORIAN_CALENDAR_DAYS'), date_basis: oneOf('as_of_date'), cadence: oneOf('DAILY', 'WEEKLY', 'MONTHLY'),
  batch_size: nullable(integer), runtime_budget_seconds: nullable(integer), maintenance_threshold_bytes: nullable(integer),
  observation_overrides: nullable(namedMap(kinds, integer)) })
const policy = shape({ ...stateFields, policy_id: nullable(identity), config: nullable(policyConfig) })
const counts = { candidates: nullable(integer), deleted_observations: nullable(integer), pruned_bodies: nullable(integer),
  pruned_bytes: nullable(integer), protected: nullable(integer), skipped: nullable(integer) }
const categories: Decoder<Record<string, number | null>> = value => Object.fromEntries(Object.entries(record(value)).map(([key, item]) => [category(key), nullable(integer)(item)]))
const checkpointFields = { policy_id: nullable(identity), policy_version: nullable(identity), run_started_at: nullable(timestamp),
  phase: nullable(oneOf('observation', 'body', 'complete')), cutoffs: nullable(namedMap([...kinds, 'body'], day)),
  protected_skipped_reasons: nullable(categories), reason: nullable(category), pending_body: bool }
const checkpoint = shape(checkpointFields)
const retention = shape({ ...stateFields, counts: shape(counts), current_policy: policy,
  last_run: nullable(shape({ run_id: identity, status: statuses, scheduled_slot: timestamp, started_at: nullable(timestamp),
    finished_at: nullable(timestamp), error_category: nullable(category), ...checkpointFields, ...counts,
    checkpoint_summary: checkpoint, failure_reason: nullable(category), enabled: nullable(bool) })) })
const sourceValidation = shape({ record_id: identity, recorded_at: timestamp, access_success: bool, parse_success: bool,
  validation_status: category, new_data_date: nullable(day) })
const collectionOutcomes = ['ARCHIVED_ACCEPTED', 'UNCHANGED_RECONFIRMED', 'PUBLISHED', 'PARTIAL', 'FAILED', 'SKIPPED'] as const
const collectionSources = ['SOURCE01', 'SOURCE02', 'SOURCE03', 'SOURCE04', ...bondQuoteSources, 'SOURCE06'] as const
const runId: Decoder<string> = value => typeof value === 'string'
  && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(value) ? value : invalid()
const attribution = { producer_job_key: optional(identity), evidence_run_id: optional(runId), observed_at: optional(timestamp) }
const confirmedCollection = shape({ ...stateFields, sources: list(shape({ ...stateFields,
  ...attribution, source_id: oneOf(...collectionSources),
  scope: oneOf('FUND_CNY_NAV', 'FUND_METADATA', 'NO_ADMITTED_LIVE_PRODUCER', 'DAILY_CLOSE_DISPLAY_ONLY', 'INTRADAY_REFERENCE_DISPLAY_ONLY', 'FUND_PURCHASE_CONSTRAINTS', ...bondQuoteScopes, 'BOND_CONTRACTS'),
  latest_job_status: optional(category), latest_job_error_category: optional(category),
  latest_job_started_at: optional(timestamp), latest_job_finished_at: optional(timestamp),
  expected_count: nullable(integer), enabled: nullable(bool), enabled_at: nullable(timestamp), last_attempt_at: nullable(timestamp),
  checked_at: nullable(timestamp), captured_at: nullable(timestamp), last_outcome: nullable(oneOf(...collectionOutcomes)),
  business_dates: list(day), item_count: nullable(integer), publication_count: nullable(integer),
  counts: nullable(shape({ requested: integer, received: integer, published: integer, failed: integer })),
  item_status_counts: nullable(namedMap(collectionOutcomes, integer)), timezone, active_start: nullable(time), active_end: nullable(time),
  min_interval_seconds: nullable(integer), max_opportunities_per_day: nullable(integer),
})) })
const weightedYield = shape({ status: oneOf('HEALTHY', 'DEGRADED', 'UNKNOWN'), reason: nullable(category),
  source_key: oneOf('UDR015_CLOSING_YIELD'), last_attempt_at: nullable(timestamp), last_outcome: nullable(category),
  request_count: nullable(integer), business_date: nullable(day), last_success_at: nullable(timestamp),
  latest_capture: optional(shape({ business_date: day, retained_count: integer, expected_count: integer,
    curves: list(shape({ curve_id: oneOf('CYCC000', 'CYCC021', 'CYCC023', 'CYCC024', 'CYCC84A'),
      failure: nullable(category), tenors: list(shape({ months: integer, source_percent: nullable(decimal), reason: nullable(category) })) })) })) })
const confirmation = shape({ ...stateFields, confirmation_id: nullable(identity), period: nullable(period),
  as_of_date: nullable(day), confirmed_at: nullable(timestamp), source_kind: nullable(category) })
const productSummaryItem = shape({ code: text, ...stateFields, origin: oneOf('EID_STORED', 'VERIFIED_PACKAGED', 'UNAVAILABLE'),
  last_attempt_at: nullable(timestamp), checked_at: nullable(timestamp), captured_at: nullable(timestamp),
  publication_date: nullable(day), verified_on: nullable(day), comprehensive_rate: nullable(decimal),
  issues: optional(list(category)) })
const maintenanceFields = { ...stateFields, event: nullable(oneOf('MANUAL_MAINTENANCE', 'RELEASE', 'RECOVERY')),
  release_ref: nullable(identity), occurred_at: nullable(timestamp) }
const maintenance = shape(maintenanceFields)
const softwareRelease = shape({ ...maintenanceFields, app_version: optional(appVersion) })
const today = shape({ date: day, evaluated_at: timestamp,
  phase: oneOf('BEFORE', 'WITHIN', 'BETWEEN', 'AFTER', 'NOT_DUE', 'UNKNOWN', 'DISABLED'),
  status: oneOf('WAITING', 'RUNNING', 'COMPLETED', 'FAILED', 'OVERDUE', 'NOT_DUE', 'UNKNOWN', 'DISABLED'),
  window_start: nullable(timestamp), window_end: nullable(timestamp), next_start: nullable(timestamp),
  continuing: bool, reason: nullable(category), unresolved: optional(shape({
    run_id: optional(runId), job_key: optional(identity), scheduled_slot: timestamp, checked_at: nullable(timestamp), reason: nullable(category), recovery_status: optional(oneOf('UNKNOWN')) })) })
const reasonCounts: Decoder<Record<string, number>> = value =>
  Object.fromEntries(Object.entries(record(value)).map(([key, count]) => [category(key), integer(count)]))
const checkExtras = shape({ ...attribution, held_equity_count: optional(integer), covered_count: optional(integer),
  pending_count: optional(integer), latest_report_end_date: optional(day), failure_reasons: optional(reasonCounts) })
function withCheck<T extends object>(decode: Decoder<T>): Decoder<T & Partial<Decoded<typeof checkExtras>>> {
  return value => ({ ...decode(value), ...checkExtras(value) })
}
const collectionCheck = {
  lane: identity, name: text, source_label: optional(text), round_checked: optional(integer), round_expected: optional(integer),
  status: oneOf('PENDING','RUNNING','CHANGED','UNCHANGED','PARTIAL','FAILED','UNKNOWN'),
  succeeded_count: optional(integer), failed_count: optional(integer),
  parents_checked: optional(integer), parents_expected: optional(integer), round_requests: optional(integer),
  failed_items: optional(list(withSummary(shape({ code: identity, reason: nullable(category), checked_at: optional(timestamp) }),
    'detail', 120))),
  scheduled_slot: nullable(timestamp), next_slot: nullable(timestamp),
  checked_at: nullable(timestamp), business_date: nullable(day), reason: nullable(laneReason), today: optional(today),
}
const databaseHealth = shape({ ...stateFields, database_bytes: nullable(integer), write_elapsed_ms: nullable(milliseconds),
  connections: optional(shape({ total: optional(integer), active: optional(integer), waiting: optional(integer) })),
  schema: shape({ ...stateFields, application_schema_version: nullable(integer), market_migration_complete: nullable(bool) }) })
const schedulerHealth = shape({ ...stateFields, generation: nullable(integer), lease_expires_at: nullable(timestamp), heartbeat_at: nullable(timestamp),
  observed_at: nullable(timestamp), heartbeat_deadline_seconds: integer })
const attempt: Decoder<number> = value => {
  const number = integer(value)
  return number <= 3 ? number : invalid()
}
const traceFields = { run_id: runId, attempt, finished_at: nullable(timestamp), config_version: integer,
  fencing_generation: integer, coalesced_slots: integer }
const baseJob = withSummary(shape({ ...stateFields, job_id: identity, job_key: identity, enabled: bool,
  last_attempt_at: nullable(timestamp), last_success_at: nullable(timestamp), scheduled_slot: nullable(timestamp), last_outcome: nullable(category),
  error_category: nullable(category), schema_validation_status: category, last_success_data_date: nullable(day) }),
  'error_summary', 160)

const jobHealth = (value: unknown) => {
  const input = record(value)
  const extra: Partial<{ [K in keyof typeof traceFields]: Decoded<typeof traceFields[K]> }> = {}
  for (const [key, decode] of Object.entries(traceFields)) {
    if (key in input) Object.assign(extra, { [key]: decode(input[key]) })
  }
  return { ...baseJob(value), ...extra }
}
function withRetry<T extends object>(decode: Decoder<T>): Decoder<T & { earliest_retry_at?: string | null }> {
  const retry = shape({ earliest_retry_at: optional(timestamp) })
  return value => ({ ...decode(value), ...retry(value) })
}
const lineageEndpoint: Decoder<string> = value => {
  const id = identity(value)
  return /^(host|source|job|dataset|derived|consumer|service):[A-Za-z0-9][\w.-]*$/.test(id) ? id : invalid()
}
const lineage = shape({
  producers: list(shape({ lane: identity, job_key: identity, sources: list(identity), label: optional(text), source_label: optional(text) })),
  links: list(shape({ source: identity, target: identity })),
  hosts: optional(list(shape({ id: identity, sources: list(identity) }))),
  derived: optional(list(shape({ id: identity, label: text }))),
  clusters: optional(list(shape({ id: identity, label: text, members: list(lineageEndpoint) }))),
  binding_scopes: optional(list(shape({ job_key: identity, lane: identity, component: identity,
    sources: list(identity), scope: identity }))),
  extra_links: optional(list(shape({ source: lineageEndpoint, target: lineageEndpoint,
    relation: oneOf('READS', 'PRODUCES', 'CONSUMES', 'DERIVES', 'MONITORS', 'HOSTS'),
    scope: nullable(identity), evidence: oneOf('CONSUMPTION_CONFIRMED', 'RUN_RECEIPT', 'WINDOW_MATCH', 'DECLARED') }))),
})
const collectionDetails = {
  lineage: optional(lineage),
  lanes: optional(list(withSummary(withRetry(withCheck(shape({ ...collectionCheck,
    frequency: optional(oneOf('INTRADAY','DAILY','WEEKLY','MONTHLY','REPORT')), groups: optional(list(identity)),
    source_checks: optional(list(withSummary(withRetry(withCheck(shape(collectionCheck))), 'error_summary', 160))) }))), 'error_summary', 160))),
  weighted_yield: optional(weightedYield), confirmed_collection: optional(confirmedCollection),
}
const marketRefresh = shape({ ...stateFields, last_success_data_date: nullable(day) })
const formalUnitStates = nullable(oneOf('active', 'inactive', 'failed', 'activating', 'deactivating'))
const serviceDiagnostics = {
  failure_stage: optional(category), retryable: optional(bool), next_retry_at: optional(timestamp),
  last_success_at: optional(timestamp),
}
const formalRuntime = shape({ status: oneOf('HEALTHY', 'UNKNOWN', 'DEGRADED'), reason: nullable(category),
  sampled_at: nullable(timestamp), https_reachable: nullable(bool), tls_not_after: nullable(timestamp),
  memory_available_bytes: nullable(integer), memory_total_bytes: nullable(integer),
  disk_free_bytes: nullable(integer), disk_total_bytes: nullable(integer), stop_requested: nullable(bool),
  storage_guard: formalUnitStates, storage_guard_reason: optional(category), alerts: optional(list(category)),
  units: namedMap(['pam-formal-db.service', 'pam-formal-https.service', 'pam-formal-scheduler.service', 'pam-formal-web.service'], formalUnitStates),
})
const routineBackup = shape({ status: oneOf('PENDING', 'UNKNOWN', 'VERIFIED', 'FAILED', 'OVERDUE', 'PREVIOUS_VERIFIED'), checked_at: nullable(timestamp),
  failure_stage: optional(oneOf('export', 'encrypt', 'publish', 'restore', 'verify')) })
const formalBackup = shape({ initial: shape({ status: oneOf('PENDING', 'UNKNOWN', 'VERIFIED'),
  captured_at: nullable(timestamp), restored_at: nullable(timestamp),
  restored_tables: nullable(integer), database_guards: nullable(integer) }),
  daily: routineBackup, restore: routineBackup, independent: routineBackup })
const formalBusiness = shape({ accounts: integer, assessed: integer, bond_duration: nullable(integer),
  bond_ytm: nullable(integer), purchase_execution: nullable(integer), snapshot_period: period,
  snapshot_due: bool, snapshot_missing: nullable(integer),
  daily_snapshot: optional(shape({ status: optional(statuses), reason: optional(category), missing: optional(integer) })) })
const apiHealth = optional(shape({ elapsed_ms: optional(milliseconds), cache_hit: optional(bool) }))
const securityAudit = shape({ pending_accounts: optional(integer), disabled_accounts: optional(integer),
  accounts_changed_24h: optional(integer), account_cooldowns: optional(integer), ip_cooldowns: optional(integer) })
const bounded = <T>(decode: Decoder<T>, max: number): Decoder<T[]> => value =>
  Array.isArray(value) && value.length <= max ? value.map(decode) : invalid()
const timelineSources = ['SOURCE01', 'SOURCE02', 'SOURCE03', 'SOURCE04', 'SOURCE06', ...bondQuoteSources,
  'SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD']
const extraSources = ['calendar', 'fx-rate', 'UDR015_CLOSING_YIELD', 'EID_PRODUCT_SUMMARIES']
const sample = shape({ identifier: identity, status: sourceStatuses })
const channelGroups = namedMap([...timelineSources, ...extraSources, 'unmapped'], shape({
  total: integer, failed: integer, degraded: integer, partial: integer, unknown: integer,
  receipt_status: nullable(sourceStatuses), unhealthy_samples: bounded(sample, 6),
  unmapped_count: integer, unmapped_samples: bounded(sample, 20),
}))
const storageCounts = { database_bytes: nullable(integer), database_status: statuses, managed_body_count: integer, managed_body_bytes: integer }
export const adminHealthData = shape({
  database: databaseHealth, scheduler: schedulerHealth, collectors: shape({ ...collectionDetails, jobs: list(jobHealth),
    channel_groups: optional(channelGroups),
    sources: optional(list(shape({ identifier:identity, enabled:nullable(bool), status:sourceStatuses,
      collection_source_id: optional(identity),
      evidence_scope: optional(oneOf('SOURCE_IDENTIFIER', 'MARKET_SOURCE_REVISION', 'EXACT_CNY_SHARE')),
      ...serviceDiagnostics, terminal_failures: optional(integer), pending_count: optional(integer),
      last_attempt_at:nullable(timestamp), last_outcome:nullable(category), error_category:nullable(category) }))),
    formal_reference_history: optional(list(withCheck(shape(collectionCheck)))) }),
  market_refresh: optional(marketRefresh), formal_runtime: optional(formalRuntime), formal_backup: optional(formalBackup),
  formal_business: optional(formalBusiness), storage: optional(shape(storageCounts)),
  api_health: apiHealth, security_audit: optional(securityAudit),
  maintenance: optional(maintenance), retention_maintenance: optional(retention),
})

export const healthData = shape({
  runtime_observation: optional(shape({ status: oneOf('HEALTHY', 'UNKNOWN', 'DEGRADED', 'STOP_REQUIRED'), reason: nullable(category),
    sampled_at: nullable(timestamp), max_age_seconds: integer, stop_requested: nullable(bool),
    units: list(shape({ unit: oneOf('pam-web.service', 'pam-caddy.service', 'pam-scheduler.service', 'pam-storage-guard.timer',
      'pam-trial-monitor.timer', 'pam-test-expiry.timer', 'pam-trial-backup-check.timer', 'pam-intraday-reference.timer'),
      active: nullable(bool), failed: nullable(bool), restarts: nullable(integer) })),
    tls_alive: oneOf('ALIVE', 'UNKNOWN'), tls_not_after: nullable(timestamp), memory_bytes: nullable(integer),
    memory_limit_bytes: nullable(integer), free_disk_bytes: nullable(integer), quota_verified: nullable(bool),
    database_integrity: oneOf('PASSED', 'FAILED', 'INCOMPLETE', 'UNKNOWN'),
    backup: nullable(shape({ copy_scope: nullable(oneOf('LOCAL_ONLY')), daily_status: nullable(category), restore_status: nullable(category),
      last_encrypted_restore_at: nullable(timestamp), personal_points: nullable(integer), error_category: nullable(category) })) })),
  database: databaseHealth,
  scheduler: schedulerHealth,
  collectors: shape({ ...collectionDetails, jobs: list(jobHealth),
    sources: list(shape({ ...stateFields, source_id: identity, identifier: identity, version: identity, enabled: nullable(bool), enabled_reason: nullable(category),
      ...serviceDiagnostics, terminal_failures: optional(integer), pending_count: optional(integer), status: sourceStatuses,
      collection_source_id: optional(oneOf(...collectionSources, 'EID_PRODUCT_SUMMARIES')),
      last_attempt_at: nullable(timestamp), last_outcome: nullable(category), evidence_kind: nullable(identity),
      evidence_scope: nullable(oneOf('SOURCE_IDENTIFIER', 'MARKET_SOURCE_REVISION', 'EXACT_CNY_SHARE')), error_category: nullable(category),
      checked_at: optional(timestamp), captured_at: optional(timestamp), items: optional(list(productSummaryItem)),
      validation_record: nullable(sourceValidation), schema_validation_status: category, last_success_data_date: nullable(day) })) }),
  market_refresh: marketRefresh,
  account_confirmations: shape({ equity: confirmation, bond: confirmation, gold: confirmation, cash: confirmation }),
  snapshot: shape({ ...stateFields, snapshot_id: nullable(identity), period: nullable(period), period_end: nullable(day), captured_at: nullable(timestamp),
    coverage_status: nullable(category), strategy_version_id: nullable(identity), valuation_run_id: nullable(identity) }),
  backup_restore: shape({ provider_status: statuses, provider_reason: nullable(category),
    last_backup: nullable(shape({ backup_id: identity, status: oneOf('RUNNING', 'READY', 'FAILED'),
      started_at: timestamp, finished_at: nullable(timestamp), copy_scope: oneOf('LOCAL_ONLY'),
      independent_copy: oneOf('NOT_DELIVERED'), encrypted: bool, error_category: nullable(category) })),
    restore_test: nullable(shape({ test_id: identity, backup_id: identity, status: oneOf('RUNNING', 'PASS', 'FAILED'),
      started_at: timestamp, finished_at: nullable(timestamp), error_category: nullable(category) })) }),
  maintenance, retention_maintenance: retention,
  storage: shape({ ...storageCounts,
    body_usage_basis: oneOf('PERSISTED_PRESENT_AND_PRUNING_RECORDED_BYTES'),
    body_states: namedMap(['PRESENT', 'PRUNING', 'PRUNED', 'MISSING'], shape({ count: integer, recorded_bytes: nullable(integer) })),
    oldest_retained_dates: namedMap(kinds, shape({ ...stateFields, oldest_retained_date: nullable(day) })) }),
})
const retentionJob = shape({ ...stateFields, config: nullable(shape({ cleanup_enabled: nullable(bool), batch_size: nullable(integer), runtime_budget_seconds: nullable(integer) })),
  enabled: optional(bool), config_version: optional(integer), interval_seconds: optional(integer), missed_policy: optional(oneOf('LATEST', 'SKIP')),
  misfire_grace_seconds: optional(integer), max_attempts: optional(integer) })
const dataGenerations = { system_data_generation: nullable(integer), market_data_generation: nullable(integer) }
const jobConfigVersions = list(shape({ job_key: identity, version: integer }))
export const adminSettingsData = shape({ software_release: softwareRelease,
  retention_policy: optional(policy),
  data_versions: shape({ ...dataGenerations, job_config_versions: jobConfigVersions }) })
export const settingsData = shape({ retention_policy: policy, retention_job: retentionJob,
  source_refresh_policies: list(shape({ policy_id: identity, version: integer, timezone, active_start: time, active_end: time,
    min_interval_seconds: integer, max_opportunities_per_day: integer, enabled: bool })),
  source_validation: list(shape({ source_id: identity, identifier: identity, version: identity, validation_status: category })),
  software_release: softwareRelease, data_versions: shape({ ...dataGenerations,
    market_protection_generation: nullable(integer), retention_policy_version: nullable(identity),
    job_config_versions: jobConfigVersions,
    applied_migrations: namedMap(['accounts', 'calculation', 'core', 'history', 'jobs', 'market', 'strategy'], identity) }),
  api_schemas: list(oneOf('asset-read-v1', 'risk-goal-read-v1', 'history-read-v1', 'system-read-v1')) })
export type Health = Decoded<typeof healthData>
export type Settings = Decoded<typeof settingsData>
export type RetentionPolicy = Decoded<typeof policy>
export type AdminHealth = Decoded<typeof adminHealthData>
export type AdminSettings = Decoded<typeof adminSettingsData>

export const monitorJobs = [
  'calendar-refresh', 'fx-rate-refresh', 'bond-quote-refresh', 'yield-curve-refresh', 'valuation-risk-refresh',
  'fund-portfolio-refresh', 'fund-nav-refresh', 'fund-universe-refresh', 'fund-product-summary-refresh', 'fund-return-refresh',
  'purchase-constraint-refresh', 'purchase-constraint-sp500-refresh', 'purchase-constraint-nasdaq100-refresh',
  'purchase-constraint-dividend-refresh', 'purchase-constraint-gold-refresh',
  ...['gold', 'dividend'].flatMap(group => ['metadata', 'nav', 'return', 'fee'].map(kind => group + '-' + kind + '-refresh')),
]
const runStatus = oneOf('QUEUED', 'RUNNING', 'FAILED', 'SKIPPED', 'SUCCEEDED')
const runRow = withSummary(shape({ ...traceFields, error_category: optional(category), job_key: oneOf(...monitorJobs), status: runStatus,
  scheduled_slot: timestamp, first_started_at: nullable(timestamp), duration_ms: nullable(integer) }), 'error_summary', 160)
const cursor: Decoder<string> = value => typeof value === 'string' && /^[\w.:+-]{1,160}$/.test(value) ? value : invalid()
const schema = oneOf('system-monitor-v1')
const impactRow = shape({
  entity_id: lineageEndpoint, entity_type: oneOf('host', 'source', 'job', 'dataset', 'derived', 'consumer', 'service'),
  label: text, raw_status: identity, last_success: nullable(timestamp), reason: text,
  cluster: oneOf('dividend', 'index_nasdaq_sp', 'bond', 'macro', 'portfolio_ops', 'fund_nav'),
  direction: oneOf('当前', '上游', '下游'), hop_distance: integer,
  impact_level: oneOf('DIRECT_FAILURE', 'CONFIRMED_IMPACT', 'POTENTIAL_IMPACT', 'UNKNOWN', 'UNAFFECTED'),
  evidence_grade: bounded(oneOf('CONSUMPTION_CONFIRMED', 'RUN_RECEIPT', 'WINDOW_MATCH', 'DECLARED'), 4),
})
export function readSystemMonitorLineage(value: unknown) {
  const { data } = shape({ schema_version: oneOf('system-lineage-v1'), data: shape({
    snapshot: text, root: lineageEndpoint, rows: bounded(impactRow, 100), total: integer, next_cursor: nullable(cursor),
  }) })(value)
  if (!/^[a-f0-9]{64}$/.test(data.snapshot) || !data.rows.length || data.total < data.rows.length || data.total > 10000
    || data.rows.some(row => !row.entity_id.startsWith(row.entity_type + ':')
      || (row.entity_id === data.root) !== (row.hop_distance === 0)
      || (row.direction === '当前') !== (row.hop_distance === 0)
      || (!row.evidence_grade.length && row.hop_distance > 0)
      || new Set(row.evidence_grade).size !== row.evidence_grade.length)) return invalid()
  return data
}
export function readSourcePage(value: unknown) {
  return shape({ schema_version: schema, data: shape({
    sources: bounded(shape({ source_id: identity, identifier: identity, version: identity, status: sourceStatuses,
      last_attempt_at: nullable(timestamp), last_outcome: nullable(category), enabled: nullable(bool) }), 100),
    next_cursor: nullable(cursor),
  }) })(value).data
}
const page = shape({ schema_version: schema, data: shape({ runs: bounded(runRow, 50), next_cursor: nullable(cursor) }) })
const phase = oneOf('schedule', 'dispatch', 'worker', 'process', 'handler', 'queue', 'budget', 'dns', 'connect',
  'wire', 'send', 'headers', 'receive', 'parse', 'validate', 'update', 'persist', 'publish', 'finish',
  'transaction_begin', 'transaction_write', 'transaction_commit', 'protection', 'request_guard',
  'request_binding', 'request_interval', 'request_reserve')
const timing = { finished_at: nullable(timestamp), duration_ms: nullable(integer) }
const httpStatus: Decoder<number> = value => {
  const status = integer(value)
  return status >= 100 && status <= 599 ? status : invalid()
}
const spanReason: Decoder<string> = value => typeof value === 'string' && /^[A-Z][A-Z0-9_]{0,95}$/.test(value) ? value : invalid()
const span = shape({ ...timing, code: optional(category), reason: optional(spanReason),
  http_status: optional(httpStatus), item: optional(identity), attempt, started_at: nullable(timestamp), origin: oneOf('worker', 'scheduler', 'service'),
  phase, state: oneOf('START', 'OK', 'WAIT', 'RETRY', 'SKIPPED', 'UNCHANGED', 'EMPTY', 'PUBLISHED',
    'PARTIAL', 'FAILED', 'INTERRUPTED', 'UNKNOWN') })
const evidence = { complete: bool, truncated: bool }
const facets = shape({
  execution: shape({ status: runStatus, attempt_count: attempt }),
  schedule: shape({ scheduled_slot: timestamp, coalesced_slots: integer }),
  inputs: shape({ lane: value => typeof value === 'string' && /^[a-z][a-z0-9-]{0,40}$/.test(value) ? value : invalid(),
    latest_source_as_of: nullable(timestamp) }),
  outputs: shape({ last_success_data_date: nullable(day), batch_count: integer }),
  quality: shape({ failed_attempts: attempt }),
  version: shape({ config_version: integer, previous_config_version: nullable(integer), bindings_changed: nullable(bool) }),
  evidence: shape(evidence),
})
const detail = shape({ schema_version: schema, data: shape({ run: runRow, facets, ...evidence,
  diagnostic_status: optional(category),
  attempts: bounded(shape({ ...timing, error_category: optional(category), number: attempt, status: runStatus, started_at: timestamp, fencing_generation: integer }), 3),
  spans: bounded(span, 200), milestones: bounded(shape({ committed_at: timestamp }), 200) }) })
export function readRuns(value: unknown) { return page(value).data }
export function readRunDetail(value: unknown) {
  const data = detail(value).data
  const numbers = new Set(data.attempts.map(row => row.number))
  const { facets, run } = data
  if (numbers.has(0) || numbers.size !== data.attempts.length || (data.complete && data.truncated)
    || facets.execution.status !== run.status || facets.execution.attempt_count !== numbers.size
    || facets.version.config_version !== run.config_version
    || (facets.version.previous_config_version === null) !== (facets.version.bindings_changed === null)
    || facets.evidence.complete !== data.complete || facets.evidence.truncated !== data.truncated
    || facets.schedule.scheduled_slot !== run.scheduled_slot || facets.schedule.coalesced_slots !== run.coalesced_slots
    || facets.outputs.batch_count < data.milestones.length
    || facets.quality.failed_attempts !== data.attempts.filter(row => row.status === 'FAILED').length
    || data.spans.some(row => !numbers.has(row.attempt) || (row.state === 'START') !== (row.finished_at === null)
      || (!row.started_at && !row.finished_at) || (row.duration_ms !== null && !(row.started_at && row.finished_at)))) return invalid()
  return data
}
export type RunDetail = ReturnType<typeof readRunDetail>

export function readSystem<T>(value: unknown, decode: Decoder<T>): T {
  const body = shape({ schema_version: text, data: decode })(value)
  if (body.schema_version !== 'system-read-v1') throw new ApiError(0, 'INVALID_RESPONSE')
  return body.data
}

export function readAdminHealth(value: unknown): AdminHealth {
  const health = readSystem(value, adminHealthData)
  // Timing belongs to the HTTP read, independent of the shared health sample.
  return { ...health, api_health: apiHealth(record(value).api_health) ?? health.api_health }
}

function exact<S extends Record<string, Decoder<unknown>>>(fields: S) {
  const decode = shape(fields)
  return (value: unknown) => Object.keys(record(value)).length === Object.keys(fields).length ? decode(value) : invalid()
}

const utc: Decoder<string> = value => {
  const at = timestamp(value)
  return /(?:Z|\+00:00)$/.test(at) && new Date(at).toISOString().slice(0, 19) === at.slice(0, 19) ? at : invalid()
}
const timelineEntities = {
  all: [] as string[], job: monitorJobs, source: timelineSources, runtime: ['host'], backup: ['daily', 'restore', 'independent'],
}
const bucket = exact({ at: utc, succeeded: integer, failed: integer, skipped: integer, retries: integer,
  coalesced_slots: integer, n: integer, small_sample: bool, p50_ms: nullable(integer), p95_ms: nullable(integer) })
const segment = exact({ index: integer, entity: oneOf(...monitorJobs.map(id => 'job:' + id),
  ...timelineSources.map(id => 'source:' + id)), status: oneOf('SUCCEEDED', 'SKIPPED', 'FAILED') })
const annotation = exact({ at: utc, event: oneOf('RELEASE', 'MANUAL_MAINTENANCE', 'RECOVERY') })
const usage: Decoder<number> = value => {
  const pct = Number(decimal(value))
  return pct >= 0 && pct <= 100 ? pct : invalid()
}
const hostState = oneOf('HEALTHY', 'DEGRADED', 'UNKNOWN')
const hostPoint = exact({ at: utc, status: hostState, memory_usage_pct: nullable(usage), disk_usage_pct: nullable(usage) })
const hostBand = exact({ start: utc, end: utc, status: hostState })
const backupEvent = exact({ kind: oneOf('daily', 'restore', 'independent'), status: oneOf('VERIFIED', 'FAILED'),
  scheduled_for: utc, started_at: nullable(utc), finished_at: utc })
const historyFields = {
  runtime: bounded(hostPoint, 8112), runtime_band: bounded(hostBand, 16225), backup_events: bounded(backupEvent, 128),
  window: oneOf('24h', '7d'), entity_type: oneOf('all', 'job', 'source', 'runtime', 'backup'),
  entity_id: nullable(identity), start: utc, end: utc, bucket_seconds: integer, truncated: bool,
  annotations: bounded(annotation, 256),
}
const timeline = exact({ ...historyFields, buckets: bounded(bucket, 336),
  segments: bounded(segment, 336 * (monitorJobs.length + timelineSources.length)) })
const expanded = { ...timelineEntities, job: [...monitorJobs, 'bond-contract-refresh', 'market-reference-refresh'],
  source: [...timelineSources, ...extraSources], service: ['email_alerts', 'fmsa_sync'] }
const outcomes = oneOf('SUCCEEDED', 'SKIPPED', 'FAILED')
const segmentV2 = exact({
  index: integer, entity: oneOf(...expanded.job.map(id => 'job:' + id), ...expanded.source.map(id => 'source:' + id),
    ...expanded.service.map(id => 'service:' + id)),
  status: outcomes, latest_status: outcomes, had_failure: bool, recovered_in_bucket: bool, sample_run_id: nullable(runId),
})
const countsV2 = { at: utc, succeeded: integer, failed: integer, skipped: integer, retries: integer,
  coalesced_slots: integer, n: integer, small_sample: bool }
const percentile = nullable(integer)
const timelineV2 = exact({ ...historyFields, entity_type: oneOf('all', 'job', 'source', 'runtime', 'backup', 'service'),
  job_buckets: bounded(exact({ ...countsV2, job_p50_ms: percentile, job_p95_ms: percentile }), 336),
  source_buckets: bounded(exact({ ...countsV2, source_p50_ms: percentile, source_p95_ms: percentile }), 336),
  segments: bounded(segmentV2, 336 * (expanded.job.length + expanded.source.length + expanded.service.length)),
  unsupported_entities: bounded(oneOf('dataset:*', 'consumer:*', 'source:unmapped'), 3),
  coverage_notes: bounded(text, 10), truncation: exact({ row_cap: integer, event_cap: integer, tables: bounded(identity, 16) }),
})

const segmentV3 = exact({
  index: integer, entity: oneOf(...expanded.job.map(id => 'job:' + id), ...expanded.source.map(id => 'source:' + id),
    ...expanded.service.map(id => 'service:' + id)),
  status: outcomes, latest_status: outcomes, had_failure: bool, recovered_in_bucket: bool, sample_run_id: nullable(runId),
  failed_run_id: nullable(runId), succeeded_count: integer, failed_count: integer, skipped_count: integer,
})
const timelineV3 = exact({ ...historyFields, entity_type: oneOf('all', 'job', 'source', 'runtime', 'backup', 'service'),
  job_buckets: bounded(exact({ ...countsV2, job_p50_ms: percentile, job_p95_ms: percentile }), 336),
  source_buckets: bounded(exact({ ...countsV2, source_p50_ms: percentile, source_p95_ms: percentile }), 336),
  segments: bounded(segmentV3, 336 * (expanded.job.length + expanded.source.length + expanded.service.length)),
  unsupported_entities: bounded(oneOf('dataset:*', 'consumer:*', 'source:unmapped'), 3),
  coverage_notes: bounded(text, 10), truncation: exact({ row_cap: integer, event_cap: integer, tables: bounded(identity, 16) }),
})

function checkedTimelineV3(input: unknown) {
  const data = timelineV3(input)
  // Deduct from copies so the chart keeps the original bucket totals.
  const remaining = data.job_buckets.map(b => ({ ...b }))
  const remainingSources = data.source_buckets.map(b => ({ ...b }))
  for (const s of data.segments) {
    const job = s.entity.startsWith('job:')
    const bucket = job ? remaining[s.index] : remainingSources[s.index]
    const { succeeded_count: succeeded, failed_count: failed, skipped_count: skipped } = s
    if (succeeded < 0 || failed < 0 || skipped < 0) return invalid()
    if (!bucket || succeeded > bucket.succeeded || failed > bucket.failed || skipped > bucket.skipped) return invalid()
    if ((s.failed_run_id !== null) !== (job && s.had_failure)) return invalid()
    if (!succeeded && !failed && !skipped) {
      if (job || s.status !== s.latest_status || s.recovered_in_bucket) return invalid()
      continue // Source and service heartbeats carry status without measuring a request.
    }
    const worst = failed ? 'FAILED' : skipped ? 'SKIPPED' : 'SUCCEEDED'
    if (s.status !== worst || (failed > 0) !== s.had_failure ||
      (s.latest_status === 'SUCCEEDED' && !succeeded) ||
      (s.latest_status === 'SKIPPED' && !skipped) ||
      (s.latest_status === 'FAILED' && !failed)) return invalid()
    if (job) {
      if (!s.sample_run_id) return invalid()
      if (s.failed_run_id !== null && (s.latest_status === 'FAILED') !== (s.failed_run_id === s.sample_run_id)) return invalid()
    }
    bucket.succeeded -= succeeded
    bucket.failed -= failed
    bucket.skipped -= skipped
  }
  // Every retained JobRun contributes to both its bucket and its segment, even under ROW_CAP.
  if (remaining.some(b => b.succeeded !== 0 || b.failed !== 0 || b.skipped !== 0)) return invalid()
  return data
}

const unmeasured = { failed_run_id: null, succeeded_count: null, failed_count: null, skipped_count: null }

function legacyTimelineV2(input: unknown) {
  const data = timelineV2(input)
  return { ...data, segments: data.segments.map(s => ({ ...s, ...unmeasured })) }
}

function decodeHistory(value: unknown) {
  const raw = record(value)
  const input = { runtime: [], runtime_band: [], backup_events: [], ...record(raw.data) }
  if (raw.schema_version === 'system-monitor-v2' || raw.schema_version === 'system-monitor-v3') {
    const data = raw.schema_version === 'system-monitor-v3' ? checkedTimelineV3(input) : legacyTimelineV2(input)
    if (data.truncated !== !!data.truncation.tables.length || data.segments.some(s =>
      s.had_failure !== (s.status === 'FAILED') || s.recovered_in_bucket !== (s.had_failure && s.latest_status === 'SUCCEEDED')
      || (s.sample_run_id && !s.entity.startsWith('job:')))) return invalid()
    return { ...data, buckets: data.job_buckets.map(b => ({ ...b, p50_ms: b.job_p50_ms, p95_ms: b.job_p95_ms })),
      requests: data.source_buckets.map(b => ({ ...b, p50_ms: b.source_p50_ms, p95_ms: b.source_p95_ms })) }
  }
  schema(raw.schema_version)
  const data = timeline(input)
  return { ...data, requests: null, coverage_notes: [], unsupported_entities: [],
    segments: data.segments.map(s => ({ ...s, latest_status: s.status, had_failure: s.status === 'FAILED',
      recovered_in_bucket: false, sample_run_id: null, ...unmeasured })) }
}

export function readTimeline(value: unknown) {
  const data = decodeHistory(value)
  const { entity_type: kind, entity_id: id, buckets, segments, annotations } = data
  const start = Date.parse(data.start), end = Date.parse(data.end)
  const [size, step] = data.window === '24h' ? [288, 300] : [336, 1800]
  const series = data.requests ? [buckets, data.requests] : [buckets]
  const validIds = data.requests ? expanded[kind] : timelineEntities[data.entity_type]
  if ((id !== null && !validIds.includes(id)) || series.some(rows => rows.length !== size) ||
    data.bucket_seconds !== step || start % (step * 1000) || end !== start + size * step * 1000 ||
    series.some(rows => rows.some((b, i) => Date.parse(b.at) !== start + i * step * 1000 || b.small_sample !== (b.n < 20)
      || (b.n ? !b.p50_ms || !b.p95_ms || b.p50_ms > b.p95_ms : b.p50_ms !== null || b.p95_ms !== null)))
    || segments.some(s => s.index >= size || (kind !== 'all' && !s.entity.startsWith(kind + ':'))
      || (id && s.entity !== kind + ':' + id) || ((!data.requests || s.entity.startsWith('job:')) && !buckets[s.index][s.status.toLowerCase() as 'failed' | 'skipped' | 'succeeded']))
    || new Set(segments.map(s => s.index + ':' + s.entity)).size !== segments.length
    || data.runtime.some((p, i, rows) => Date.parse(p.at) < start || Date.parse(p.at) > end
      || (i > 0 && Date.parse(p.at) < Date.parse(rows[i - 1].at)))
    || data.runtime_band.some((b, i, rows) => Date.parse(b.start) !== (i ? Date.parse(rows[i - 1].end) : start)
      || Date.parse(b.end) < Date.parse(b.start) || (i === rows.length - 1 && Date.parse(b.end) !== end))
    || data.backup_events.some(e => Date.parse(e.finished_at) < start || Date.parse(e.finished_at) >= end
      || Date.parse(e.scheduled_for) > Date.parse(e.started_at ?? e.finished_at)
      || (e.started_at && Date.parse(e.started_at) > Date.parse(e.finished_at)))
    || annotations.some(a => Date.parse(a.at) < start || Date.parse(a.at) >= end)
    || new Set(annotations.map(a => a.at + a.event)).size !== annotations.length) return invalid()
  return data
}
export type Timeline = ReturnType<typeof readTimeline>
