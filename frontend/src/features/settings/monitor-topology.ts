import type { AdminHealth } from './contracts'
import { formalJobName, type MonitorTaskRow } from './formal-task-catalog'
import { collectionJobLane, scheduleRoot, type MonitorProblem } from './problem-first'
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
}
export interface Edge { source: string; target: string; evidence: Evidence }
export interface Topology { nodes: Entity[]; edges: Edge[] }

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
  'fund-nav-refresh', 'fund-universe-refresh', 'fund-product-summary-refresh', 'fund-return-refresh',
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

export function buildTopology(rows: MonitorTaskRow[], health: AdminHealth | null,
  versions: ReadonlyMap<string, number>, problems: MonitorProblem[] = []) {
  const nodes = new Map<string, Entity>()
  const edges = new Map<string, Edge>()
  const jobs = health?.collectors.jobs ?? []
  const byKey = new Map(jobs.map(job => [job.job_key, job]))
  const reports = health?.collectors.confirmed_collection?.sources ?? []
  const actual = new Map(jobs.map(job => [collectionJobLane(job.job_key), job.job_key]))
  const problemIds = new Map<string, string>()
  const jobIds = new Map<string, string>()
  function add(type: EntityType, key: string, label: string, lane?: string, status?: string | null) {
    const id = type + ':' + key
    const node: Entity = nodes.get(id) ?? { id, type, label, lanes: [],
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
    node.version = versions.get(key)
    node.lastSuccess = job?.last_success_at
    if (job) jobIds.set('job:' + job.job_id, node.id)
    return node
  }
  for (const row of rows) {
    if (['email_alerts', 'fmsa_sync'].includes(row.lane)) {
      add('service', row.lane, row.name, row.lane, row.service?.status)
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
        !row.job && health?.collectors.lanes?.some(item => item.lane === row.lane) ? check.status : null)
      dataset.jobKey = key
      if (check.status === 'CHANGED' || check.status === 'UNCHANGED') dataset.lastSuccess = check.checked_at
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
        const registered = health?.collectors.sources?.find(item => item.identifier === id)
        const source = add('source', id, ids.length > 1 ? id : check.source_label || id, row.lane,
          report?.status ?? curve?.status ?? registered?.status)
        source.sourceIdentifier = id
        source.lastSuccess = curve?.last_success_at
        // A source-wide receipt cannot identify a split job without a matching attempt.
        const attempt = report?.latest_job_started_at ?? curve?.last_attempt_at
        link(source, task, !!(job?.last_attempt_at && attempt && Date.parse(attempt) === Date.parse(job.last_attempt_at)))
      }
    }
  }
  for (const job of jobs) addJob(job.job_key)
  for (const item of health?.collectors.sources ?? []) {
    if (nodes.has('service:' + item.identifier)) continue
    add('source', item.identifier, item.identifier, undefined, item.status).sourceIdentifier = item.identifier
  }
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
  return { nodes: [...nodes.values()], edges: [...edges.values()], problemIds }
}

export function focusPath(graph: Topology, id: string, hops: Hops) {
  const upstream = traverse(graph.edges, id, 'upstream', hops)
  const downstream = traverse(graph.edges, id, 'downstream', hops)
  return { upstream, downstream, ids: new Set([id, ...upstream, ...downstream]) }
}

export const needsAttention = (node: Entity) => ['FAILED', 'PARTIAL', 'DEGRADED', 'failed', 'inactive', '运行异常', '无法判断', '资料待补'].includes(node.status)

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
