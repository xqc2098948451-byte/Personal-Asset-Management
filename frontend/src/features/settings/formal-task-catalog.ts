import type { Health } from './contracts'
import { collectionJobLane, scheduleRoot } from './problem-first'
import { bondCollectionName } from './bond-collection'

type Collectors = Pick<Health['collectors'], 'jobs' | 'lanes'>
type Lane = NonNullable<Collectors['lanes']>[number]
type Job = Collectors['jobs'][number]
type Service = Pick<Health['collectors']['sources'][number],
  'identifier' | 'enabled' | 'status' | 'last_attempt_at' | 'last_outcome' | 'error_category' | 'pending_count' | 'terminal_failures'>
export type MonitorTaskRow = Lane & { job?: Job; service?: Service }

export const accountRefresh = 'formal-account-refresh'
export const marketDataRetention = 'market-data-retention'
const fxJob = 'fx-rate-refresh'
const taskJobs: Readonly<Record<string, string>> = { 'fx-rate': fxJob, calendar: 'calendar-refresh' }
const jobNames: Record<string, string> = {
  [accountRefresh]: '账号估值与展示更新',
  [marketDataRetention]: '行情数据保留清理',
  [fxJob]: '美元/人民币中间价',
  'fund-product-summary-refresh': '基金产品资料概要刷新',
  'monthly-snapshot': '月末资产快照',
  'market-reference-refresh': '行情参考数据刷新',
}
export const formalJobName = (key: string) => jobNames[key] ?? key

// Display-only task directory. All receipts and timestamps
// come from the current environment and are matched by exact task identity.
const referenceTasks: Pick<Lane, 'lane' | 'name' | 'frequency' | 'groups'>[] = [
  { lane: 'SP500', name: '标普500参考行情', frequency: 'INTRADAY', groups: [] },
  { lane: 'NASDAQ100', name: '纳斯达克100参考行情', frequency: 'INTRADAY', groups: [] },
  { lane: 'SGE_AU9999', name: '国内黄金参考行情', frequency: 'INTRADAY', groups: [] },
  { lane: 'XAU_CFD', name: '国际黄金CFD参考行情', frequency: 'INTRADAY', groups: [] },
  { lane: 'abc-bond', name: bondCollectionName, frequency: 'INTRADAY', groups: [] },
  { lane: 'yield-curve', name: '收盘收益率曲线', frequency: 'DAILY', groups: [] },
  { lane: 'fx-rate', name: formalJobName(fxJob), frequency: 'DAILY', groups: [] },
  { lane: marketDataRetention, name: formalJobName(marketDataRetention), frequency: 'DAILY', groups: [] },
  { lane: 'calendar', name: '官方交易日历', frequency: 'INTRADAY', groups: [] },
  { lane: accountRefresh, name: formalJobName(accountRefresh), frequency: 'INTRADAY', groups: [] },
]
for (const [group, name, scope] of [
  ['SP500', '标普500', 'fund'], ['NASDAQ100', '纳指100', 'fund'],
  ['DIVIDEND', '红利', 'dividend'], ['GOLD', '黄金', 'gold'],
] as const) {
  const key = (kind: string) => scope === 'fund' ? 'fund-' + kind + '-' + group : scope + '-' + kind
  const groups = [group]
  referenceTasks.push(
    { lane: key('nav'), name: name + '基金净值', frequency: 'DAILY', groups },
    { lane: key('announcements'), name: name + '申购状态、限额及公告', frequency: 'DAILY', groups },
    { lane: key('metadata'), name: name + '基金基础资料', frequency: 'WEEKLY', groups },
    { lane: key('fees'), name: name + '基金交易费率', frequency: 'MONTHLY', groups },
    { lane: key('returns'), name: name + '基金季度与年度收益对比', frequency: 'REPORT', groups },
  )
}

export function formalTaskRows(lanes: Lane[], jobs: Job[], sources?: Service[] | null) {
  const byId = new Map(lanes.map(lane => [lane.lane, lane]))
  const byJob = new Map(jobs.map(job => [job.job_key, job]))
  const unconnected = new Set<string>()
  function row(identity: Pick<Lane, 'lane' | 'name' | 'frequency' | 'groups'>): MonitorTaskRow {
    const evidence = byId.get(identity.lane)
    if (evidence) return { ...evidence, name: ['abc-bond', 'fx-rate', marketDataRetention].includes(identity.lane) ? identity.name : evidence.name,
      frequency: evidence.frequency ?? identity.frequency, groups: evidence.groups ?? identity.groups }
    const job = byJob.get(taskJobs[identity.lane] ?? identity.lane)
    if (!job) unconnected.add(identity.lane)
    return { ...identity, job, source_label: null, status: 'UNKNOWN', reason: job?.error_category ?? job?.reason ?? null, round_checked: null, round_expected: null,
      succeeded_count: null, failed_count: null, failed_items: null,
      parents_checked: null, parents_expected: null, round_requests: null,
      checked_at: job?.last_attempt_at ?? null, scheduled_slot: job?.scheduled_slot ?? null,
      business_date: job?.last_success_data_date ?? null, next_slot: null, today: null, source_checks: null }
  }
  const rows = referenceTasks.map(row)
  const known = new Set(rows.map(lane => lane.lane))
  for (const lane of lanes) if (!known.has(lane.lane)) {
    rows.push(lane)
    known.add(lane.lane)
  }
  const representedLanes = new Set(lanes.flatMap(lane => [lane.lane, ...(lane.source_checks ?? []).map(check => check.lane)])
    .flatMap(lane => [lane, scheduleRoot(lane)]))
  const namedJobs = new Set(Object.values(taskJobs))
  for (const job of jobs) if (!namedJobs.has(job.job_key) && !known.has(job.job_key) && !representedLanes.has(collectionJobLane(job.job_key))) {
    rows.push(row({ lane: job.job_key, name: formalJobName(job.job_key), frequency: null, groups: [] }))
  }
  if (sources) for (const service of serviceRows(sources)) {
    if (!known.has(service.lane)) rows.push(service)
  }
  return { rows, unconnected }
}

export function serviceRows(sources: Service[]): MonitorTaskRow[] {
  return Object.entries({
    fmsa_sync: 'FMSA 跨库行情与估值同步', email_alerts: '163 邮箱告警投递',
  }).map(([lane,name]) => {
    const service = sources.find(item => item.identifier === lane)
    return { lane, name, service, frequency:null, groups:[], source_label:null, status:'UNKNOWN',
      reason:null, round_checked:null, round_expected:null, succeeded_count:null, failed_count:null,
      failed_items:null, parents_checked:null, parents_expected:null, round_requests:null,
      checked_at:service?.last_attempt_at ?? null, scheduled_slot:null, business_date:null,
      next_slot:null, today:null, source_checks:null }
  })
}
