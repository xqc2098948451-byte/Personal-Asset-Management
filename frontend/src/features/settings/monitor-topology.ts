import { errorSummary, isService, operationalLabel, operationalReason, retryHint, serviceCause, serviceStatus } from './format'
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
  faultRunId?: string
  inputIds?: string[]
  channel?: Channel
  abnormal?: boolean
  faultOnly?: boolean
  recoveredInBucket?: boolean
  hadFailure?: boolean
}
export interface Edge { source: string; target: string; evidence: Evidence }
export interface Topology { unmatchedHistoricalEntities?: string[]; nodes: Entity[]; edges: Edge[]; diagnoses?: Map<string, Diagnosis>; diagnosesByNode?: Map<string, Diagnosis[]> }

export { historicalGraph as historicalTopology } from './monitor-series'

export function indexEdges(edges: Edge[]) {
  const forward = new Map<string, Edge[]>()
  const reverse = new Map<string, Edge[]>()
  for (const edge of edges) {
    if (!forward.has(edge.source)) forward.set(edge.source, [])
    if (!reverse.has(edge.target)) reverse.set(edge.target, [])
    forward.get(edge.source)!.push(edge)
    reverse.get(edge.target)!.push(edge)
  }
  return { forward, reverse }
}

type Adjacency = ReturnType<typeof indexEdges>

function walk(index: Adjacency, id: string, direction: 'upstream' | 'downstream', hops: Hops, limit = Infinity) {
  const visited = new Set([id])
  const queue = [id]
  const upstream = direction === 'upstream'
  const next = upstream ? index.reverse : index.forward
  for (const current of queue) {
    for (const edge of next.get(current) ?? []) {
      const neighbor = upstream ? edge.source : edge.target
      if (visited.has(neighbor)) continue
      visited.add(neighbor)
      queue.push(neighbor)
      if (queue.length > limit) return queue.slice(1)
    }
    if (hops === 1) break
  }
  return queue.slice(1)
}

export function traverse(edges: Edge[], id: string, direction: 'upstream' | 'downstream', hops: Hops) {
  return walk(indexEdges(edges), id, direction, hops)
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
  paginated?: boolean
}
const scopeRank = new Map([['SOURCE_IDENTIFIER', 1], ['MARKET_SOURCE_REVISION', 2], ['EXACT_CNY_SHARE', 3]])
const canonical = new Set([...sources, 'SOURCE03', ...references, 'UDR015_CLOSING_YIELD', 'calendar', 'fx-rate'])

export const readMonitorHealth = readAdminHealth

export function portfolioSummary(check: Pick<MonitorTaskRow, 'held_equity_count' | 'covered_count' | 'pending_count' | 'latest_report_end_date' | 'failure_reasons'>) {
  if (check.held_equity_count == null) return ''
  return [`底仓披露已覆盖 ${check.covered_count ?? '—'}/${check.held_equity_count} 只`,
    check.pending_count ? `仍有 ${check.pending_count} 只待补充` : '',
    check.latest_report_end_date && '最新报告期 ' + check.latest_report_end_date,
    ...Object.entries(check.failure_reasons ?? {}).map(([reason, count]) => operationalReason(reason) + ' ' + count + ' 次'),
  ].filter(Boolean).join(' · ')
}

export function groupSources(health: AdminHealth | null, services = new Set<string>()) {
  const groups = new Map<string, Channel>()
  const aggregated = health?.collectors.channel_groups
  if (aggregated) {
    const describe = (item: { identifier: string; status: string }) => item.identifier + ' · ' + operationalLabel(item.status)
    for (const [key, group] of Object.entries(aggregated)) if (group) {
      groups.set(key, { ...group, receipt: group.receipt_status ?? undefined, paginated: true,
        unhealthySamples: group.unhealthy_samples.map(describe), unmapped: group.unmapped_samples.map(describe) })
    }
    return groups
  }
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
    if (item.enabled === false || item.status === 'DISABLED') continue
    const key = item.collection_source_id && canonical.has(item.collection_source_id) ? item.collection_source_id : (canonical.has(item.identifier) ? item.identifier : 'unmapped')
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
  const manifest = health?.collectors.lineage
  const bindings = new Map(manifest?.producers.map(binding => [binding.lane, binding]))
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
    const node = add('job', key, formalJobName(key), lane, job?.enabled === false ? 'DISABLED' : job?.status)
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
      const service = add('service', row.lane, row.name, row.lane, row.service?.enabled === false ? 'DISABLED' : row.service && serviceStatus(row.service))
      service.abnormal = !!row.service && ['FAILED', 'DEGRADED', 'STALE', 'PARTIAL'].includes(service.status)
      continue
    }
    for (const check of row.source_checks?.length ? row.source_checks : [row]) {
      const lane = check.lane
      const root = scheduleRoot(lane)
      const binding = bindings.get(lane) ?? bindings.get(root)
      const key = check.producer_job_key ?? binding?.job_key ?? row.job?.job_key ?? actual.get(lane) ?? defaults.get(lane) ?? actual.get(root) ??
        defaults.get(root) ?? (references.has(lane) ? 'market-reference-refresh' : lane)
      const job = byKey.get(key)
      const task = addJob(key, row.lane)
      const disabled = job?.enabled === false || check.today?.phase === 'DISABLED' || check.today?.status === 'DISABLED'
      const dataset = add('dataset', lane, check.name, row.lane,
        disabled ? 'DISABLED' : !row.job && (check.status !== 'UNKNOWN' || check.checked_at) ? check.status : null)
      dataset.jobKey = key
      dataset.version = task.version
      dataset.versionLabel = task.versionLabel
      dataset.runId = task.runId
      const fault = check.today?.unresolved
      if (!disabled && fault && fault.recovery_status !== 'UNKNOWN' && (!fault.job_key || fault.job_key === key))
        dataset.faultRunId = fault.run_id ?? undefined
      dataset.lastSuccess = task.lastSuccess
      dataset.successLabel = '任务最近成功'
      if (!task.lastSuccess && ['CHANGED', 'UNCHANGED'].includes(check.status)) {
        dataset.lastSuccess = check.checked_at
        dataset.successLabel = '检查最近成功'
      }
      dataset.abnormal = !disabled && (['FAILED', 'OVERDUE'].includes(check.today?.status ?? '') ||
        (!!fault && fault.recovery_status !== 'UNKNOWN'))
      const [target, name] = consumer(root)
      link(dataset, add('consumer', target, name, row.lane))
      const witnessed = !!task.runId && check.evidence_run_id === task.runId
      link(task, dataset, !disabled && witnessed)
      const ids = binding?.sources ?? sources.filter(id => collectionJobLane(id) === root)
      if (!binding && !ids.length && (references.has(lane) || ['calendar', 'fx-rate', 'yield-curve'].includes(lane) || check.source_label))
        ids.push(lane === 'yield-curve' ? 'UDR015_CLOSING_YIELD' : lane)
      dataset.inputIds = ids.map(id => 'source:' + id)
      for (const id of ids) {
        const report = reports.find(item => item.source_id === id)
        const curve = id === 'UDR015_CLOSING_YIELD' ? health?.collectors.weighted_yield : null
        const source = add('source', id, ids.length > 1 ? id : check.source_label || binding?.source_label || id, row.lane,
          report?.enabled === false ? 'DISABLED' : report?.status ?? curve?.status)
        source.sourceIdentifier = id
        source.lastSuccess = curve?.last_success_at
        const receipt = !!task.runId && report?.evidence_run_id === task.runId &&
          (!report.producer_job_key || report.producer_job_key === key)
        link(source, task, !disabled && report?.enabled !== false && (receipt ||
          (!report && ids.length === 1 && witnessed && !!check.producer_job_key)))
      }
    }
  }
  for (const binding of manifest?.producers ?? []) {
    if ([...nodes.values()].some(n => n.type === 'dataset' &&
      (n.id === 'dataset:' + binding.lane || scheduleRoot(n.id.slice(8)) === binding.lane))) continue
    const task = addJob(binding.job_key)
    const dataset = add('dataset', binding.lane, binding.label ??
      (binding.lane === 'bond-contract' ? '债券合约资料' : formalJobName(binding.job_key)))
    dataset.jobKey = binding.job_key
    dataset.inputIds = binding.sources.map(id => 'source:' + id)
    link(task, dataset)
    const [target, label] = consumer(binding.lane === 'announcement-audit' ? 'fund-announcements' : scheduleRoot(binding.lane))
    link(dataset, add('consumer', target, label))
    for (const id of binding.sources) {
      const report = reports.find(r => r.source_id === id)
      const source = add('source', id, binding.source_label ?? id, undefined, report?.enabled === false ? 'DISABLED' : report?.status)
      source.sourceIdentifier = id
      link(source, task, !!task.runId && task.status !== 'DISABLED' && report?.enabled !== false &&
        report?.producer_job_key === binding.job_key && report.evidence_run_id === task.runId)
    }
  }
  const labels: Record<string, string> = { valuation: '账户估值', history: '历史报告', recovery: '备份恢复',
    'daily-snapshot': '日资产快照', backup: '备份', 'monthly-snapshot': '月末快照' }
  function endpoint(id: string) {
    const [type, key] = id.split(':')
    if (!key || (type !== 'dataset' && type !== 'consumer' && type !== 'service')) return []
    const matches = [...nodes.values()].filter(n => n.id === id ||
      (type === 'dataset' && n.type === type && scheduleRoot(n.id.slice(8)) === key))
    if (matches.length || type === 'dataset') return matches
    return [add(type, key, labels[key] ?? key)]
  }
  for (const edge of manifest?.links ?? []) {
    for (const from of endpoint(edge.source)) for (const to of endpoint(edge.target)) link(from, to)
  }
  for (const job of jobs) addJob(job.job_key)
  for (const report of reports)
    add('source', report.source_id, report.source_id, undefined, report.enabled === false ? 'DISABLED' : report.status).sourceIdentifier = report.source_id
  for (const [unit, status] of Object.entries(health?.formal_runtime?.units ?? {}))
    add('service', unit, unit, undefined, status)
  for (const problem of problems) {
    const match = nodes.get(jobIds.get(problem.id) ?? '') ??
      (problem.root.startsWith('backup:') ? nodes.get('service:backup') : undefined) ??
      nodes.get('dataset:' + (problem.component ?? problem.root)) ??
      nodes.get('service:' + problem.root)
    if (match?.type === 'service' && !match.lanes.length) match.status = problem.kind
    const fallback = match ?? add('service', problem.root, problem.title, undefined, problem.kind)
    if (!match) fallback.faultOnly = true
    problemIds.set(problem.id, fallback.id)
  }
  const services = new Set([...nodes.values()].filter(n => n.type === 'service').map(n => n.id.slice(8)))
  for (const [id, channel] of groupSources(health, services)) {
    const source = add('source', id, id === 'unmapped' ? '未映射来源' : id)
    if (source.status === 'DISABLED') continue
    source.sourceIdentifier = id
    if (source.evidence === 'OBSERVED') channel.receipt = source.status
    else source.status = channel.failed ? 'FAILED' : channel.degraded ? 'DEGRADED' : channel.partial ? 'PARTIAL'
      : channel.unknown ? 'UNKNOWN' : 'HEALTHY'
    source.channel = channel
    source.abnormal = !!(channel.failed || channel.degraded || channel.partial)
    source.evidence = 'OBSERVED'
  }
  const graph = { nodes: [...nodes.values()], edges: [...edges.values()], problemIds, diagnoses: new Map<string, Diagnosis>() }
  const index = indexEdges(graph.edges)
  const checks = monitorEvidence(health?.collectors)
  for (const node of graph.nodes) if (node.type === 'dataset' || node.type === 'service' && node.lanes.length)
    graph.diagnoses.set(node.id, diagnoseIndexed(node, graph, rows, health, problems, checks, index))
  for (const node of graph.nodes) if (node.type === 'source' && node.lanes.length)
    graph.diagnoses.set(node.id, diagnoseIndexed(node, graph, rows, health, problems, checks, index))
  const diagnosesByNode = new Map<string, Diagnosis[]>()
  for (const diagnosis of graph.diagnoses.values()) for (const { nodeId } of diagnosis.stages) {
    if (!nodeId) continue
    if (!diagnosesByNode.has(nodeId)) diagnosesByNode.set(nodeId, [])
    diagnosesByNode.get(nodeId)!.push(diagnosis)
  }
  return { ...graph, diagnosesByNode }
}

export function focusPath(graph: Topology, id: string, hops: Hops) {
  return indexedPath(indexEdges(graph.edges), id, hops)
}

function indexedPath(index: Adjacency, id: string, hops: Hops, limit = Infinity) {
  const upstream = walk(index, id, 'upstream', hops, limit)
  const downstream = walk(index, id, 'downstream', hops, limit)
  return { upstream, downstream, ids: new Set([id, ...upstream, ...downstream]) }
}

export const needsAttention = (node: Entity) => node.status !== 'DISABLED' && (
  (!!node.hadFailure && !node.recoveredInBucket) || !!node.abnormal ||
  ['FAILED', 'PARTIAL', 'DEGRADED', 'STALE', 'failed', 'inactive', '运行异常', '无法判断', '资料待补'].includes(node.status))

// Keep complete paths together. The full directory remains available for keyboard selection.
export function compactTopology(graph: Topology, focus: Set<string>) {
  if (graph.nodes.length <= 40) return graph
  const ids = new Set(focus)
  const index = indexEdges(graph.edges)
  // Bound each candidate walk even for dense graphs with parallel edges.
  for (const [id, edges] of index.forward)
    index.forward.set(id, [...new Map(edges.map(e => [e.target, e])).values()])
  for (const [id, edges] of index.reverse)
    index.reverse.set(id, [...new Map(edges.map(e => [e.source, e])).values()])
  const alerts = graph.nodes.filter(n => needsAttention(n) || n.recoveredInBucket)
  for (const node of alerts) ids.add(node.id)
  const prioritized = [...alerts,
    ...graph.nodes.filter(n => n.type === 'dataset' && !needsAttention(n))]
  for (const node of prioritized) {
    if (ids.size >= 40) break
    const path = indexedPath(index, node.id, 'full', 40)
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
  failingSources: string[]
  completeness?: string
  codes: string[]
  summary: string
  impact?: string
  jobKey?: string
  runId?: string
}

export function pathDiagnosis(graph: Topology, node: Entity, lane?: string | null) {
  const direct = graph.diagnoses?.get(node.id)
  if (direct && (!lane || direct.lane === lane)) return direct
  const candidates = graph.diagnosesByNode ? graph.diagnosesByNode.get(node.id) ?? [] :
    [...(graph.diagnoses?.values() ?? [])].filter(d => d.stages.some(stage => stage.nodeId === node.id))
  const matches = candidates.filter(d => !lane || lane === d.lane)
  return matches.find(d => d.primaryFaultStage && d.primaryFaultStage !== 'source') ??
    matches.find(d => d.primaryFaultStage) ?? matches[0] ?? direct
}

export function diagnosePath(node: Entity, topology: Topology, taskRows: MonitorTaskRow[], health: AdminHealth | null,
  problems: MonitorProblem[], checks = monitorEvidence(health?.collectors)): Diagnosis {
  return diagnoseIndexed(node, topology, taskRows, health, problems, checks, indexEdges(topology.edges))
}

function diagnoseIndexed(node: Entity, topology: Topology, taskRows: MonitorTaskRow[], health: AdminHealth | null,
  problems: MonitorProblem[], checks: ReturnType<typeof monitorEvidence>, index: Adjacency): Diagnosis {
  const path = indexedPath(index, node.id, 'full')
  const members = topology.nodes.filter(n => path.ids.has(n.id))
  const datasets = members.filter(n => n.type === 'dataset')
  const failedJobs = new Set(members.filter(n => n.type === 'job' && needsAttention(n)).map(n => n.jobKey))
  const dataset = node.type === 'service' ? undefined : node.type === 'dataset' ? node :
    datasets.find(needsAttention) ?? datasets.find(n => failedJobs.has(n.jobKey)) ?? datasets[0]
  const lane = dataset?.lanes[0] ?? node.lanes[0]
  const row = taskRows.find(r => r.lane === lane)
  const component = dataset?.id.slice('dataset:'.length)
  const check = checks.find(c => c.root === lane && c.evidence.lane === component)?.evidence ??
    row?.source_checks?.find(c => c.lane === component) ?? row
  const jobKey = dataset?.jobKey ?? node.jobKey
  const producer = members.find(n => n.type === 'job' && n.jobKey === jobKey) ?? (node.type === 'service' ? node : undefined)
  const job = health?.collectors.jobs.find(j => j.job_key === jobKey) ?? row?.job
  const upstream = index.reverse.get(producer?.id ?? '') ?? []
  const outputs = index.forward.get(producer?.id ?? '') ?? []
  const incoming = new Set(upstream.map(e => e.source))
  const witnessed = new Set(upstream.filter(e => e.evidence === 'OBSERVED').map(e => e.source))
  const allowed = dataset?.inputIds && new Set(dataset.inputIds)
  const disabled = node.status === 'DISABLED' || dataset?.status === 'DISABLED' || producer?.status === 'DISABLED'
  const shared = outputs.some(e => e.target !== dataset?.id &&
    e.target.startsWith('dataset:'))
  const isolated = disabled || (shared && !!dataset && !needsAttention(dataset) &&
    ['CHANGED', 'UNCHANGED'].includes(dataset.status))
  const inputs = topology.nodes.filter(n => n.type === 'source' && n.status !== 'DISABLED' &&
    (!allowed || allowed.has(n.id)) && incoming.has(n.id))
  const failingSources = isolated ? [] : inputs.filter(needsAttention).map(n => n.id)
  const source = node.type === 'source' ? node : inputs.find(n => needsAttention(n) &&
    witnessed.has(n.id)) ?? inputs.find(needsAttention) ?? inputs[0]
  const consumer = members.find(n => n.type === 'consumer' && n.lanes.includes(lane))
  const problem = isolated ? undefined : problems.find(p => (p.component ?? p.root) === (component ?? lane) || p.id === 'job:' + job?.job_id)
  const failure = (check && monitorLaneFailure(check)) ?? problem?.failure
  const codes = [...new Set(failure?.groups.flatMap(g => g.codes) ?? check?.failed_items?.map(i => i.code))]
  const healthy = (n?: Entity): Verdict => n && ['HEALTHY', 'SUCCEEDED', 'CHANGED', 'UNCHANGED'].includes(n.status) ? 'HEALTHY' : 'UNKNOWN'
  const jobState = !isolated && producer && needsAttention(producer) ? 'FAILED' : healthy(producer)
  const dataState = disabled ? 'UNKNOWN' : check?.status === 'PARTIAL' ? 'PARTIAL' : check?.status === 'FAILED' || dataset?.abnormal ||
    problem?.kind === '采集异常' ? 'FAILED' : healthy(dataset)
  // Shared channel evidence (even a coincident timestamp) cannot identify a failing split job.
  const observed = source && witnessed.has(source.id)
  const sourceState = !isolated && source && needsAttention(source)
    ? observed && source.sourceIdentifier !== 'SOURCE04' && source.status === 'FAILED' && (!source.channel || source.channel.receipt === 'FAILED')
      ? 'FAILED' : 'SUSPECTED'
    : healthy(source)
  const verified = !disabled && dataState === 'HEALTHY' && jobState === 'HEALTHY' && !check?.pending_count &&
    outputs.some(e => e.target === dataset?.id && e.evidence === 'OBSERVED') &&
    (!upstream.length || (inputs.length > 0 && inputs.every(n => healthy(n) === 'HEALTHY' && !needsAttention(n) &&
      witnessed.has(n.id))))
  const affected = jobState === 'FAILED' || sourceState === 'FAILED' || ['PARTIAL', 'FAILED'].includes(dataState)
  const stages: Diagnosis['stages'] = [
    { type: 'source', label: '来源', nodeId: source?.id, status: sourceState },
    { type: 'job', label: '任务', nodeId: producer?.id, status: jobState },
    { type: 'dataset', label: '数据集', nodeId: dataset?.id, status: dataState },
    { type: 'consumer', label: '使用方', nodeId: consumer?.id, status: !consumer ? 'UNKNOWN' : affected ? 'AFFECTED' : verified ? 'HEALTHY' : 'UNKNOWN' },
  ]
  const primary = stages.find(s => s.status === 'FAILED' || s.status === 'PARTIAL') ?? stages.find(s => s.status === 'SUSPECTED')
  const reasons = isolated ? [] : row?.service ? [serviceCause(row.service), problem && retryHint(row.service)] : [
    failure?.summary,
    ...[check?.reason, check?.today?.reason, check?.today?.unresolved?.reason, problem?.reason,
      job?.error_category, ...(failure?.groups.map(g => g.reason) ?? [])].filter(Boolean).map(operationalReason),
    ...[check?.error_summary, problem?.errorSummary, job?.error_summary].map(errorSummary),
  ]
  return { stages, lane, codes, failingSources, completeness: check && portfolioSummary(check),
    primaryFaultStage: primary?.type, jobKey, runId: dataset?.faultRunId ?? job?.run_id,
    summary: [...new Set(reasons.filter(Boolean))].join(' · '),
    impact: row?.service ? problem?.impact : affected && dataset ? problem?.impact ?? (row?.job ? '该任务暂未完成本轮运行。' : collectionImpact(component ?? lane)) : undefined }
}
