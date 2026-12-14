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
const confirmedCollection = shape({ ...stateFields, sources: list(shape({ ...stateFields,
  source_id: oneOf(...collectionSources),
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
    scheduled_slot: timestamp, checked_at: nullable(timestamp), reason: nullable(category), recovery_status: optional(oneOf('UNKNOWN')) })) })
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
const jobHealth = withSummary(shape({ ...stateFields, job_id: identity, job_key: identity, enabled: bool,
  last_attempt_at: nullable(timestamp), last_success_at: nullable(timestamp), scheduled_slot: nullable(timestamp), last_outcome: nullable(category),
  error_category: nullable(category), schema_validation_status: category, last_success_data_date: nullable(day) }),
  'error_summary', 160)

const collectionDetails = {
  lanes: optional(list(withSummary(shape({ ...collectionCheck,
    frequency: optional(oneOf('INTRADAY','DAILY','WEEKLY','MONTHLY','REPORT')), groups: optional(list(identity)),
    source_checks: optional(list(withSummary(shape(collectionCheck), 'error_summary', 160))) }), 'error_summary', 160))),
  weighted_yield: optional(weightedYield), confirmed_collection: optional(confirmedCollection),
}
const marketRefresh = shape({ ...stateFields, last_success_data_date: nullable(day) })
const formalUnitStates = nullable(oneOf('active', 'inactive', 'failed', 'activating', 'deactivating'))
const formalRuntime = shape({ status: oneOf('HEALTHY', 'UNKNOWN', 'DEGRADED'), reason: nullable(category),
  sampled_at: nullable(timestamp), https_reachable: nullable(bool), tls_not_after: nullable(timestamp),
  memory_available_bytes: nullable(integer), memory_total_bytes: nullable(integer),
  disk_free_bytes: nullable(integer), disk_total_bytes: nullable(integer), stop_requested: nullable(bool),
  storage_guard: formalUnitStates,
  units: namedMap(['pam-formal-db.service', 'pam-formal-https.service', 'pam-formal-scheduler.service', 'pam-formal-web.service'], formalUnitStates),
})
const routineBackup = shape({ status: oneOf('PENDING', 'UNKNOWN', 'VERIFIED', 'FAILED', 'OVERDUE', 'PREVIOUS_VERIFIED'), checked_at: nullable(timestamp) })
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
const storageCounts = { database_bytes: nullable(integer), database_status: statuses, managed_body_count: integer, managed_body_bytes: integer }
export const adminHealthData = shape({
  database: databaseHealth, scheduler: schedulerHealth, collectors: shape({ ...collectionDetails, jobs: list(jobHealth),
    sources: optional(list(shape({ identifier:identity, enabled:nullable(bool), status:statuses,
      terminal_failures: optional(integer), pending_count: optional(integer),
      last_attempt_at:nullable(timestamp), last_outcome:nullable(category), error_category:nullable(category) }))),
    formal_reference_history: optional(list(shape(collectionCheck))) }),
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
      terminal_failures: optional(integer), pending_count: optional(integer),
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
