import type { Health, Settings } from './contracts'
import { currentIssues, serviceIssues, type MonitorIssue } from './monitoring'
import type { Decoded } from '../read/decode'
import { currentData } from '../risk/contracts'
import { backupAdvice, failureExplanation, failureStage, serviceAdvice, serviceCause, serviceStatus, troubleshooting, type Service,
  collectionFailureGuidance, collectionFailureReason, operationalReason } from './format'
import { bondCollectionName, bondQuoteBudgetSkips, bondQuoteSources } from './bond-collection'

export type ProblemKind = '采集异常' | '资料待补' | '运行异常' | '无法判断'
export interface MonitorProblem {
  id: string; root: string; kind: ProblemKind; title: string; impact: string; source: string
  reason: string | null; checkedAt: string | null; businessDate: string | null
  lastSuccess: string | null; nextCheck: string | null; technical: string[]; today?: NonNullable<Lane['today']>; scheduledSlot?: string | null
  component?: string
  errorSummary?: string | null
  service?: Service
  failureStage?: string | null
  failure?: ReturnType<typeof monitorLaneFailure>
}
type Lane = NonNullable<Health['collectors']['lanes']>[number]
type Risk = Decoded<typeof currentData>
const sourceRoots: Record<string, string> = { SOURCE01: 'fund-nav', SOURCE02: 'fund-metadata', SOURCE04: 'fund-announcements',
  ...Object.fromEntries(bondQuoteSources.map(source => [source, 'abc-bond'])),
  SOURCE06: 'bond-contract', EID_PRODUCT_SUMMARIES: 'fund-fees',
  'fund-portfolio-refresh': 'fund-portfolio',
  'fund-nav-refresh': 'fund-nav', 'fund-universe-refresh': 'fund-metadata', 'purchase-constraint-refresh': 'fund-announcements',
  'purchase-constraint-sp500-refresh': 'fund-announcements-SP500',
  'purchase-constraint-nasdaq100-refresh': 'fund-announcements-NASDAQ100',
  'purchase-constraint-dividend-refresh': 'dividend-announcements',
  'purchase-constraint-gold-refresh': 'gold-announcements',
  'bond-quote-refresh': 'abc-bond', 'bond-contract-refresh': 'bond-contract', 'fund-product-summary-refresh': 'fund-fees',
  'dividend-nav-refresh': 'dividend-nav', 'gold-nav-refresh': 'gold-nav',
  'dividend-metadata-refresh': 'dividend-metadata', 'gold-metadata-refresh': 'gold-metadata',
  'fund-return-refresh': 'fund-returns', 'dividend-return-refresh': 'dividend-returns', 'gold-return-refresh': 'gold-returns',
  'dividend-product-summary-refresh': 'dividend-fees', 'gold-product-summary-refresh': 'gold-fees',
  'dividend-fee-refresh': 'dividend-fees', 'gold-fee-refresh': 'gold-fees',
  'calendar-refresh': 'calendar', 'yield-curve-refresh': 'yield-curve', 'valuation-risk-refresh': 'valuation',
  'fx-rate-refresh': 'fx-rate' }
const impacts: Record<string, string> = {
  'fund-portfolio': '持仓重合分析可能缺少基金底仓披露，穿透权重不完整。',
  'fund-nav': '部分基金的最新净值、市值与收益暂时无法更新。', 'gold-nav': '黄金基金净值、市值与收益暂时无法更新。',
  'fund-fees': '基金池费率及定投申购费用依据可能不完整。', 'dividend-fees': 'A 股红利基金的综合运作费率暂不完整。',
  'gold-fees': '黄金基金的综合运作费率与收费依据暂不完整。',
  'fund-returns': '部分基金与同期基准的收益偏差暂时无法计算。', 'dividend-returns': '部分红利基金的报告偏差与跟踪偏差暂时无法计算。',
  'gold-returns': '黄金基金与同期基准的收益偏差暂时无法计算。', 'dividend-nav': '部分红利基金的官方净值暂不完整。',
  'fund-announcements': '基金池的申购状态与限额暂时无法更新。', 'fund-metadata': '部分基金的产品身份及管理人资料暂不完整。',
  'gold-metadata': '黄金基金的产品资料与收费依据可能不完整。', 'dividend-metadata': '红利基金的产品资料与管理人信息可能不完整。',
  'abc-bond': '部分银行的柜台债券报价及依赖该报价的估值指标可能无法更新。', 'bond-contract': '部分债券的现金流、收益率和久期缺少条款依据。',
  'yield-curve': '债券加权基准收益率暂时无法更新。', calendar: '受影响日期的开放日与定投计划日期暂时无法确认。',
  'fx-rate': '美元固定支出折算将沿用最近有效汇率，暂无法更新当日中间价。',
  valuation: '账户汇总与规则评估可能仍使用此前的有效估值。',
}
const operationalImpacts: Record<string, string> = {
  database: '账户、资产与历史记录可能暂时无法读取或保存。', 'database-schema': '数据库版本或完整性待核对，账户与行情读写可能受影响。',
  scheduler: '后续采集和估值任务可能无法按计划启动。', storage: '数据存储状态尚未核实，记录保存可能受影响。',
  retention: '历史数据的留存或清理任务可能未按要求执行。', maintenance: '最近的维护结果尚未核实，相关服务的恢复状态待确认。',
  'retention-policy': '当前留存策略可能无法覆盖所需的历史资料。请维护者核对保留期限和受保护的历史窗口。',
  snapshot: '历史页缺少部分月末资产数据，相关月份的报告覆盖不完整。',
  backup: '当前本地备份的可用性或恢复验证待核实。',
}
const waits = new Set(['SKIPPED_CALENDAR', 'SKIPPED_BUDGET', 'SOURCE_BUDGET', 'SOURCE_BUDGET_UNAVAILABLE',
  'SOURCE_BUDGET_INTERVAL', 'SOURCE_BUDGET_BACKOFF', 'SOURCE_BUDGET_HOST_BACKOFF', ...bondQuoteBudgetSkips,
  'SOURCE06_UPSTREAM_BACKOFF', 'SOURCE06_REFERENCES_ALREADY_PRESENT', 'NO_CURRENT_QUOTE_OR_PROTECTED_CODE',
  'NO_NEW_QUOTE_FOR_QUERY_CONTEXT', 'MISSED_SLOT',
  'NO_ACTIVE_NAV_TARGETS', 'NAV_MARKET_CLOSED', 'NAV_CATCHUP_ALREADY_COVERED', 'FEE_MONTH_VERIFIED',
  'CALENDAR_NO_CHECK_DUE', 'WEEKLY_FUND_NO_OPEN_DAY',
  'FORMAL_SINGLE_ROUND_PAUSED',
  'WEEKLY_FUND_NO_SLOT_TODAY', 'ORIGINAL_FACT_DATES_RETAINED', 'EID_SUMMARY_MONTHLY_CHECK_PENDING',
  'FUND_GROUP_NO_FEE_ATTEMPT', 'PURCHASE_MONITOR_NOT_YET_CHECKED', 'PURCHASE_MONITOR_IN_PROGRESS',
  'PURCHASE_MONITOR_ALREADY_COMPLETE'])
const rank: Record<ProblemKind, number> = { 运行异常: 4, 采集异常: 3, 无法判断: 2, 资料待补: 1 }
export const collectionJobLane = (key: string) => sourceRoots[key] ?? key
export const scheduleRoot = (lane: string) => lane.startsWith('fund-') ? lane.replace(/-(SP500|NASDAQ100|DIVIDEND|GOLD)$/, '')
  : ['dividend-announcements', 'gold-announcements'].includes(lane) ? 'fund-announcements' : lane
export function collectionImpact(root: string) {
  if (root === 'fund-announcements-SP500' || root === 'fund-announcements-NASDAQ100')
    return `${root.endsWith('SP500') ? '标普 500' : '纳斯达克 100'} 基金中缺少有效公告的份额暂时无法确认申购状态和限额。`
  return impacts[scheduleRoot(root)] ?? '该来源的最新参考行情暂时无法更新。'
}
export function monitorCadence(root: string) {
  if (['abc-bond', 'yield-curve', 'fx-rate', 'SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD'].includes(root)) return {
    tier: '交易日重点', standard: '按对应市场日历与采集窗口检查；休市不要求产生新行情。', priority: 0 }
  if (['fund-nav', 'gold-nav', 'dividend-nav'].includes(scheduleRoot(root))) return {
    tier: '开放日披露', standard: '按基金开放日及已核实的披露安排检查；检查成功但未披露新净值不等于采集失败。', priority: 1 }
  if (root !== 'fund-announcements' && scheduleRoot(root) === 'fund-announcements') return {
    tier: '每日申购公告', standard: '按该任务的北京时间窗口复核。每个份额使用自己的公告回执。', priority: 1 }
  if (['dividend-metadata', 'gold-metadata'].includes(root) ||
    root !== 'fund-metadata' && scheduleRoot(root) === 'fund-metadata') return {
    tier: '每周基金资料', standard: '在基金资料窗口复核，按实际覆盖记录补查。', priority: 2 }
  if (scheduleRoot(root).endsWith('returns')) return {
    tier: '季度 / 年度', standard: '只核对最近完整季度或年度的正式报告；不要求每个交易日有新报告。', priority: 3 }
  if (root.includes('fees') || ['fund-metadata', 'bond-contract', 'calendar', 'fund-announcements'].includes(root)) return {
    tier: '资料变更', standard: '按计划检查新版本，沿用已接纳的有效资料；内容未变化不属于异常。', priority: 2 }
  return { tier: '运行 / 业务', standard: '按对应运行计划或业务事实核对。', priority: 4 }
}
const later = (a: string | null, b: string | null) => a && (!b || Date.parse(a) > Date.parse(b)) ? a : b
const rootFor = (id: string, source: string) => sourceRoots[id.split(':').slice(1).join(':')] ??
  Object.entries(sourceRoots).find(([key]) => source.includes(key))?.[1] ?? id

export function monitorLanes(collectors?: Pick<Health['collectors'], 'lanes' | 'jobs'> | null): Lane[] {
  return (collectors?.lanes ?? []).map(row => {
    const lane = row.lane === 'abc-bond' ? { ...row, name: bondCollectionName } : row
    if (lane.source_checks || lane.succeeded_count != null) return lane
    const state = lane.today
    if (state?.status !== 'OVERDUE' || lane.status === 'FAILED' || !state.window_start ||
      !lane.scheduled_slot || Date.parse(lane.scheduled_slot) !== Date.parse(state.window_start)) return lane
    const windowStart = Date.parse(state.window_start)
    const skipped = collectors?.jobs.find(job => sourceRoots[job.job_key] === scheduleRoot(lane.lane) &&
      job.status === 'SKIPPED' && job.scheduled_slot && Date.parse(job.scheduled_slot) === windowStart)
    const reason = skipped && (skipped.error_category ?? skipped.reason ?? lane.reason)
    if (!reason || reason === 'MISSED_SLOT' || !waits.has(reason)) return lane
    return { ...lane, today: { ...state, status: 'NOT_DUE', reason } }
  })
}

export function monitorEvidence(collectors?: Pick<Health['collectors'], 'lanes' | 'jobs'> | null) {
  return monitorLanes(collectors).flatMap(lane => lane.source_checks?.length
    ? lane.source_checks.map(check => ({ root: lane.lane, evidence: {
      ...lane, ...check, error_summary: check.error_summary, name: `${lane.name} · ${check.name}`,
    } }))
    : [{ root: lane.lane, evidence: lane }]).filter(({ evidence }) =>
      evidence.today?.phase !== 'DISABLED' && evidence.today?.status !== 'DISABLED' &&
      !collectors?.jobs.some(job => job.enabled === false && (evidence.producer_job_key
        ? job.job_key === evidence.producer_job_key : collectionJobLane(job.job_key) === evidence.lane)))
}

export function collectionProblemEvidence(root: string, lane: Lane, detail: string[] = []) {
  return { id: `lane:${lane.lane}`, root, source: lane.name, impact: collectionImpact(root),
    reason: lane.reason, checkedAt: lane.checked_at, businessDate: lane.business_date, nextCheck: lane.today?.next_start ?? lane.next_slot,
    today: lane.today ?? undefined, component: lane.source_checks ? lane.lane : undefined,
    failure: monitorLaneFailure(lane), errorSummary: lane.error_summary,
    technical: [lane.lane, ...detail, ...(lane.failed_items ?? []).map(item => [item.code, item.reason].filter(Boolean).join(' · '))] }
}

export function monitorWindowErrorSummary(problem: MonitorProblem, lane?: Lane) {
  if (problem.kind === '采集异常' && lane?.today?.status === 'FAILED' &&
    lane.scheduled_slot === lane.today.window_start && problem.reason === lane.today.reason) {
    return lane.error_summary
  }
}

type LaneFailure = Pick<Lane, 'lane' | 'status' | 'reason'> &
  Partial<Pick<Lane, 'succeeded_count' | 'failed_count' | 'failed_items' | 'today' | 'next_slot'>>
const unparsedReasons = new Set(['UNSUPPORTED_OR_AMBIGUOUS_NOTICE', 'NOTICE_IDENTITY_OR_DATE_UNVERIFIED',
  'UNRESOLVED_SHARE_SCOPE', 'UNRESOLVED_CUSTOMER_SCOPE', 'NOTICE_CORRECTION_SCOPE_UNVERIFIED',
  'INVALID_NOTICE_INPUT', 'NOTICE_PARSE_FAILED'])

export function monitorLaneFailure(lane: LaneFailure) {
  if (lane.status !== 'FAILED' && lane.status !== 'PARTIAL') return undefined
  if (lane.succeeded_count == null && lane.failed_count == null && !lane.failed_items?.length) return undefined

  const announcement = scheduleRoot(lane.lane) === 'fund-announcements'
  const scheduled = !!(lane.today?.next_start ?? lane.next_slot)
  const byReason = new Map<string | null, Map<string, string | null>>()
  for (const item of lane.failed_items ?? []) {
    const codes = byReason.get(item.reason) ?? new Map<string, string | null>()
    codes.set(item.code, codes.get(item.code) ?? item.detail ?? null)
    byReason.set(item.reason, codes)
  }
  const groups = [...byReason].map(([reason, codes]) => ({
    reason, label: collectionFailureReason(reason), codes: [...codes.keys()].sort(), details: codes,
    ...collectionFailureGuidance(reason, announcement, scheduled),
  })).sort((a, b) => b.codes.length - a.codes.length)
  const failed = lane.failed_count ?? (lane.failed_items ? lane.failed_items.length : null)
  const breakdown = groups.map(group => `${group.codes.length} 项${group.label}`)
  const missing = failed == null ? 0 : failed - groups.reduce((count, group) => count + group.codes.length, 0)
  if (missing > 0 && groups.length) breakdown.push(`${missing} 项原因待核对`)
  const unparsed = groups.length > 0 && missing <= 0 && groups.every(group => unparsedReasons.has(group.reason ?? ''))
  const retained = groups.length === 1 && groups[0]?.reason === 'RELATED_NOTICE_PARSE_PENDING' ? '（原生效限额继续适用）' : ''
  const counts = [
    lane.succeeded_count != null ? `已成功 ${lane.succeeded_count} 项` : '',
    failed == null ? '' : `${failed} 项${unparsed ? '未解析' : '待处理'}`,
  ].filter(Boolean).join('，')
  const automatic = groups.length ? groups : [collectionFailureGuidance(lane.reason, announcement, scheduled)]
  const retry = automatic.some(group => group.automatic && !group.laterDay) ? '待续查项目将按计划自动复核'
    : automatic.some(group => group.laterDay) ? '待解析项目将在后续日期自动复核' : ''
  return { groups, summary: counts + (breakdown.length ? `：${breakdown.join('，')}${retained}` : ''), retry }
}

function riskProblem(row: MonitorIssue): MonitorProblem {
  const rules = row.rules ?? []
  const module = row.source.replace(/（\d+ 项规则）$/, '')
  let title = `${module} · ${operationalReason(row.detail)}`
  let impact = `${module}的${rules.length} 项规则缺少可靠依据，当前无法判断是否达到提示条件。`
  if (row.detail === 'EXECUTION_POLICY_MISSING') {
    title = '申购状态的风险提示规则待补全'
    impact = '当前缺少申购状态对应的风险级别，无法确定正常、限额或暂停申购时应给出的提示。'
  } else if (row.detail === 'PURCHASE_CONSTRAINT_MISSING') {
    title = '基金申购状态缺少公告依据'
    const holdings = new Set(rules.map(rule => rule.scope))
    impact = `${holdings.size} 项持仓缺少有效申购公告，暂时无法判断能否申购及适用限额。基金代码待核实。`
  } else if (row.detail === 'TARGET_OR_TOLERANCE_MISSING') {
    title = `${module}的目标范围待补全`
    impact = `当前缺少目标范围或允许偏离的幅度，${module}暂时无法判断是否越界。`
  } else if (row.detail === 'YTM_MODE_MISSING') {
    title = '债券收益率的评估方式待确定'
    impact = '策略缺少收益率评估方式，当前无法判断组合收益率是否达到目标。'
  }
  return { id: row.id, root: row.id, kind: row.status === '异常' || row.status === '无法判断' ? '无法判断' : '资料待补',
    title, source: row.source, impact, reason: row.detail, checkedAt: row.checkedAt, businessDate: row.businessDate,
    lastSuccess: null, nextCheck: null, technical: [...new Set([
      ...rules.map(rule => [rule.module, rule.rule_id, rule.rule_version, rule.scope].join(' · ')),
      ...(row.dependencies ?? []), ...(row.rawReasons ?? [])])] }
}

function serviceProblem(service: Service): MonitorProblem {
  const status = serviceStatus(service)
  const disabled = status === 'DISABLED'
  const email = service.identifier === 'email_alerts'
  const name = email ? '邮件告警' : 'FMSA 跨库同步'
  const kind = disabled ? '资料待补' : ['NEVER_RUN', 'UNKNOWN', 'NOT_AVAILABLE'].includes(status) ? '无法判断' : '运行异常'
  return { id: 'source:' + service.identifier, root: service.identifier, service, kind, source: name,
    title: name + (disabled ? '已停用' : status === 'STALE' ? '心跳过期' : status === 'NEVER_RUN' ? '尚未运行' :
      kind === '运行异常' ? '异常' : '待核实'),
    impact: email ? '重要提醒可能无法通过邮件送达。' : '另一套系统中的行情和估值可能仍是旧数据。',
    reason: disabled ? status : service.error_category ?? status, checkedAt: service.last_attempt_at,
    businessDate: null, lastSuccess: service.last_success_at, nextCheck: disabled ? null : service.next_retry_at,
    technical: [service.identifier, status, service.failure_stage, service.error_category].filter((v): v is string => !!v) }
}

export function serviceProblems(sources?: Service[] | null) {
  return serviceIssues(sources).map(row => serviceProblem(row.service))
}

export function monitorProblems(input: { health: Health | null; settings?: Settings | null; risk?: Risk | null;
  receivedAt?: string | null; riskCheckedAt?: string | null }) {
  const h = input.health, problems: MonitorProblem[] = []
  const combined = new Set(h?.collectors.lanes?.filter(lane => lane.source_checks?.length).map(lane => lane.lane))
  const supporting = currentIssues(h, input.risk ?? null, input.receivedAt ?? null, input.settings ?? null, input.riskCheckedAt)
  const feeItems = h?.collectors.sources.find(row => (row.collection_source_id ?? row.identifier) === 'EID_PRODUCT_SUMMARIES')?.items
  const onlyMonthlyChecks = !!feeItems?.length && feeItems.every(row => row.status === 'HEALTHY' ||
    row.status === 'UNKNOWN' && row.reason === 'EID_SUMMARY_MONTHLY_CHECK_PENDING' &&
    (row.issues ?? []).every(reason => reason === row.reason))
  function add(row: MonitorProblem) {
    const previous = problems.find(item => item.root === row.root && item.component === row.component && (item.reason === row.reason ||
      (row.kind === '采集异常' && item.kind === '采集异常' &&
        (item.checkedAt && item.checkedAt === row.checkedAt || item.scheduledSlot && item.scheduledSlot === row.scheduledSlot) &&
        (item.reason === 'JOB_ERROR' || row.reason === 'JOB_ERROR'))))
    if (!previous) { problems.push(row); return }
    // Same root/cause: retain worst state and real newest attempt, combine effects.
    const checkedAt = later(previous.checkedAt, row.checkedAt)
    if (rank[row.kind] > rank[previous.kind] || rank[row.kind] === rank[previous.kind] &&
      previous.reason === 'JOB_ERROR' && row.reason && row.reason !== 'JOB_ERROR')
      Object.assign(previous, { kind: row.kind, title: row.title, reason: row.reason })
    previous.checkedAt = checkedAt
    previous.businessDate = later(previous.businessDate, row.businessDate)
    previous.nextCheck = previous.nextCheck ?? row.nextCheck
    previous.lastSuccess = later(previous.lastSuccess, row.lastSuccess)
    previous.scheduledSlot ??= row.scheduledSlot
    previous.today ??= row.today
    previous.failure ??= row.failure
    previous.technical = [...new Set([...previous.technical, ...row.technical])]
  }
  for (const row of supporting) {
    if (row.service) { add(serviceProblem(row.service)); continue }
    if (row.section === 'disabled') continue
    if (row.id.startsWith('risk:')) {
      if (row.rules?.length) add(riskProblem(row))
      continue
    }
    if (row.section === 'pending' && row.detail !== 'SOURCE_ACTIVATION_UNVERIFIED') continue
    // Routine background work can have a PARTIAL aggregate while its current task is progressing.
    if (['BACKUP_RUNNING', 'EID_SUMMARY_MONTHLY_CHECK_PENDING'].includes(row.detail ?? '') &&
      ['PARTIAL', 'RUNNING'].includes(row.observedStatus ?? '')) continue
    const directJob = h?.collectors.jobs.find(job => row.id === `job:${job.job_id}`)
    const root = directJob ? collectionJobLane(directJob.job_key) : rootFor(row.id, row.source)
    const job = directJob ?? h?.collectors.jobs.find(job =>
      sourceRoots[job.job_key] === root && job.last_attempt_at && job.last_attempt_at === row.checkedAt)
    const isSource = row.category === '数据源' || !!(job && sourceRoots[job.job_key])
    const missingCoverage = row.observedStatus === 'PARTIAL' && (root === 'fund-fees' && row.detail === 'EID_PRODUCT_SUMMARY_COVERAGE_INCOMPLETE'
      || root === 'snapshot' && row.detail === 'INCOMPLETE_COVERAGE')
    if (root === 'fund-fees' && missingCoverage && onlyMonthlyChecks) continue
    add({ id: row.id, root, kind: missingCoverage ? '资料待补' : row.status === '异常' ? isSource ? '采集异常' : '运行异常' :
      '无法判断', title: row.id === 'snapshot' ? '月末资产快照覆盖不完整' : row.source, source: row.source,
      impact: isSource ? collectionImpact(root) : operationalImpacts[root] ?? (row.category === '估值与账户'
        ? '相关账户指标或规则评估所需依据暂不完整。' : `${row.source}的下次计划或处理结果尚待核实。`),
      reason: row.detail, checkedAt: row.checkedAt, businessDate: row.businessDate, lastSuccess: job?.last_success_at ?? null, nextCheck: null,
      errorSummary: job?.error_summary,
      technical: [row.id, ...(directJob ? [directJob.job_key] : []), row.detail ?? 'UNKNOWN', ...(row.rawReasons ?? [])], scheduledSlot: job?.scheduled_slot,
      component: combined.has(root) ? root : undefined })
  }
  const snapshotJob = h?.collectors.jobs.find(job => job.job_key === 'monthly-snapshot')
  const recorded = snapshotJob?.last_success_data_date
  if (h && recorded && (!h.snapshot.period_end || h.snapshot.period_end < recorded)) add({
    id: 'snapshot:missing', root: 'snapshot', kind: '资料待补', title: '已归档月份缺少历史快照',
    impact: `${recorded.slice(0, 7)} 的快照任务有成功记录，历史页尚无对应月末资产记录。`,
    source: '月度快照', reason: 'NO_SNAPSHOT_RECORD', checkedAt: snapshotJob.last_success_at, businessDate: recorded,
    nextCheck: null, lastSuccess: snapshotJob.last_success_at, technical: ['monthly-snapshot', 'NO_SNAPSHOT_RECORD'] })
  if (h) {
    const backup = h.backup_restore
    for (const [record, reason, title] of [
      [backup.last_backup, 'BACKUP_FAILED', '本地备份失败'],
      [backup.restore_test, 'RESTORE_TEST_FAILED', '本地恢复验证失败'],
    ] as const) {
      if (record?.status === 'FAILED') add({ id: `backup:${reason}`, root: 'backup', kind: '运行异常',
        title, impact: reason === 'BACKUP_FAILED' ? '这次备份未产生可用的恢复点。' : '这次恢复验证未能确认备份可以还原。',
        source: '本地备份记录', reason, checkedAt: record.finished_at ?? record.started_at, businessDate: null,
        nextCheck: null, lastSuccess: null, technical: [reason, ...(record.error_category ? [record.error_category] : [])] })
    }
  }
  for (const { root, evidence: lane } of monitorEvidence(h?.collectors)) {
    if (lane.today?.phase === 'DISABLED' || lane.today?.status === 'DISABLED') continue
    if (lane.status === 'PENDING' && !lane.reason && ['WAITING', 'NOT_DUE'].includes(lane.today?.status ?? '')) continue
    if (lane.today?.status === 'NOT_DUE' && waits.has(lane.today.reason ?? '') && !lane.reason && lane.status !== 'FAILED') continue
    if (lane.lane === 'fund-fees' && lane.status === 'PENDING' && onlyMonthlyChecks && lane.reason === 'EID_PRODUCT_SUMMARY_COVERAGE_INCOMPLETE') continue
    if (waits.has(lane.reason ?? '') && lane.status !== 'FAILED') continue
    const missing = lane.status === 'PENDING' && (!!lane.checked_at || /COVERAGE|NOT_PUBLISHED/.test(lane.reason ?? '')) ||
      lane.reason === 'REFERENCE_PHASE_NOT_OBSERVED'
    const failed = lane.status === 'FAILED' || lane.status === 'PARTIAL'
    if (!missing && !failed && lane.status !== 'UNKNOWN') continue
    const job = h?.collectors.jobs.find(row => sourceRoots[row.job_key] === lane.lane)
    const title = lane.status === 'PARTIAL' ? '部分成功' : failed ? '检查失败' : missing ? '资料尚未齐全' : '结果待核实'
    add({ ...collectionProblemEvidence(root, lane, [lane.reason ?? lane.status]),
      kind: failed ? '采集异常' : missing ? '资料待补' : '无法判断', title: `${lane.name}${title}`,
      lastSuccess: job?.last_success_at ?? null, scheduledSlot: lane.scheduled_slot })
  }
  const observation = h?.runtime_observation
  const verified = !!observation && !observation.reason
  if (h && (!verified || observation?.status === 'UNKNOWN' ||
    !['pam-web.service', 'pam-caddy.service'].every(name => observation?.units.some(unit => unit.unit === name && unit.active !== null && unit.failed !== null)))) add({ id: 'runtime-observation', root: 'runtime-observation', kind: '无法判断',
    title: '独立运行观察暂不可用', impact: '网页、HTTPS、应用资源和备份巡检状态暂时无法核实。', source: '独立巡检',
    reason: observation?.reason ?? (verified ? 'OBSERVATION_RESULT_INCOMPLETE' : 'OBSERVATION_PROFILE_UNVERIFIED'), checkedAt: observation?.sampled_at ?? null,
    businessDate: null, lastSuccess: null, nextCheck: null, technical: [observation?.reason ?? (verified ? 'OBSERVATION_RESULT_INCOMPLETE' : 'OBSERVATION_PROFILE_UNVERIFIED')] })
  // A verified but incomplete aggregate can still contain decisive failures.
  if (verified) {
    const failed = observation.units.filter(unit => unit.failed === true || unit.active === false)
    if (failed.length || observation.tls_alive !== 'ALIVE' || observation.database_integrity !== 'PASSED') add({
      id: 'runtime-services', root: 'runtime-services', kind: failed.length || observation.database_integrity === 'FAILED' ? '运行异常' : '无法判断',
      title: '服务或安全检查需核对', impact: '部分服务、HTTPS 或数据库完整性未取得正常证据。', source: '独立巡检',
      reason: null, checkedAt: observation.sampled_at, businessDate: null, lastSuccess: null, nextCheck: null,
      technical: [...failed.map(row => row.unit), observation.tls_alive, observation.database_integrity] })
    const backup = observation.backup
    if (backup) {
      for (const item of [
        { id: 'runtime-backup', status: backup.daily_status, good: 'CURRENT', title: '本地日备份',
          impact: '最新业务记录能否从日备份还原尚未确认。', failure: 'BACKUP_FAILED', lastSuccess: null },
        { id: 'runtime-restore', status: backup.restore_status, good: 'VERIFIED', title: '加密恢复验证',
          impact: '尚无法确认加密备份可以还原。', failure: 'RESTORE_TEST_FAILED', lastSuccess: backup.last_encrypted_restore_at },
      ]) {
        if (item.status === item.good) continue
        const failed = item.status === 'FAILED'
        const overdue = item.status?.startsWith('OVERDUE')
        add({ id: item.id, root: 'backup', kind: failed || overdue ? '运行异常' : '无法判断',
          title: item.title + (failed ? '失败' : overdue ? '已逾期' : '待核实'), impact: item.impact, source: '备份巡检',
          reason: failed ? item.failure : item.id + ':' + (item.status ?? 'UNKNOWN'),
          checkedAt: observation.sampled_at, businessDate: null, lastSuccess: item.lastSuccess, nextCheck: null,
          technical: [item.status ?? 'UNKNOWN', ...(failed && backup.error_category ? [backup.error_category] : [])] })
      }
    }
  }
  if (observation?.stop_requested || verified && observation.status === 'STOP_REQUIRED') add({ id: 'protective-stop', root: 'protective-stop', kind: '运行异常',
    title: observation?.stop_requested ? '保护性停止已触发' : '巡检要求保护性停止',
    impact: observation?.stop_requested ? '需按受控流程核对原因与恢复条件，页面不会撤销停止标记。' : '独立巡检报告已达到保护条件；停止标记尚未确认，不能视为运行正常。', source: '运行保护',
    reason: observation?.stop_requested ? 'STOP_REQUESTED' : 'STOP_REQUIRED', checkedAt: verified ? observation.sampled_at : null,
    businessDate: null, lastSuccess: null, nextCheck: null, technical: [observation?.stop_requested ? 'STOP_REQUESTED' : 'STOP_REQUIRED'] })
  const other: Lane[] = (h?.collectors.lanes ?? []).filter(lane => !problems.some(row => row.root === lane.lane))
  return { problems, other }
}

export function problemGroups(rows: readonly MonitorProblem[]) {
  return (Object.keys(rank) as ProblemKind[]).sort((a, b) => rank[b] - rank[a]).flatMap(kind => {
    const selected = rows.filter(row => row.kind === kind)
    if (!selected.length) return []
    return [{ kind, count: selected.length, rows: selected.sort((a, b) =>
      monitorCadence(a.root).priority - monitorCadence(b.root).priority ||
      (b.checkedAt ? Date.parse(b.checkedAt) : 0) - (a.checkedAt ? Date.parse(a.checkedAt) : 0)) }]
  })
}

export function problemReason(row: MonitorProblem): string {
  if (row.service) return serviceCause(row.service)
  if (row.failureStage) return failureStage(row.failureStage) + '时失败'
  if (row.errorSummary && (row.id.startsWith('job:') || row.reason?.startsWith('WORKER_')))
    return failureExplanation(row.reason, row.errorSummary)
  if (row.root.startsWith('backup:') && row.reason === 'FAILED') return '本轮执行失败，尚未记录失败环节。'
  if (row.root === 'scheduler' && !row.reason) return '未取得有效的调度心跳或运行授权。'
  if (!row.reason) return row.failure?.summary || '当前记录未说明具体原因，需核对最近回执。'
  if (row.reason?.startsWith('runtime-backup:') || row.reason?.startsWith('runtime-restore:')) return row.title
  if (row.reason?.startsWith('OBSERVATION_')) return ({ OBSERVATION_STALE: '最近巡检记录已过期，不能作为当前正常依据。',
    OBSERVATION_RESULT_INCOMPLETE: '已取得当前巡检记录，但部分检查尚未形成完整结论；已核实的故障仍单独列出。',
    OBSERVATION_BINDING_MISMATCH: '巡检记录与当前运行版本不匹配。', OBSERVATION_EXPIRED: '运行授权期限已过，需核对保护状态。',
    OBSERVATION_CLOCK_INVALID: '巡检时间超前，无法核实记录有效性。' } as Record<string, string>)[row.reason] ?? '未取得可验证的当前独立巡检记录。'
  return operationalReason(row.reason)
}

export function problemGuidance(row: MonitorProblem) {
  if (row.service) {
    return { owner: '请系统维护者核对。', next: serviceAdvice(row.service),
      recovery: '核对最新服务心跳和实际同步或投递结果。' }
  }
  if (row.root.startsWith('backup:')) return { owner: '请系统维护者核对。', next: backupAdvice,
    recovery: '确认本轮备份、恢复验证和独立副本均有成功记录。' }
  if (row.root.startsWith('runtime:') || row.reason?.startsWith('WORKER_') || ['STOP_REQUESTED', 'STOP_REQUIRED'].includes(row.reason ?? ''))
    return { owner: '请系统维护者核对。', next: troubleshooting(row.reason), recovery: '复查最新巡检或任务回执，确认异常已消除。' }
  if (row.root.startsWith('risk:')) return {
    owner: '系统维护者处理。',
    next: row.reason === 'EXECUTION_POLICY_MISSING' ? '核对当前策略中申购状态与风险提示级别的对应关系。'
      : row.reason === 'PURCHASE_CONSTRAINT_MISSING' ? '按受影响的基金份额核对申购公告、有效日期与限额。'
      : '根据关联规则核对策略参数和已发布的输入资料。',
    recovery: '新估值发布后，查看这些规则是否已能给出结论。' }
  if (row.root === 'snapshot') return { owner: '系统维护者处理。', next: '核对对应月份的快照任务、归档记录与覆盖范围。',
    recovery: '在历史页确认相应月份及资产数据可以查看。' }
  if (row.root.startsWith('read:')) return { owner: '使用者可重试读取，持续失败由系统维护者处理。',
    next: '重新读取监控；若登录已失效，重新登录后再试。重复失败时提供本项技术依据。',
    recovery: '读取成功并取得新的观察时间后，再核对当前结论。' }
  if (['protective-stop', 'display-stop', 'runtime-services', 'runtime-observation', 'backup'].includes(row.root)) return {
    owner: '系统维护者处理。', next: '将技术依据交给维护者核对服务、备份与运行记录；保护停止只能按受控恢复流程处理。重新读取不会重启服务或撤销保护。',
    recovery: '取得新的成功巡检或备份验证记录，且停止状态已按流程核实后确认恢复。' }
  if (row.root.startsWith('account:')) return { owner: '使用者核对相应资产事实。',
    next: '在相应资产页补录或校对份额、成本及日期；不要重复添加已保存的记录。',
    recovery: '新估值发布后重新读取，确认相关指标已有完整依据。' }
  const collection = row.kind === '采集异常' || monitorCadence(row.root).priority < 4
  return { owner: collection ? '系统维护者核对采集任务与来源资料。' : '系统维护者核对计算输入与运行记录。',
    next: collection ? '先查看当前原因和下一计划。内容未变化无需补录；检查失败需由维护者排查连接、解析或资料缺口。重新读取只查看结果，不会重新采集。' :
      '提供本项技术依据给维护者；已有数据继续保留，缺失数据不能通过重复刷新补齐。',
    recovery: '下一次计划检查成功后重新读取，核对来源覆盖和业务日期；仅任务成功不代表全部资料已齐全。' }
}
