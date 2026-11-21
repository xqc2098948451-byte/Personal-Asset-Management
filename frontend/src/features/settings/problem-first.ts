import type { Health, Settings } from './contracts'
import type { FundCheck, FundChecksData } from './fund-checks'
import { checkFields } from './fund-checks'
import { currentIssues } from './monitoring'
import type { Decoded } from '../read/decode'
import { currentData } from '../risk/contracts'
import { operationalReason } from './format'

export type ProblemKind = '采集异常' | '资料待补' | '核验差异' | '运行异常' | '无法判断'
export interface MonitorProblem {
  id: string; root: string; kind: ProblemKind; title: string; impact: string; source: string
  reason: string | null; checkedAt: string | null; businessDate: string | null
  lastSuccess: string | null; nextCheck: string | null; technical: string[]; check?: FundCheck; today?: NonNullable<Lane['today']>
}
type Lane = NonNullable<Health['collectors']['lanes']>[number]
type Risk = Decoded<typeof currentData>
const sourceRoots: Record<string, string> = { SOURCE01: 'fund-nav', SOURCE02: 'fund-metadata', SOURCE04: 'fund-announcements',
  SOURCE05: 'abc-bond', SOURCE06: 'bond-contract', EID_PRODUCT_SUMMARIES: 'fund-fees',
  'fund-nav-refresh': 'fund-nav', 'fund-universe-refresh': 'fund-metadata', 'purchase-constraint-refresh': 'fund-announcements',
  'bond-quote-refresh': 'abc-bond', 'bond-contract-refresh': 'bond-contract', 'fund-product-summary-refresh': 'fund-fees',
  'dividend-nav-refresh': 'dividend-nav', 'gold-nav-refresh': 'gold-nav',
  'dividend-metadata-refresh': 'dividend-metadata', 'gold-metadata-refresh': 'gold-metadata',
  'fund-return-refresh': 'fund-returns', 'dividend-return-refresh': 'dividend-returns', 'gold-return-refresh': 'gold-returns',
  'dividend-product-summary-refresh': 'dividend-fees', 'gold-product-summary-refresh': 'gold-fees',
  'dividend-fee-refresh': 'dividend-fees', 'gold-fee-refresh': 'gold-fees',
  'calendar-refresh': 'calendar', 'yield-curve-refresh': 'yield-curve', 'valuation-risk-refresh': 'valuation' }
const impacts: Record<string, string> = {
  'fund-nav': '部分基金的最新净值、市值与收益暂时无法更新。', 'gold-nav': '黄金基金净值、市值与收益暂时无法更新。',
  'fund-fees': '基金池费率及定投申购费用依据可能不完整。', 'dividend-fees': 'A 股红利基金的综合运作费率暂不完整。',
  'gold-fees': '黄金基金的综合运作费率与收费依据暂不完整。',
  'fund-returns': '部分基金与同期基准的收益偏差暂时无法计算。', 'dividend-returns': '部分红利基金的报告偏差与跟踪偏差暂时无法计算。',
  'gold-returns': '黄金基金与同期基准的收益偏差暂时无法计算。', 'dividend-nav': '部分红利基金的官方净值暂不完整。',
  'fund-announcements': '基金池的申购状态与限额暂时无法更新。', 'fund-metadata': '部分基金的产品身份及管理人资料暂不完整。',
  'abc-bond': '债券行情及依赖该行情的估值指标可能无法更新。', 'bond-contract': '部分债券的现金流、收益率和久期缺少条款依据。',
  'yield-curve': '债券加权基准收益率暂时无法更新。', calendar: '受影响日期的开放日与定投计划日期暂时无法确认。',
  valuation: '账户汇总与规则评估可能仍使用此前的有效估值。',
}
const waits = new Set(['SKIPPED_CALENDAR', 'SKIPPED_BUDGET', 'SOURCE_BUDGET', 'SOURCE_BUDGET_UNAVAILABLE',
  'SOURCE_BUDGET_INTERVAL', 'SOURCE_BUDGET_BACKOFF', 'SOURCE_BUDGET_HOST_BACKOFF', 'SOURCE05_BUDGET_UNAVAILABLE',
  'SOURCE06_UPSTREAM_BACKOFF', 'SOURCE06_REFERENCES_ALREADY_PRESENT', 'NO_CURRENT_QUOTE_OR_PROTECTED_CODE', 'MISSED_SLOT'])
const rank: Record<ProblemKind, number> = { 运行异常: 5, 采集异常: 4, 核验差异: 3, 无法判断: 2, 资料待补: 1 }
const collectionName = (root: string) => impacts[root.startsWith('fund-announcements-') ? 'fund-announcements' : root] ?? '该来源的最新参考行情暂时无法更新；其他独立来源不受此项判断影响。'
export function monitorCadence(root: string) {
  if (['abc-bond', 'yield-curve', 'SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD'].includes(root)) return {
    tier: '交易日重点', standard: '按对应市场日历与采集窗口检查；休市不要求产生新行情。', priority: 0 }
  if (['fund-nav', 'gold-nav', 'dividend-nav'].includes(root)) return {
    tier: '开放日披露', standard: '按基金开放日及已核实的披露安排检查；检查成功但未披露新净值不等于采集失败。', priority: 1 }
  if (root.startsWith('fund-announcements-')) return {
    tier: '每日申购公告', standard: '北京时间 18 至 22 时每小时核验。每个份额使用自己的公告回执。', priority: 1 }
  if (root === 'dividend-metadata' || root === 'gold-metadata') return {
    tier: '每周基金资料', standard: '在本周第一个已确认开放的境内基金交易日复核资料。', priority: 2 }
  if (root.endsWith('returns') || root === 'fund-returns') return {
    tier: '季度 / 年度', standard: '只核对最近完整季度或年度的正式报告；不要求每个交易日有新报告。', priority: 3 }
  if (root.includes('fees') || ['fund-metadata', 'bond-contract', 'calendar', 'fund-announcements'].includes(root)) return {
    tier: '资料变更', standard: '按计划检查新版本，沿用已接纳的有效资料；内容未变化不属于异常。', priority: 2 }
  return { tier: '运行 / 业务', standard: '按对应运行计划或业务事实核对。', priority: 4 }
}
const later = (a: string | null, b: string | null) => a && (!b || Date.parse(a) > Date.parse(b)) ? a : b
const rootFor = (id: string, source: string) => sourceRoots[id.split(':').slice(1).join(':')] ??
  Object.entries(sourceRoots).find(([key]) => source.includes(key))?.[1] ?? id

export function monitorProblems(input: { health: Health | null; settings?: Settings | null; risk?: Risk | null;
  receivedAt?: string | null; riskCheckedAt?: string | null; checks?: FundChecksData | null }) {
  const h = input.health, problems: MonitorProblem[] = []
  const supporting = currentIssues(h, input.risk ?? null, input.receivedAt ?? null, input.settings ?? null, input.riskCheckedAt)
  const pending = supporting.filter(row => row.section === 'pending' || row.section === 'disabled')
  function add(row: MonitorProblem) {
    const previous = problems.find(item => item.root === row.root && (item.reason === row.reason ||
      (row.kind === '采集异常' && item.kind === '采集异常' && (item.reason === 'JOB_ERROR' || row.reason === 'JOB_ERROR')) ||
      item.reason?.includes('COVERAGE_INCOMPLETE') || row.reason?.includes('COVERAGE_INCOMPLETE')))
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
    previous.technical = [...new Set([...previous.technical, ...row.technical])]
  }
  for (const row of supporting.filter(item => item.section !== 'pending' && item.section !== 'disabled')) {
    const root = rootFor(row.id, row.source)
    const isSource = row.category === '数据源' || !!sourceRoots[row.source.replace('采集作业 ', '')]
    const feeCoverage = root === 'fund-fees' && ['EID_PRODUCT_SUMMARY_COVERAGE_INCOMPLETE', 'EID_SUMMARY_MONTHLY_CHECK_PENDING'].includes(row.detail ?? '')
    add({ id: row.id, root, kind: feeCoverage ? '资料待补' : row.status === '异常' ? isSource ? '采集异常' : '运行异常' :
      row.category === '运行服务' ? '无法判断' : '资料待补', title: row.source, source: row.source,
      impact: isSource ? collectionName(root) : row.category === '估值与账户' ? '相关账户指标或规则评估所需依据暂不完整。' : '此项运行证据需核对。',
      reason: row.detail, checkedAt: row.checkedAt, businessDate: row.businessDate, lastSuccess: null, nextCheck: null, technical: [row.id, row.detail ?? 'UNKNOWN'] })
  }
  for (const lane of h?.collectors.lanes ?? []) {
    if (lane.frequency === 'WEEKLY' && lane.status === 'PENDING' && !lane.reason &&
        lane.today?.status === 'NOT_DUE' && !lane.today.unresolved) continue
    if (waits.has(lane.reason ?? '') && lane.status !== 'FAILED') continue
    const missing = lane.status === 'PENDING' && (!!lane.checked_at || /COVERAGE|NOT_PUBLISHED/.test(lane.reason ?? '')) ||
      lane.reason === 'REFERENCE_PHASE_NOT_OBSERVED'
    if (!missing && !['FAILED', 'UNKNOWN'].includes(lane.status)) continue
    const job = h?.collectors.jobs.find(row => sourceRoots[row.job_key] === lane.lane)
    add({ id: `lane:${lane.lane}`, root: lane.lane, kind: lane.status === 'FAILED' ? '采集异常' : missing ? '资料待补' : '无法判断',
      title: `${lane.name}${lane.status === 'FAILED' ? '检查失败' : missing ? '资料尚未齐全' : '结果待核实'}`, source: lane.name,
      impact: collectionName(lane.lane), reason: lane.reason, checkedAt: lane.checked_at, businessDate: lane.business_date,
      lastSuccess: job?.last_success_at ?? null, nextCheck: lane.next_slot, technical: [lane.lane, lane.reason ?? lane.status] })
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
    if (backup && (backup.daily_status !== 'CURRENT' || backup.restore_status !== 'VERIFIED')) add({
      id: 'runtime-backup', root: 'backup', kind: backup.daily_status === 'FAILED' || backup.restore_status === 'FAILED' ? '运行异常' : '资料待补', title: '本地备份或恢复验证需核对',
      impact: '最新备份与恢复证据未同时满足当前要求；独立副本另行记录。', source: '备份巡检',
      reason: backup.error_category, checkedAt: observation.sampled_at, businessDate: null, lastSuccess: backup.last_encrypted_restore_at,
      nextCheck: null, technical: [backup.daily_status ?? 'UNKNOWN', backup.restore_status ?? 'UNKNOWN'] })
  }
  if (observation?.stop_requested || verified && observation.status === 'STOP_REQUIRED') add({ id: 'protective-stop', root: 'protective-stop', kind: '运行异常',
    title: observation?.stop_requested ? '保护性停止已触发' : '巡检要求保护性停止',
    impact: observation?.stop_requested ? '需按受控流程核对原因与恢复条件，页面不会撤销停止标记。' : '独立巡检报告已达到保护条件；停止标记尚未确认，不能视为运行正常。', source: '运行保护',
    reason: observation?.stop_requested ? 'STOP_REQUESTED' : 'STOP_REQUIRED', checkedAt: verified ? observation.sampled_at : null,
    businessDate: null, lastSuccess: null, nextCheck: null, technical: [observation?.stop_requested ? 'STOP_REQUESTED' : 'STOP_REQUIRED'] })
  for (const row of input.checks?.rows ?? []) {
    const affected = checkFields.filter(field => row.comparison[field.key].status !== 'MATCH')
    if (!affected.length) continue
    const differences = affected.filter(field => row.comparison[field.key].status === 'DIFFERENCE')
    add({ id: `check:${row.id}`, root: `check:${row.id}`, kind: differences.length ? '核验差异' : '资料待补',
      title: `${row.fund_code} · ${row.period} 持仓核验`, source: row.module === 'gold' ? '黄金基金月度核验' : '股票基金月度核验',
      impact: differences.length ? `${differences.map(field => field.title).join('、')}与系统预测存在差异，原因尚需核实。` :
        `${affected.map(field => field.title).join('、')}缺少完整计算依据，暂时无法核验。`,
      reason: row.prediction.reasons.join('; ') || null, checkedAt: row.checked_at, businessDate: row.as_of_date,
      lastSuccess: null, nextCheck: null, technical: [row.id], check: row })
  }
  const other: Lane[] = (h?.collectors.lanes ?? []).filter(lane => !problems.some(row => row.root === lane.lane))
  return { problems, pending, other }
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
  if (row.reason?.startsWith('TODAY_')) return ({ TODAY_WINDOW_MISSED: '本轮采集窗口已结束，尚无成功检查结果；不会把此前的检查时间记作本轮完成时间。',
    TODAY_CALENDAR_UNAVAILABLE: '今天所需的市场日历覆盖不完整，无法判断是否应更新。',
    TODAY_DEFINITION_UNAVAILABLE: '当前作业定义未取得，无法核对启用状态与窗口。',
    TODAY_SCHEDULE_UNAVAILABLE: '当前排期或截止依据不可用，需核对后台配置。',
    TODAY_ATTEMPT_FAILED: '本轮任务已记录失败，需核对实际任务结果。' } as Record<string, string>)[row.reason] ?? operationalReason(row.reason)
  if (row.reason?.startsWith('OBSERVATION_')) return ({ OBSERVATION_STALE: '最近巡检记录已过期，不能作为当前正常依据。',
    OBSERVATION_RESULT_INCOMPLETE: '已取得当前巡检记录，但部分检查尚未形成完整结论；已核实的故障仍单独列出。',
    OBSERVATION_BINDING_MISMATCH: '巡检记录与当前运行版本不匹配。', OBSERVATION_EXPIRED: '运行授权期限已过，需核对保护状态。',
    OBSERVATION_CLOCK_INVALID: '巡检时间超前，无法核实记录有效性。' } as Record<string, string>)[row.reason] ?? '未取得可验证的当前独立巡检记录。'
  return operationalReason(row.reason)
}

export function problemGuidance(row: MonitorProblem) {
  if (row.check) return { owner: '使用者核对持仓；计算差异交由维护者排查。',
    next: '对照交易渠道的份额、申购费用及分红信息；有误时在持仓中修改。不要为了消除差异改成预测值。',
    recovery: '下次保存后查看新的核验结果；旧核验记录保留。' }
  if (row.root.startsWith('read:')) return { owner: '使用者可重试读取，持续失败由系统维护者处理。',
    next: '重新读取监控；若登录已失效，重新登录后再试。重复失败时提供本项技术依据。',
    recovery: '读取成功并取得新的观察时间后，再核对当前结论。' }
  if (row.root === 'protective-stop' || ['runtime-services', 'runtime-observation', 'backup'].includes(row.root)) return {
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
