import type { Health } from './contracts'
import type { Decoded } from '../read/decode'
import { currentData } from '../risk/contracts'
import { operationalLabel } from './format'
import { label } from '../read/format'

type Risk = Decoded<typeof currentData>
export type IssueCategory = '运行服务' | '数据源' | '估值与账户' | '备份与维护'
export interface MonitorIssue {
  id: string
  category: IssueCategory
  source: string
  status: '异常' | '无法判断'
  detail: string | null
  checkedAt: string | null
  businessDate: string | null
}

const bad = new Set(['DEGRADED', 'PARTIAL', 'FAILED'])
const unknown = new Set(['UNKNOWN', 'NOT_AVAILABLE'])
const priority: Record<IssueCategory, number> = { 运行服务: 0, 数据源: 1, 估值与账户: 2, 备份与维护: 3 }
export function isProblem(status: string): boolean { return bad.has(status) || unknown.has(status) }
function severity(status: string): MonitorIssue['status'] { return bad.has(status) ? '异常' : '无法判断' }
export function checkDay(value: string | null): string {
  if (!value) return '检查日期未知'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return '检查日期未知'
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' }).format(parsed)
}
export function currentIssues(h: Health | null, risk: Risk | null, receivedAt: string | null): MonitorIssue[] {
  const issues: MonitorIssue[] = []
  const add = (id: string, category: IssueCategory, source: string, status: string, detail: string | null,
    checkedAt: string | null = receivedAt, businessDate: string | null = null) => {
    if (isProblem(status)) issues.push({ id, category, source, status: severity(status), detail, checkedAt, businessDate })
  }
  if (h) {
    add('database', '运行服务', '数据库', h.database.status, h.database.reason)
    add('database-schema', '运行服务', '数据库结构', h.database.schema.status, h.database.schema.reason)
    add('scheduler', '运行服务', '调度器', h.scheduler.status, h.scheduler.reason, h.scheduler.observed_at)
    for (const job of h.collectors.jobs) if (job.enabled) add(`job:${job.job_id}`, '运行服务', `采集作业 ${job.job_key}`,
      job.status, job.error_category ?? job.reason, job.last_attempt_at, job.last_success_data_date)
    add('market-refresh', '数据源', '行情刷新', h.market_refresh.status, h.market_refresh.reason,
      receivedAt, h.market_refresh.last_success_data_date)
    if (h.collectors.confirmed_collection) {
      const collection = h.collectors.confirmed_collection
      add('confirmed-collection', '数据源', '已确认来源采集', collection.status, collection.reason)
      for (const source of collection.sources) if (source.enabled !== false) add(`confirmed:${source.source_id}`, '数据源', `${source.source_id} · ${operationalLabel(source.scope)}`,
        source.status, source.reason, source.checked_at ?? source.last_attempt_at, source.business_dates.at(-1) ?? null)
    }
    const confirmedIds = new Set<string>(h.collectors.confirmed_collection?.sources.map(source => source.source_id) ?? [])
    for (const source of h.collectors.sources) if (source.enabled !== false && !confirmedIds.has(source.source_id))
      add(`source:${source.source_id}`, '数据源', source.identifier, source.status,
        source.error_category ?? source.reason, source.last_attempt_at, source.last_success_data_date)
    for (const module of ['equity', 'bond', 'gold', 'cash'] as const) {
      const fact = h.account_confirmations[module]
      add(`account:${module}`, '估值与账户', `人工确认 ${module}`, fact.status, fact.reason, fact.confirmed_at, fact.as_of_date)
    }
    add('snapshot', '估值与账户', '月度快照', h.snapshot.status, h.snapshot.reason, h.snapshot.captured_at, h.snapshot.period_end)
    add('backup', '备份与维护', '备份与恢复', h.backup_restore.provider_status, h.backup_restore.provider_reason,
      h.backup_restore.last_backup?.finished_at ?? receivedAt)
    add('retention', '备份与维护', '数据留存', h.retention_maintenance.status, h.retention_maintenance.reason,
      h.retention_maintenance.last_run?.finished_at ?? receivedAt)
    add('maintenance', '备份与维护', '维护记录', h.maintenance.status, h.maintenance.reason, h.maintenance.occurred_at)
    add('storage', '备份与维护', '存储', h.storage.database_status, null)
  }
  if (risk) {
    const grouped = new Map<string, { module: string; reason: string; status: string; count: number; businessDate: string | null }>()
    for (const issue of risk.data_issues) {
      if (issue.reliable_for_rule && issue.data_status === 'FRESH') continue
      const modules = new Set(issue.affected_rule_keys.map(rule => rule.module))
      if (!modules.size) modules.add(issue.dependency_id)
      for (const module of modules) {
        const key = `${module}:${issue.data_status}:${issue.reason}`
        const existing = grouped.get(key)
        const businessDate = issue.input_dates.at(-1)?.as_of_date ?? null
        if (existing) {
          existing.count += 1
          if (businessDate && (!existing.businessDate || businessDate > existing.businessDate)) existing.businessDate = businessDate
        } else grouped.set(key, { module, reason: issue.reason, status: issue.data_status, count: 1, businessDate })
      }
    }
    for (const [key, item] of grouped) add(`risk:${key}`, '估值与账户',
      `${label(item.module)}${item.count > 1 ? `（${item.count} 项规则）` : ''}`,
      item.status === 'CONFLICT' ? 'DEGRADED' : 'UNKNOWN', item.reason, receivedAt, item.businessDate)
  }
  return issues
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
