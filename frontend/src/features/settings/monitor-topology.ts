import { errorSummary, isService, operationalLabel, operationalReason, retryHint, serviceCause, serviceStatus } from './format'
import { record } from '../read/decode'
import { readAdminHealth, type AdminHealth } from './contracts'
import { formalJobName, type MonitorTaskRow } from './formal-task-catalog'
import { collectionImpact, monitorEvidence, monitorLaneFailure, collectionJobLane, scheduleRoot, type MonitorProblem } from './problem-first'
import { bondQuoteSources } from './bond-collection'

export type EntityType = 'source' | 'job' | 'dataset' | 'consumer' | 'service'
export type Hops = 1 | 'full'
export type Evidence = 'OBSERVED' | 'DECLARED'
export interface Entity {
  id: string
  type: EntityType
  label: string
  status: string
  evidence: Evidence
  lanes: string[]
  jobKey?: string
  sourceIdentifier?: string
  lastSuccess?: string | null
  version?: number
  versionLabel?: string
  successLabel?: string
  runId?: string
  channel?: Channel
  abnormal?: boolean
}
export interface Edge { source: string; target: string; evidence: Evidence }
export interface Topology { nodes: Entity[]; edges: Edge[]; diagnoses?: Map<string, Diagnosis> }

export function traverse(edges: Edge[], id: string, direction: 'upstream' | 'downstream', hops: Hops) {
  const visited = new Set([id])
  const queue = [id]
  const next = new Map<string, string[]>()
  for (const { source, target } of edges) {
    const [from, to] = direction === 'upstream' ? [target, source] : [source, target]
    if (!next.has(from)) next.set(from, [])
    next.get(from)!.push(to)
  }
  for (const current of queue) {
    for (const neighbor of next.get(current) ?? []) if (!visited.has(neighbor)) {
      visited.add(neighbor)
      queue.push(neighbor)
    }
    if (hops === 1) break
  }
  return queue.slice(1)
}

// Reverse the existing exact mapping. A split announcement job takes precedence over the shared schedule.
const keys = [
  'fund-portfolio-refresh', 'fund-nav-refresh', 'fund-universe-refresh', 'fund-product-summary-refresh', 'fund-return-refresh',
  'purchase-constraint-refresh', 'purchase-constraint-sp500-refresh', 'purchase-constraint-nasdaq100-refresh',
  'purchase-constraint-dividend-refresh', 'purchase-constraint-gold-refresh',
  'bond-quote-refresh', 'bond-contract-refresh', 'yield-curve-refresh', 'calendar-refresh',
  'fx-rate-refresh', 'valuation-risk-refresh',
  ...['gold', 'dividend'].flatMap(group => ['metadata', 'nav', 'return', 'fee'].map(kind => group + '-' + kind + '-refresh')),
]
const defaults = new Map(keys.map(key => [collectionJobLane(key), key]))
const references = new Set(['SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD'])
const sources = ['SOURCE01', 'SOURCE02', 'SOURCE04', 'SOURCE06', 'EID_PRODUCT_SUMMARIES', ...bondQuoteSources]

function consumer(lane: string) {
  if (lane === 'fund-portfolio') return ['fund-overlap', '持仓重合分析']
  if (references.has(lane)) return ['reference', '参考行情']
  if (['abc-bond', 'bond-contract', 'yield-curve'].includes(lane)) return ['bonds', '债券分析']
  if (lane === 'fx-rate') return ['cash', '固定支出']
  if (lane === 'calendar' || scheduleRoot(lane) === 'fund-announcements') return ['purchase', '申购计划']
  if (lane === 'monthly-snapshot') return ['history', '历史报告']
  if (lane.endsWith('-returns')) return ['returns', '收益对比']
  if (lane.endsWith('-fees') || lane.endsWith('-metadata')) return ['funds', '基金资料']
  if (lane.endsWith('-nav') || lane === 'valuation' || lane === 'formal-account-refresh') return ['valuation', '账户估值']
  return ['monitor', '任务监控']
}

type Registered = NonNullable<AdminHealth['collectors']['sources']>[number] & {
  collection_source_id?: string | null
  evidence_scope?: string | null
}
interface Channel {
  total: number
  failed: number
  degraded: number
  partial: number
  unknown: number
  unhealthySamples: string[]
  unmapped: string[]
  receipt?: string
}
const scopeRank = new Map([['SOURCE_IDENTIFIER', 1], ['MARKET_SOURCE_REVISION', 2], ['EXACT_CNY_SHARE', 3]])
const canonical = new Set([...sources, 'SOURCE03', ...references, 'UDR015_CLOSING_YIELD', 'calendar', 'fx-rate'])

// The shared admin decoder projects service fields only. Admit just these two additional enums.
export function readMonitorHealth(raw: unknown) {
  const health = readAdminHealth(raw)
  const input = record(record(record(raw).data).collectors).sources
  if (Array.isArray(input)) health.collectors.sources?.forEach((item: Registered, index) => {
    const { collection_source_id: channel, evidence_scope: scope } = record(input[index])
    if (typeof channel === 'string' && canonical.has(channel)) item.collection_source_id = channel
    if (typeof scope === 'string' && scopeRank.has(scope)) item.evidence_scope = scope
  })
  return health
}

export function groupSources(health: AdminHealth | null, services = new Set<string>()) {
  const groups = new Map<string, Channel>()
  const latest = new Map<string, Registered>()
  const time = (row: Registered) => row.last_attempt_at ? Date.parse(row.last_attempt_at) : -Infinity
  const rank = (row: Registered) => scopeRank.get(row.evidence_scope ?? '') ?? 0
  for (const item of health?.collectors.sources ?? []) {
    const id = item.identifier
    if (isService(id) || services.has(id) || Object.hasOwn(health?.formal_runtime?.units ?? {}, id)) continue
    const previous = latest.get(id)
    if (!previous || time(item) > time(previous) || (time(item) === time(previous) && rank(item) > rank(previous)))
      latest.set(id, item)
  }
  for (const item of latest.values()) {
    const key = item.collection_source_id ?? (canonical.has(item.identifier) ? item.identifier : 'unmapped')
    const group: Channel = groups.get(key) ?? { total: 0, failed: 0, degraded: 0, partial: 0, unknown: 0,
      unhealthySamples: [], unmapped: [] }
    groups.set(key, group)
    group.total++
    if (key === 'unmapped') group.unmapped.push(item.identifier + ' · ' + item.status)
    if (item.status === 'FAILED') group.failed++
    else if (item.status === 'DEGRADED' || item.status === 'STALE') group.degraded++
    else if (item.status === 'PARTIAL') group.partial++
    else if (!['HEALTHY', 'SUCCEEDED'].includes(item.status)) group.unknown++
    else continue
    if (group.unhealthySamples.length < 6) group.unhealthySamples.push(item.identifier + ' · ' + item.status)
  }
  return groups
}

export function buildTopology(rows: MonitorTaskRow[], health: AdminHealth | null,
  versions: ReadonlyMap<string, number>, problems: MonitorProblem[] = []) {
  const nodes = new Map<string, Entity>()
  const edges = new Map<string, Edge>()
  const jobs = health?.collectors.jobs ?? []
  const byKey = new Map(jobs.map(job => [job.job_key, job]))
  for (const row of rows) if (row.job && !byKey.has(row.job.job_key)) byKey.set(row.job.job_key, row.job)
  const reports = health?.collectors.confirmed_collection?.sources ?? []
  const actual = new Map(jobs.map(job => [collectionJobLane(job.job_key), job.job_key]))
  const problemIds = new Map<string, string>()
  const jobIds = new Map<string, string>()
  function add(type: EntityType, key: string, label: string, lane?: string, status?: string | null) {
    const id = type + ':' + key
    const node: Entity = nodes.get(id) ?? { id, type, label: operationalLabel(label), lanes: [],
      status: status ?? 'UNKNOWN', evidence: status ? 'OBSERVED' : 'DECLARED' }
    if (lane && !node.lanes.includes(lane)) node.lanes.push(lane)
    nodes.set(id, node)
    return node
  }
  function link(from: Entity, to: Entity, observed = false) {
    const key = JSON.stringify([from.id, to.id])
    if (!edges.has(key) || observed) edges.set(key, { source: from.id, target: to.id, evidence: observed ? 'OBSERVED' : 'DECLARED' })
  }
  function addJob(key: string, lane?: string) {
    const job = byKey.get(key)
    const node = add('job', key, formalJobName(key), lane, job?.status)
    node.jobKey = key
    node.version = job?.config_version ?? versions.get(key)
    node.versionLabel = job?.config_version != null ? '配置版本' : node.version != null ? '设置版本' : undefined
    node.runId = job?.run_id
    node.lastSuccess = job?.last_success_at
    if (job) jobIds.set('job:' + job.job_id, node.id)
    return node
  }
  for (const row of rows) {
    if (isService(row.lane)) {
      const service = add('service', row.lane, row.name, row.lane, row.service && serviceStatus(row.service))
      service.abnormal = !!row.service && ['FAILED', 'DEGRADED', 'STALE', 'PARTIAL'].includes(service.status)
      continue
    }
    for (const check of row.source_checks?.length ? row.source_checks : [row]) {
      const lane = check.lane
      const root = scheduleRoot(lane)
      const key = row.job?.job_key ?? actual.get(lane) ?? defaults.get(lane) ?? actual.get(root) ??
        defaults.get(root) ?? (references.has(lane) ? 'market-reference-refresh' : lane)
      const job = byKey.get(key)
      const task = addJob(key, row.lane)
      const dataset = add('dataset', lane, check.name, row.lane,
        !row.job && (check.status !== 'UNKNOWN' || check.checked_at) ? check.status : null)
      dataset.jobKey = key
      dataset.version = task.version
      dataset.versionLabel = task.versionLabel
      dataset.runId = task.runId
      dataset.lastSuccess = task.lastSuccess
      dataset.successLabel = '任务最近成功'
      if (!task.lastSuccess && ['CHANGED', 'UNCHANGED'].includes(check.status)) {
        dataset.lastSuccess = check.checked_at
        dataset.successLabel = '检查最近成功'
      }
      dataset.abnormal = ['FAILED', 'OVERDUE'].includes(check.today?.status ?? '') ||
        (!!check.today?.unresolved && check.today.unresolved.recovery_status !== 'UNKNOWN')
      const [target, name] = consumer(root)
      link(dataset, add('consumer', target, name, row.lane))
      link(task, dataset, !!(!row.job && job?.scheduled_slot && check.scheduled_slot && check.checked_at &&
        Date.parse(job.scheduled_slot) === Date.parse(check.scheduled_slot)))
      const ids = sources.filter(id => collectionJobLane(id) === root)
      if (!ids.length && (references.has(lane) || ['calendar', 'fx-rate', 'yield-curve'].includes(lane) || check.source_label))
        ids.push(lane === 'yield-curve' ? 'UDR015_CLOSING_YIELD' : lane)
      for (const id of ids) {
        const report = reports.find(item => item.source_id === id)
        const curve = id === 'UDR015_CLOSING_YIELD' ? health?.collectors.weighted_yield : null
        const source = add('source', id, ids.length > 1 ? id : check.source_label || id, row.lane,
          report?.status ?? curve?.status)
        source.sourceIdentifier = id
        source.lastSuccess = curve?.last_success_at
        // A source-wide receipt cannot identify a split job without a matching attempt.
        const attempt = report?.latest_job_started_at ?? curve?.last_attempt_at
        link(source, task, !!(job?.last_attempt_at && attempt && Date.parse(attempt) === Date.parse(job.last_attempt_at)))
      }
    }
  }
  for (const job of jobs) addJob(job.job_key)
  for (const report of reports)
    add('source', report.source_id, report.source_id, undefined, report.status).sourceIdentifier = report.source_id
  for (const [unit, status] of Object.entries(health?.formal_runtime?.units ?? {}))
    add('service', unit, unit, undefined, status)
  for (const problem of problems) {
    const match = nodes.get(jobIds.get(problem.id) ?? '') ??
      nodes.get('dataset:' + (problem.component ?? problem.root)) ??
      nodes.get('service:' + problem.root)
    const fallback = match ?? add('service', problem.root, problem.title, undefined, problem.kind)
    problemIds.set(problem.id, fallback.id)
  }
  const services = new Set([...nodes.values()].filter(n => n.type === 'service').map(n => n.id.slice(8)))
  for (const [id, channel] of groupSources(health, services)) {
    const source = add('source', id, id === 'unmapped' ? '未映射来源' : id)
    source.sourceIdentifier = id
    if (source.evidence === 'OBSERVED') channel.receipt = source.status
    else source.status = channel.failed ? 'FAILED' : channel.degraded ? 'DEGRADED' : channel.partial ? 'PARTIAL'
      : channel.unknown ? 'UNKNOWN' : 'HEALTHY'
    source.channel = channel
    source.abnormal = !!(channel.failed || channel.degraded || channel.partial)
    source.evidence = 'OBSERVED'
  }
  const graph = { nodes: [...nodes.values()], edges: [...edges.values()], problemIds, diagnoses: new Map<string, Diagnosis>() }
  const checks = monitorEvidence(health?.collectors)
  for (const node of graph.nodes) if (node.type === 'dataset' || node.type === 'service' && node.lanes.length)
    graph.diagnoses.set(node.id, diagnosePath(node, graph, rows, health, problems, checks))
  for (const node of graph.nodes) if (node.type === 'source' && node.lanes.length)
    graph.diagnoses.set(node.id, diagnosePath(node, graph, rows, health, problems, checks))
  return graph
}

export function focusPath(graph: Topology, id: string, hops: Hops) {
  const upstream = traverse(graph.edges, id, 'upstream', hops)
  const downstream = traverse(graph.edges, id, 'downstream', hops)
  return { upstream, downstream, ids: new Set([id, ...upstream, ...downstream]) }
}

export const needsAttention = (node: Entity) => !!node.abnormal || ['FAILED', 'PARTIAL', 'DEGRADED', 'STALE', 'failed', 'inactive', '运行异常', '无法判断', '资料待补'].includes(node.status)

// Keep complete paths together. The full directory remains available for keyboard selection.
export function compactTopology(graph: Topology, focus: Set<string>) {
  if (graph.nodes.length <= 40) return graph
  const ids = new Set(focus)
  const prioritized = [...graph.nodes].sort((a, b) => Number(needsAttention(b)) - Number(needsAttention(a)))
  for (const node of prioritized) {
    if (ids.size >= 40) break
    if (node.type !== 'dataset' && !needsAttention(node)) continue
    const path = focusPath(graph, node.id, 'full')
    const combined = new Set([...ids, ...path.ids])
    if (combined.size <= 40) for (const id of path.ids) ids.add(id)
  }
  return { nodes: graph.nodes.filter(node => ids.has(node.id)), edges: graph.edges.filter(edge => ids.has(edge.source) && ids.has(edge.target)) }
}

type Verdict = 'FAILED' | 'SUSPECTED' | 'PARTIAL' | 'AFFECTED' | 'UNKNOWN' | 'HEALTHY'
export const verdictLabels = { FAILED: '失败', SUSPECTED: '疑似', PARTIAL: '部分成功', AFFECTED: '受影响', UNKNOWN: '待核验', HEALTHY: '正常' }
type Stage = 'source' | 'job' | 'dataset' | 'consumer'
export interface Diagnosis {
  stages: { type: Stage; label: string; nodeId?: string; status: Verdict }[]
  primaryFaultStage?: Stage
  lane?: string
  codes: string[]
  summary: string
  impact?: string
  jobKey?: string
  runId?: string
}

export function pathDiagnosis(graph: Topology, node: Entity, lane?: string | null) {
  const direct = graph.diagnoses?.get(node.id)
  if (direct && (!lane || direct.lane === lane)) return direct
  const matches = [...(graph.diagnoses?.values() ?? [])].filter(d =>
    d.stages.some(stage => stage.nodeId === node.id) && (!lane || lane === d.lane))
  return matches.find(d => d.primaryFaultStage && d.primaryFaultStage !== 'source') ??
    matches.find(d => d.primaryFaultStage) ?? matches[0] ?? direct
}

export function diagnosePath(node: Entity, topology: Topology, taskRows: MonitorTaskRow[], health: AdminHealth | null,
  problems: MonitorProblem[], checks = monitorEvidence(health?.collectors)): Diagnosis {
  const path = focusPath(topology, node.id, 'full')
  const members = topology.nodes.filter(n => path.ids.has(n.id))
  const datasets = members.filter(n => n.type === 'dataset')
  const dataset = datasets.find(needsAttention) ?? datasets.find(n => members.some(job =>
    job.type === 'job' && job.jobKey === n.jobKey && needsAttention(job))) ?? datasets[0]
  const lane = dataset?.lanes[0] ?? node.lanes[0]
  const row = taskRows.find(r => r.lane === lane)
  const component = dataset?.id.slice('dataset:'.length)
  const check = checks.find(c => c.root === lane && c.evidence.lane === component)?.evidence ??
    row?.source_checks?.find(c => c.lane === component) ?? row
  const jobKey = dataset?.jobKey ?? node.jobKey
  const producer = members.find(n => n.type === 'job' && n.jobKey === jobKey) ?? (node.type === 'service' ? node : undefined)
  const job = health?.collectors.jobs.find(j => j.job_key === jobKey) ?? row?.job
  const upstream = topology.edges.filter(e => e.target === producer?.id)
  const inputs = topology.nodes.filter(n => upstream.some(e => e.source === n.id))
  const source = node.type === 'source' ? node : inputs.find(needsAttention) ?? inputs[0]
  const consumer = members.find(n => n.type === 'consumer' && n.lanes.includes(lane))
  const problem = problems.find(p => (p.component ?? p.root) === (component ?? lane) || p.id === 'job:' + job?.job_id)
  const failure = (check && monitorLaneFailure(check)) ?? problem?.failure
  const codes = [...new Set(failure?.groups.flatMap(g => g.codes) ?? check?.failed_items?.map(i => i.code))]
  const healthy = (n?: Entity): Verdict => n && ['HEALTHY', 'SUCCEEDED', 'CHANGED', 'UNCHANGED'].includes(n.status) ? 'HEALTHY' : 'UNKNOWN'
  const jobState = producer && needsAttention(producer) ? 'FAILED' : healthy(producer)
  const dataState = check?.status === 'PARTIAL' ? 'PARTIAL' : check?.status === 'FAILED' || dataset?.abnormal ||
    problem?.kind === '采集异常' ? 'FAILED' : healthy(dataset)
  // Shared channel evidence (even a coincident timestamp) cannot identify a failing split job.
  const observed = upstream.some(e => e.source === source?.id && e.evidence === 'OBSERVED')
  const sourceState = source && needsAttention(source)
    ? observed && source.sourceIdentifier !== 'SOURCE04' && source.status === 'FAILED' && (!source.channel || source.channel.receipt === 'FAILED')
      ? 'FAILED' : 'SUSPECTED'
    : healthy(source)
  const affected = jobState === 'FAILED' || ['PARTIAL', 'FAILED'].includes(dataState)
  const stages: Diagnosis['stages'] = [
    { type: 'source', label: '来源', nodeId: source?.id, status: sourceState },
    { type: 'job', label: '任务', nodeId: producer?.id, status: jobState },
    { type: 'dataset', label: '数据集', nodeId: dataset?.id, status: dataState },
    { type: 'consumer', label: '使用方', nodeId: consumer?.id, status: affected && consumer ? 'AFFECTED' : 'UNKNOWN' },
  ]
  const primary = stages.find(s => s.status === 'FAILED' || s.status === 'PARTIAL') ?? stages.find(s => s.status === 'SUSPECTED')
  const reasons = row?.service ? [serviceCause(row.service), problem && retryHint(row.service)] : [
    failure?.summary,
    ...[check?.reason, check?.today?.reason, check?.today?.unresolved?.reason, problem?.reason,
      job?.error_category, ...(failure?.groups.map(g => g.reason) ?? [])].filter(Boolean).map(operationalReason),
    ...[check?.error_summary, problem?.errorSummary, job?.error_summary].map(errorSummary),
  ]
  return { stages, lane, codes, primaryFaultStage: primary?.type, jobKey, runId: job?.run_id,
    summary: [...new Set(reasons.filter(Boolean))].join(' · '),
    impact: row?.service ? problem?.impact : affected && dataset ? problem?.impact ?? (row?.job ? '该任务暂未完成本轮运行。' : collectionImpact(component ?? lane)) : undefined }
}
