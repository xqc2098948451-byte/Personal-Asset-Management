import type { Health, Settings } from './contracts'
import type { Decoded } from '../read/decode'
import { currentData } from '../risk/contracts'
import { formalJobName, isService, operationalLabel, serviceStatus, type Service } from './format'
import { label } from '../read/format'
import { bondQuoteBudgetSkips, bondQuoteSources } from './bond-collection'

type Risk = Decoded<typeof currentData>
type RiskDataIssue = Risk['data_issues'][number]
type RuleKey = RiskDataIssue['affected_rule_keys'][number]
export type IssueCategory = '运行服务' | '数据源' | '估值与账户' | '备份与维护'
export interface MonitorIssue {
  id: string
  category: IssueCategory
  source: string
  section: 'runtime' | 'data' | 'pending' | 'disabled'
  status: '异常' | '无法判断' | '待配置' | '待确认' | '待交付' | '未启用'
  observedStatus?: string
  detail: string | null
  checkedAt: string | null
  businessDate: string | null
  service?: Service
  rules?: RuleKey[]
  dependencies?: string[]
  rawReasons?: string[]
}

const bad = new Set(['DEGRADED', 'PARTIAL', 'FAILED', 'STALE'])
const unknown = new Set(['UNKNOWN', 'NOT_AVAILABLE', 'NEVER_RUN'])
const priority: Record<IssueCategory, number> = { 运行服务: 0, 数据源: 1, 估值与账户: 2, 备份与维护: 3 }
export function isProblem(status: string): boolean { return bad.has(status) || unknown.has(status) }
function severity(status: string): MonitorIssue['status'] { return bad.has(status) ? '异常' : '无法判断' }
function problemRank(status: string): number { return status === 'FAILED' || status === 'DEGRADED' ? 3 : status === 'PARTIAL' ? 2 : unknown.has(status) ? 1 : 0 }
const collectionJobs: Partial<Record<string, readonly string[]>> = {
  'fund-nav-refresh': ['SOURCE01'], 'fund-universe-refresh': ['SOURCE02'], 'purchase-constraint-refresh': ['SOURCE04'],
  'bond-quote-refresh': bondQuoteSources, 'bond-contract-refresh': ['SOURCE06'],
}
const pendingReasons = new Set(['NO_SNAPSHOT_RECORD', 'NO_CONFIRMATION_RECORD', 'NO_RETENTION_POLICY', 'NO_JOB_DEFINITION',
  'NEVER_RUN', 'NO_MAINTENANCE_RECORD', 'NO_BACKUP_RECORD', 'LOCAL_RESTORE_NOT_TESTED', 'BACKUP_PROVIDER_NOT_IMPLEMENTED_WU039',
  'ARCHIVED_FACTS_ONLY', 'NO_COLLECTION_REPORT', 'SOURCE_ACTIVATION_UNVERIFIED'])
const explainedSkips = new Set(['SOURCE_BUDGET_UNAVAILABLE', 'SOURCE_BUDGET', 'SOURCE_BUDGET_INTERVAL', 'SOURCE_BUDGET_BACKOFF',
  'SOURCE_BUDGET_HOST_BACKOFF', ...bondQuoteBudgetSkips, 'SOURCE06_UPSTREAM_BACKOFF', 'SOURCE06_REFERENCES_ALREADY_PRESENT',
  'NO_CURRENT_QUOTE_OR_PROTECTED_CODE', 'NO_NEW_QUOTE_FOR_QUERY_CONTEXT', 'SKIPPED_BUDGET', 'SKIPPED_CALENDAR'])
const disabledReasons = new Set(['CLEANUP_DISABLED', 'CLOSED_AS_ALLOWED', 'NO_ADMITTED_LIVE_PRODUCER', 'SNAPSHOT_DISABLED', 'COLLECTION_DISABLED'])
function after(a: string | null, b: string | null): boolean { return !!a && (!b || Date.parse(a) > Date.parse(b)) }
function latestDay(dates: readonly string[]): string | null { return [...dates].sort().at(-1) ?? null }

export function checkDay(value: string | null): string {
  if (!value) return '检查日期未知'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return '检查日期未知'
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' }).format(parsed)
}
type ServiceIssue = MonitorIssue & { service: Service }
export function serviceIssues(sources?: Service[] | null): ServiceIssue[] {
  const issues: ServiceIssue[] = []
  for (const service of sources ?? []) {
    if (!isService(service.identifier)) continue
    const status = serviceStatus(service)
    if (status !== 'DISABLED' && !isProblem(status)) continue
    issues.push({ id: 'source:' + service.identifier, category: '运行服务', source: operationalLabel(service.identifier),
      section: 'runtime', status: status === 'DISABLED' ? '未启用' : severity(status), observedStatus: status,
      detail: status === 'DISABLED' ? status : service.error_category ?? status,
      checkedAt: service.last_attempt_at, businessDate: null, service })
  }
  return issues
}

export function currentIssues(h: Health | null, risk: Risk | null, receivedAt: string | null,
  settings: Settings | null = null, riskCheckedAt: string | null = receivedAt): MonitorIssue[] {
  const issues: MonitorIssue[] = []
  const add = (id: string, category: IssueCategory, source: string, status: string, detail: string | null,
    checkedAt: string | null = receivedAt, businessDate: string | null = null,
    section: MonitorIssue['section'] = 'runtime', displayStatus?: MonitorIssue['status']) => {
    if (disabledReasons.has(detail ?? '') && status !== 'FAILED') { section = 'disabled'; displayStatus = '未启用' }
    else if (detail === 'INDEPENDENT_COPY_NOT_DELIVERED' && status !== 'FAILED') { section = 'pending'; displayStatus = '待交付' }
    else if (status === 'SKIPPED' && explainedSkips.has(detail ?? '')) { section = 'pending'; displayStatus = '待确认' }
    else if (pendingReasons.has(detail ?? '') && status !== 'FAILED') { section = 'pending'; displayStatus = '待确认' }
    else if (detail === 'CALENDAR_UNKNOWN') { section = 'data'; displayStatus = '无法判断' }
    if (isProblem(status) || displayStatus) issues.push({ id, category, source, section, status: displayStatus ?? severity(status),
      observedStatus: status, detail, checkedAt, businessDate })
  }
  if (h) {
    add('database', '运行服务', '数据库', h.database.status, h.database.reason)
    add('database-schema', '运行服务', '数据库结构', h.database.schema.status, h.database.schema.reason)
    add('scheduler', '运行服务', '调度器', h.scheduler.status, h.scheduler.reason, h.scheduler.observed_at)
    const collection = h.collectors.confirmed_collection
    const confirmedIds = new Set<string>(collection?.sources.map(source => source.source_id) ?? [])
    for (const job of h.collectors.jobs) {
      if (!job.enabled) continue
      const sourceIds = collectionJobs[job.job_key]
      if (!job.error_category?.startsWith('WORKER_') && sourceIds?.some(id => confirmedIds.has(id))) {
        // Enrichment can fail after every bank has produced a valid receipt.
        const quoteFailure = job.job_key === 'bond-quote-refresh' && bad.has(job.status)
        if (!quoteFailure || collection?.sources.some(source => sourceIds.includes(source.source_id)
          && (source.latest_job_status === null || source.enabled !== false && bad.has(source.status)))) continue
      }
      add(`job:${job.job_id}`, '运行服务', formalJobName(job.job_key), job.status,
        job.error_category ?? job.reason, job.last_attempt_at, job.last_success_data_date)
    }
    add('market-refresh', '数据源', '行情刷新', h.market_refresh.status, h.market_refresh.reason,
      receivedAt, h.market_refresh.last_success_data_date, 'data')
    if (collection) {
      // A coverage summary repeats individual source failures; unverifiable reports remain a separate issue.
      if (collection.reason !== 'COLLECTION_COVERAGE_INCOMPLETE' || !collection.sources.length)
        add('confirmed-collection', '数据源', '已确认来源采集', collection.status, collection.reason)
      for (const source of collection.sources) {
        let status: string = source.status, detail = source.reason, attempted = source.last_attempt_at
        const coveredAt = after(source.checked_at, attempted) ? source.checked_at : attempted
        const evidence = h.collectors.sources.filter(row => row.collection_source_id === source.source_id || row.identifier === source.source_id)
        for (const row of evidence) if (row.enabled !== false && (after(row.last_attempt_at, coveredAt) || (!row.last_attempt_at && bad.has(row.status)))) {
          // A member can expose a worse problem, but cannot establish whole-batch recovery or replace its failure evidence.
          if (problemRank(row.status) <= problemRank(status)) continue
          // Successful parsing with no new date does not establish a collection failure.
          if (row.reason === 'PARSED_NO_NEW_DATA_DATE' && row.validation_record?.access_success && row.validation_record.parse_success) continue
          status = row.status; detail = row.error_category ?? row.reason; attempted = row.last_attempt_at
        }
        // Current backend projections already reconcile the shared run with each receipt.
        for (const job of h.collectors.jobs) if (job.enabled && collectionJobs[job.job_key]?.includes(source.source_id)
          && (job.job_key !== 'bond-quote-refresh' || !source.latest_job_status)
          && isProblem(job.status) && (after(job.last_attempt_at, attempted) || !job.last_attempt_at)) {
          if (problemRank(job.status) < problemRank(status)) continue
          status = job.status; detail = job.error_category ?? job.reason; attempted = job.last_attempt_at
        }
        add(`confirmed:${source.source_id}`, '数据源', `${operationalLabel(source.source_id)} · ${operationalLabel(source.scope)}`, status,
          detail, bad.has(status) ? attempted : attempted ?? source.checked_at, latestDay(source.business_dates),
          source.enabled === false ? 'disabled' : source.enabled === null && !bad.has(status) ? 'pending' : 'runtime',
          source.enabled === false ? '未启用' : source.enabled === null && !bad.has(status) ? '待确认' : undefined)
      }
      if (collection.reason === 'COLLECTION_COVERAGE_INCOMPLETE' && collection.sources.length
        && !issues.some(row => row.id.startsWith('confirmed:') && row.section === 'runtime')) {
        const active = collection.sources.filter(source => source.enabled !== false)
        const skipExplainsCoverage = collection.status === 'PARTIAL' && active.some(source => source.status === 'SKIPPED')
          && active.every(source => source.enabled === true && (source.status === 'HEALTHY'
            || source.status === 'SKIPPED' && explainedSkips.has(source.reason ?? '')))
        add('confirmed-collection', '数据源', '已确认来源采集', collection.status,
          skipExplainsCoverage ? 'COLLECTION_SKIPPED_PENDING' : collection.reason, receivedAt, null,
          skipExplainsCoverage ? 'pending' : 'runtime', skipExplainsCoverage ? '待确认' : undefined)
      }
    }
    let unbound = 0
    issues.push(...serviceIssues(h.collectors.sources))
    const revisions = new Map<string, Health['collectors']['sources'][number]>()
    for (const source of h.collectors.sources) {
      if (isService(source.identifier) || source.enabled === false || source.status === 'DISABLED') continue
      if (confirmedIds.has(source.collection_source_id ?? source.identifier)) continue
      if (source.enabled === null && source.status === 'UNKNOWN' && source.reason === 'NEVER_RUN') { unbound++; continue }
      if (source.reason === 'PARSED_NO_NEW_DATA_DATE' && source.validation_record?.access_success && source.validation_record.parse_success) continue
      const key = source.collection_source_id ?? source.identifier
      const previous = revisions.get(key)
      if (!previous || after(source.last_attempt_at, previous.last_attempt_at)) revisions.set(key, source)
    }
    for (const [key, source] of revisions) add(`source:${key}`, '数据源', operationalLabel(key), source.status,
      source.error_category ?? source.reason, source.last_attempt_at, source.last_success_data_date)
    if (unbound) add('unbound-sources', '数据源', `未绑定运行策略的来源资料（${unbound} 条）`, 'UNKNOWN',
      'UNBOUND_SOURCE_RECORDS', receivedAt, null, 'pending', '待确认')
    for (const module of ['equity', 'bond', 'gold', 'cash'] as const) {
      const fact = h.account_confirmations[module]
      add(`account:${module}`, '估值与账户', `人工确认 ${label(module)}`, fact.status, fact.reason, fact.confirmed_at, fact.as_of_date, 'data')
    }
    add('snapshot', '估值与账户', '月度快照', h.snapshot.status, h.snapshot.reason, h.snapshot.captured_at, h.snapshot.period_end)
    add('backup', '备份与维护', '备份与恢复', h.backup_restore.provider_status, h.backup_restore.provider_reason,
      h.backup_restore.last_backup?.finished_at ?? receivedAt)
    const cleanupDisabled = (settings?.retention_job.enabled === false || settings?.retention_job.config?.cleanup_enabled === false)
      && !bad.has(h.retention_maintenance.status)
    add('retention', '备份与维护', '数据留存', h.retention_maintenance.status, cleanupDisabled ? 'CLEANUP_DISABLED' : h.retention_maintenance.reason,
      h.retention_maintenance.last_run?.finished_at ?? receivedAt)
    add('maintenance', '备份与维护', '维护记录', h.maintenance.status, h.maintenance.reason, h.maintenance.occurred_at)
    add('storage', '备份与维护', '存储', h.storage.database_status, null)
  }
  for (const policy of [h?.retention_maintenance.current_policy, settings?.retention_policy]) {
    if (policy && !issues.some(row => row.id === 'retention-policy' && row.detail === policy.reason)) {
      add('retention-policy', '备份与维护', '历史数据留存策略', policy.status, policy.reason)
      const issue = issues.find(row => row.id === 'retention-policy' && row.detail === policy.reason)
      if (issue && policy.config) issue.rawReasons = [`观测留存 ${policy.config.observation_days} 天`, `策略版本 ${policy.config.version}`]
    }
  }
  if (risk) issues.push(...riskIssues(risk, riskCheckedAt))
  return issues
}

const ruleIdentity = (key: RuleKey) => JSON.stringify([key.module, key.rule_id, key.rule_version, key.scope])
function riskIssues(risk: Risk, checkedAt: string | null): MonitorIssue[] {
  const groups = new Map<string, { row: MonitorIssue; rules: Map<string, RuleKey>; deps: Set<string>; reasons: Set<string> }>()
  function add(rule: RuleKey | null, dependency: string, reason: string, status: MonitorIssue['status'],
    dates: readonly { as_of_date: string }[], rawReasons: string[], dataStatus?: string) {
    if (reason === 'PURCHASE_CONSTRAINT_MISSING' && (!dataStatus || dataStatus === 'MISSING')) {
      status = '待确认'
      dataStatus = undefined
    }
    const section = status === '待配置' || status === '待确认' ? 'pending' : 'data'
    const module = rule?.module ?? dependency
    const id = `risk:${module}:${dataStatus ?? status}:${reason}`
    let group = groups.get(id)
    if (!group) {
      const row: MonitorIssue = { id, category: '估值与账户', source: label(module), section, status,
        detail: reason, checkedAt, businessDate: null }
      group = { row, rules: new Map(), deps: new Set(), reasons: new Set() }
      groups.set(id, group)
    }
    if (rule) group.rules.set(ruleIdentity(rule), rule)
    group.deps.add(dependency)
    for (const raw of rawReasons) group.reasons.add(raw)
    for (const { as_of_date } of dates) {
      if (!group.row.businessDate || as_of_date > group.row.businessDate) group.row.businessDate = as_of_date
    }
  }

  const configRules = risk.unknown_rules.filter(row => row.reason && row.missing_dependency_ids.includes('configuration'))
  const linked = new Map(configRules.map(row => [ruleIdentity(row.definition), [] as RiskDataIssue[]]))
  for (const issue of risk.data_issues) {
    if (issue.reliable_for_rule && issue.data_status === 'FRESH') continue
    const modules = new Set(issue.affected_rule_keys.map(rule => rule.module))
    if (!modules.size) modules.add(issue.dependency_id)
    for (const key of issue.affected_rule_keys) linked.get(ruleIdentity(key))?.push(issue)
    for (const module of modules) {
      const keys = issue.affected_rule_keys.filter(rule => rule.module === module &&
        (issue.data_status === 'CONFLICT' || !linked.has(ruleIdentity(rule))))
      if (issue.affected_rule_keys.length && !keys.length) continue
      const identities = new Set(keys.map(ruleIdentity))
      const configReasons = configRules.filter(rule => identities.has(ruleIdentity(rule.definition))).map(rule => rule.reason!)
      // The problems drawer retains the original module, data status, and composite diagnostic identity.
      const detail = configReasons.length ? [...new Set([...configReasons.flatMap(reason => reason.split(';').map(part => part.trim())),
        ...(issue.reason === 'MISSING' ? [] : [issue.reason])])].join('; ') : issue.reason
      for (const rule of keys.length ? keys : [null]) {
        add(rule, issue.dependency_id, detail, issue.data_status === 'CONFLICT' ? '异常' : '无法判断',
          issue.input_dates, [detail], issue.data_status)
      }
    }
  }
  // Some published unknown evaluations have no separate data issue. Their actual dependency still matters.
  const represented = new Set([...groups.values()].flatMap(group => [...group.rules.keys()]))
  for (const rule of risk.unknown_rules) {
    const key = ruleIdentity(rule.definition)
    if (linked.has(key) || represented.has(key)) continue
    for (const raw of (rule.reason ?? 'INPUT_UNRELIABLE').split(';').map(value => value.trim()).filter(Boolean)) {
      const dependency = rule.missing_dependency_ids.find(id => raw.startsWith(`${id}:`))
      const reason = dependency ? raw.slice(dependency.length + 1) : raw
      add(rule.definition, dependency ?? rule.missing_dependency_ids[0] ?? rule.definition.module, reason,
        '无法判断', rule.input_dates ?? [], [raw])
    }
  }

  // Each evaluation can report several causes. Join by its full rule key before merging shared causes.
  for (const rule of configRules) {
    const records = linked.get(ruleIdentity(rule.definition))!
    const relatedDates = [...(rule.input_dates ?? []), ...records.flatMap(record => record.input_dates)]
    const parts = rule.reason!.split(';').map(part => {
      const raw = part.trim()
      const dep = rule.missing_dependency_ids.find(id => raw.startsWith(`${id}:`))
      return { raw, dep, reason: dep ? raw.slice(dep.length + 1) : raw }
    }).filter(part => part.reason)
    const causes = parts.map(part => ({
      ...part,
      dependency: part.dep ?? parts.find(other => other.dep && other.reason === part.reason)?.dep
        ?? records.find(item => item.reason === part.reason)?.dependency_id ?? 'configuration',
      records: [] as RiskDataIssue[],
    }))
    for (const record of records) {
      if (record.data_status === 'CONFLICT') continue
      const generic = ['MISSING', 'INPUT_MISSING', 'INPUT_UNRELIABLE'].includes(record.reason)
      const cause = causes.find(item => item.reason === record.reason && item.dependency === record.dependency_id)
        ?? (generic && causes.find(item => item.dependency === record.dependency_id))
      if (cause) cause.records.push(record)
      else if (!(generic && record.reliable_for_rule && !rule.missing_dependency_ids.includes(record.dependency_id))) {
        add(rule.definition, record.dependency_id, record.reason, record.dependency_id === 'configuration' ? '待配置' : '待确认',
          record.input_dates, [record.reason])
      }
    }
    for (const cause of causes) {
      if (records.some(item => item.data_status === 'CONFLICT' && item.dependency_id === cause.dependency)) continue
      const dates = cause.records.length ? cause.records.flatMap(item => item.input_dates)
        : cause.dependency === 'configuration' ? relatedDates : []
      add(rule.definition, cause.dependency, cause.reason, cause.dependency === 'configuration' ? '待配置' : '待确认',
        dates, [cause.raw, ...cause.records.map(item => item.reason)])
    }
  }
  return [...groups.values()].map(({ row, rules, deps, reasons }) => ({ ...row, rules: [...rules.values()],
    dependencies: [...deps], rawReasons: [...reasons], source: row.source + (rules.size > 1 ? `（${rules.size} 项规则）` : '') }))
}
export function groupIssues(issues: readonly MonitorIssue[]) {
  const days = new Map<string, Map<IssueCategory, MonitorIssue[]>>()
  for (const issue of issues) {
    const day = checkDay(issue.checkedAt)
    if (!days.has(day)) days.set(day, new Map())
    const categories = days.get(day)!
    if (!categories.has(issue.category)) categories.set(issue.category, [])
    categories.get(issue.category)!.push(issue)
  }
  return [...days].sort(([a], [b]) => a === '检查日期未知' ? 1 : b === '检查日期未知' ? -1 : b.localeCompare(a)).map(([day, categories]) => ({ day,
    categories: [...categories].sort(([a], [b]) => priority[a] - priority[b]).map(([name, rows]) => ({ name, rows })) }))
}
