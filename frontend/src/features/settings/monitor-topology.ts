import { errorSummary, isService, operationalLabel, operationalReason, retryHint, serviceCause, serviceStatus } from './format'
import { readAdminHealth, type AdminHealth } from './contracts'
import { formalJobName, type MonitorTaskRow } from './formal-task-catalog'
import { collectionImpact, monitorEvidence, monitorLaneFailure, collectionJobLane, scheduleRoot, type MonitorProblem } from './problem-first'
import { historicalGraph } from './monitor-series'
import { bondQuoteSources } from './bond-collection'

export type EntityType = 'host' | 'source' | 'job' | 'dataset' | 'derived' | 'consumer' | 'service'
export type Hops = 1 | 2 | 3 | 'full'
export type Direction = 'both' | 'upstream' | 'downstream'
export type ImpactLevel = 'DIRECT_FAILURE' | 'CONFIRMED_IMPACT' | 'POTENTIAL_IMPACT' | 'UNAFFECTED' | 'UNKNOWN'
export type EvidenceGrade = 'CONSUMPTION_CONFIRMED' | 'RUN_RECEIPT' | 'WINDOW_MATCH' | 'DECLARED'
type Manifest = NonNullable<AdminHealth['collectors']['lineage']>
type Link = NonNullable<Manifest['extra_links']>[number]
export type Evidence = 'OBSERVED' | 'DECLARED'
export interface LineageEntity {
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
export interface Edge {
  source: string
  target: string
  evidence: Evidence
  grade?: EvidenceGrade
  relation?: Link['relation']
  scope?: string | null
}
export interface LineageTopology {
  unmatchedHistoricalEntities?: string[]
  nodes: LineageEntity[]
  edges: Edge[]
  diagnoses?: Map<string, Diagnosis>
  diagnosesByNode?: Map<string, Diagnosis[]>
  impactByNode?: Map<string, ImpactLevel>
  clusters?: Manifest['clusters']
  direction?: Direction
  branch?: string | null
}

// The legacy chart adapter uses five display categories.
export type Entity = LineageEntity & { type: Exclude<EntityType, 'host' | 'derived'> }
export type Topology = Omit<LineageTopology, 'nodes'> & { nodes: Entity[] }

export function pipelineGraph<T extends LineageTopology>({ nodes, ...graph }: T) {
  return { ...graph, nodes: nodes.map((node): Entity => ({
    ...node, type: node.type === 'host' ? 'source' : node.type === 'derived' ? 'dataset' : node.type,
  })) }
}

export function historicalTopology(...args: Parameters<typeof historicalGraph>): LineageTopology {
  const graph = historicalGraph(...args)
  // Historical segments do not carry the live run's consumption evidence.
  for (const edge of graph.edges) edge.grade = 'DECLARED'
  return { ...graph, direction: args[0].direction, impactByNode: computeFullImpact(graph) }
}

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

// Carry the binding only through the shared job. A second visit in another
// scope must expand independently, but each node is returned just once.
function crossing(incoming: string | undefined, edge: Edge, neighbor: string) {
  if (incoming && incoming !== edge.scope) return null
  return neighbor.startsWith('job:') ? edge.scope ?? undefined : undefined
}

function walk(index: Adjacency, id: string, direction: 'upstream' | 'downstream', hops: Hops, limit = Infinity,
  visit?: (edge: Edge, neighbor: string, depth: number) => void) {
  const upstream = direction === 'upstream'
  const next = upstream ? index.reverse : index.forward
  const queue = [{ id, depth: 0, scope: undefined as string | undefined }]
  const seen = new Set<string>()
  const result = new Set<string>()
  for (const current of queue) {
    if (current.depth === hops) continue
    for (const edge of next.get(current.id) ?? []) {
      const neighbor = upstream ? edge.source : edge.target
      const scope = crossing(current.scope, edge, neighbor)
      if (scope === null || neighbor === id) continue
      visit?.(edge, neighbor, current.depth + 1)
      const key = neighbor + '|' + (scope ?? '')
      if (seen.has(key)) continue
      seen.add(key)
      result.add(neighbor)
      if (result.size >= limit) return [...result]
      queue.push({ id: neighbor, depth: current.depth + 1, scope })
    }
  }
  return [...result]
}

export function traverse(edges: Edge[], id: string, direction: 'upstream' | 'downstream', hops: Hops = 'full') {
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
  const nodes = new Map<string, LineageEntity>()
  const edges = new Map<string, Edge>()
  const jobs = health?.collectors.jobs ?? []
  const byKey = new Map(jobs.map(job => [job.job_key, job]))
  for (const row of rows) if (row.job && !byKey.has(row.job.job_key)) byKey.set(row.job.job_key, row.job)
  const reports = health?.collectors.confirmed_collection?.sources ?? []
  const manifest = health?.collectors.lineage
  const bindings = new Map(manifest?.producers.map(binding => [binding.lane, binding]))
  const components = new Map(manifest?.binding_scopes?.map(binding => [binding.component, binding]))
  function fundBranch(lane: string) {
    return scheduleRoot(lane) !== lane || lane === 'announcement-audit'
  }
  function sharedBranch(lane: string, key: string) {
    return fundBranch(lane) && !/^purchase-constraint-(sp500|nasdaq100|dividend|gold)-refresh$/.test(key)
  }
  function scopeFor(lane: string) {
    // v1 catalogs before binding_scopes already shared the quote job.
    return components.get(lane)?.scope ?? (lane === 'abc-bond' ? 'bond_quote'
      : lane === 'bond-contract' ? 'bond_contract' : fundBranch(lane) ? lane : undefined)
  }
  const actual = new Map(jobs.map(job => [collectionJobLane(job.job_key), job.job_key]))
  const problemIds = new Map<string, string>()
  const jobIds = new Map<string, string>()
  function add(type: EntityType, key: string, label: string, lane?: string, status?: string | null) {
    const id = type + ':' + key
    const node: LineageEntity = nodes.get(id) ?? { id, type, label: operationalLabel(label), lanes: [],
      status: status ?? 'UNKNOWN', evidence: status ? 'OBSERVED' : 'DECLARED' }
    if (lane && !node.lanes.includes(lane)) node.lanes.push(lane)
    nodes.set(id, node)
    return node
  }
  function link(from: LineageEntity, to: LineageEntity, observed = false, scope?: string | null, meta?: Pick<Link, 'relation' | 'evidence'>) {
    const key = JSON.stringify([from.id, to.id, scope])
    const previous = edges.get(key)
    const receipt = observed || previous?.evidence === 'OBSERVED'
    edges.set(key, { source: from.id, target: to.id, evidence: receipt ? 'OBSERVED' : 'DECLARED',
      ...(scope && { scope }), ...(meta && { relation: meta.relation, grade: receipt ? 'RUN_RECEIPT' : meta.evidence }) })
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
    if (row.lane === 'formal-account-refresh' || row.lane === 'market-data-retention') {
      addJob(row.lane, row.lane)
      continue
    }
    for (const check of row.source_checks?.length ? row.source_checks : [row]) {
      const lane = check.lane
      const root = scheduleRoot(lane)
      const component = components.get(lane)
      const binding = bindings.get(lane) ?? bindings.get(root)
      const scope = scopeFor(lane)
      const key = check.producer_job_key ?? component?.job_key ?? binding?.job_key ?? row.job?.job_key ?? actual.get(lane) ?? defaults.get(lane) ?? actual.get(root) ??
        defaults.get(root) ?? (references.has(lane) ? 'market-reference-refresh' : lane)
      const job = byKey.get(key)
      const task = addJob(key, row.lane)
      const disabled = job?.enabled === false || check.today?.phase === 'DISABLED' || check.today?.status === 'DISABLED'
      const notDue = check.today?.status === 'NOT_DUE' && !check.today.unresolved &&
        !['FAILED', 'PARTIAL'].includes(check.status)
      const dataset = add('dataset', lane, check.name, row.lane,
        disabled ? 'DISABLED' : notDue ? 'NOT_DUE' : !row.job && (check.status !== 'UNKNOWN' || check.checked_at) ? check.status : null)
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
      link(task, dataset, !disabled && witnessed, scope)
      const ids = component?.sources ?? binding?.sources ?? sources.filter(id => collectionJobLane(id) === root)
      if (!binding && !component && !ids.length && (references.has(lane) || ['calendar', 'fx-rate', 'yield-curve'].includes(lane) || check.source_label))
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
        const observed = report && !sharedBranch(lane, key) ? receipt
          : ids.length === 1 && witnessed && check.producer_job_key === key
        link(source, task, !disabled && report?.enabled !== false && observed, scope)
      }
    }
  }
  // Missing component receipts still have a declared path, never a copied parent status.
  function declareDataset(key: string, component: string, ids: string[], label?: string | null,
    sourceLabel?: string | null, lane?: string) {
    const task = addJob(key, lane)
    const dataset = add('dataset', component, label ??
      (component === 'bond-contract' ? '债券合约资料' : formalJobName(key)), lane)
    dataset.jobKey = key
    dataset.inputIds = ids.map(id => 'source:' + id)
    const scope = scopeFor(component)
    link(task, dataset, false, scope)
    const [target, name] = consumer(component === 'announcement-audit' ? 'fund-announcements' : scheduleRoot(component))
    link(dataset, add('consumer', target, name, lane))
    for (const id of ids) {
      const report = reports.find(r => r.source_id === id)
      const source = add('source', id, sourceLabel ?? id, lane, report?.enabled === false ? 'DISABLED' : report?.status)
      source.sourceIdentifier = id
      link(source, task, !sharedBranch(component, key) && !!task.runId && task.status !== 'DISABLED' && report?.enabled !== false &&
        report?.producer_job_key === key && report.evidence_run_id === task.runId, scope)
    }
  }
  for (const { job_key, component, lane, sources } of components.values()) {
    if (nodes.has('dataset:' + component)) continue
    const label = manifest?.clusters?.find(c => c.id === lane)?.label
    declareDataset(job_key, component, sources, label, bindings.get(scheduleRoot(component))?.source_label, lane)
  }
  for (const binding of manifest?.producers ?? []) {
    if ([...nodes.values()].some(n => n.type === 'dataset' &&
      (n.id === 'dataset:' + binding.lane || scheduleRoot(n.id.slice(8)) === binding.lane))) continue
    declareDataset(binding.job_key, binding.lane, binding.sources, binding.label, binding.source_label)
  }
  const labels: Record<string, string> = { valuation: '账户估值', history: '历史报告', recovery: '备份恢复',
    'daily-snapshot': '日资产快照', backup: '备份', 'monthly-snapshot': '月末快照', funds: '基金资料',
    bonds: '债券分析', 'fund-overlap': '持仓重合分析', purchase: '申购计划', cash: '固定支出', returns: '收益对比' }
  for (const host of manifest?.hosts ?? []) {
    const parent = add('host', host.id, host.id)
    for (const id of host.sources) link(parent, add('source', id, id), false, null, { relation: 'HOSTS', evidence: 'DECLARED' })
  }
  for (const item of manifest?.derived ?? []) add('derived', item.id, item.label)
  function endpoint(id: string) {
    const [type, key] = id.split(':')
    if (!key) return []
    if (type === 'dataset') {
      const matches = [...nodes.values()].filter(n => n.id === id ||
        (n.type === type && scheduleRoot(n.id.slice(8)) === key))
      if (matches.length || key !== 'monthly-snapshot') return matches
    }
    if (type === 'job') return [addJob(key)]
    if (type === 'dataset' || type === 'consumer' || type === 'service') return [add(type, key, labels[key] ?? key)]
    const node = nodes.get(id)
    return node ? [node] : []
  }
  for (const edge of manifest?.links ?? []) {
    if (edge.source === 'consumer:valuation' && edge.target === 'service:fmsa_sync') continue
    for (const from of endpoint(edge.source)) for (const to of endpoint(edge.target)) link(from, to)
  }
  for (const edge of manifest?.extra_links ?? []) {
    for (const from of endpoint(edge.source)) for (const to of endpoint(edge.target))
      link(from, to, false, edge.scope, edge)
  }
  if (!manifest?.extra_links) {
    const refresh = nodes.get('job:formal-account-refresh')
    const fmsa = nodes.get('service:fmsa_sync')
    if (fmsa) {
      link(fmsa, add('consumer', 'valuation', labels.valuation))
      link(fmsa, add('service', 'email_alerts', 'email_alerts'))
    }
    for (const data of [...nodes.values()]) {
      if (data.type !== 'dataset') continue
      const lane = scheduleRoot(data.id.slice(8))
      if (['abc-bond', 'bond-contract', 'yield-curve'].includes(lane)) {
        const metrics = add('derived', 'bond-metrics', '债券收益率与久期')
        link(data, metrics)
        link(metrics, add('consumer', 'bonds', labels.bonds))
        if (refresh) link(metrics, refresh)
      }
      if (refresh && manifest && (lane.endsWith('-nav') || ['abc-bond', 'bond-contract', 'yield-curve', 'fx-rate'].includes(lane)))
        link(data, refresh)
    }
    if (refresh) {
      link(refresh, add('consumer', 'valuation', labels.valuation))
      const history = add('consumer', 'history', labels.history)
      const daily = add('service', 'daily-snapshot', labels['daily-snapshot'])
      const monthly = add('dataset', 'monthly-snapshot', labels['monthly-snapshot'])
      link(refresh, daily)
      link(refresh, monthly)
      link(daily, history)
      link(monthly, history)
    }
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
      (['bond-duration', 'bond-ytm'].includes(problem.root) ? nodes.get('derived:bond-metrics') : undefined) ??
      nodes.get('consumer:' + problem.root) ?? nodes.get('service:' + problem.root)
    if (match && (match.type === 'derived' || match.type === 'consumer' ||
      (!match.lanes.length && ['service', 'dataset'].includes(match.type)))) match.status = problem.kind
    const fallback = match ?? add('service', problem.root, problem.title, undefined, problem.kind)
    if (!match) fallback.faultOnly = true
    problemIds.set(problem.id, fallback.id)
  }
  // Keep the same raw verdicts for local rows and server CSV, regardless of problem ordering.
  function verdict(id: string, status: string) {
    const node = nodes.get(id)
    if (node) node.status = status
  }
  const backup = health?.formal_backup
  if (backup) {
    const states = [backup.daily.status, backup.restore.status]
    verdict('service:backup', states.includes('FAILED') ? 'FAILED' : states.includes('OVERDUE') ? 'OVERDUE'
      : states.every(s => s === 'VERIFIED') ? 'HEALTHY' : 'PARTIAL')
  }
  const business = health?.formal_business
  const daily = business?.daily_snapshot
  if (daily?.reason === 'SNAPSHOT_SYNC_FAILED' || daily?.reason === 'DAILY_SNAPSHOT_MISSING')
    verdict('service:daily-snapshot', 'FAILED')
  else if (daily?.status) verdict('service:daily-snapshot', daily.status)
  if (business?.snapshot_missing) verdict('dataset:monthly-snapshot', 'PARTIAL')
  if (business?.bond_duration || business?.bond_ytm) verdict('derived:bond-metrics', 'PARTIAL')
  if (business?.purchase_execution) verdict('consumer:purchase', 'PARTIAL')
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
  for (const [id, diagnosis] of graph.diagnoses) {
    // Source-specific summaries must not duplicate the component in every downstream list.
    const ids = id.startsWith('source:') ? [id] : diagnosis.stages.map(stage => stage.nodeId)
    for (const nodeId of ids) {
      if (!nodeId) continue
      const branches = diagnosesByNode.get(nodeId) ?? []
      if (!branches.some(d => d.component === diagnosis.component && d.jobKey === diagnosis.jobKey))
        branches.push(diagnosis)
      diagnosesByNode.set(nodeId, branches)
    }
  }
  for (const cluster of manifest?.clusters ?? []) {
    const branches = cluster.members.flatMap(id => graph.diagnoses.get(id) ?? [])
    if (branches.length) diagnosesByNode.set('dataset:' + cluster.id, branches)
  }
  return { ...graph, diagnosesByNode, clusters: manifest?.clusters, impactByNode: computeFullImpact(graph, index) }
}

export function focusPath(graph: LineageTopology, id: string, hops: Hops, direction: Direction = graph.direction ?? 'both') {
  // Only highlight edges crossed in the active binding scope.
  const distance = new Map([[id, 0]])
  const edges = new Set<Edge>()
  function visit(edge: Edge, neighbor: string, depth: number) {
    edges.add(edge)
    if (depth < (distance.get(neighbor) ?? Infinity)) distance.set(neighbor, depth)
  }
  const path = indexedPath(indexEdges(graph.edges), id, hops, Infinity, direction, visit)
  return { ...path, distance, edges }
}

function indexedPath(index: Adjacency, id: string, hops: Hops, limit = Infinity, direction: Direction = 'both',
  visit?: (edge: Edge, neighbor: string, depth: number) => void) {
  const upstream = direction === 'downstream' ? [] : walk(index, id, 'upstream', hops, limit, visit)
  const downstream = direction === 'upstream' ? [] : walk(index, id, 'downstream', hops, limit, visit)
  return { upstream, downstream, ids: new Set([id, ...upstream, ...downstream]) }
}

export const needsAttention = (node: LineageEntity) => node.status !== 'DISABLED' && (
  (!!node.hadFailure && !node.recoveredInBucket) || !!node.abnormal ||
  ['FAILED', 'OVERDUE', 'PARTIAL', 'DEGRADED', 'STALE', 'failed', 'inactive', '运行异常', '无法判断', '资料待补'].includes(node.status))

const healthyData = (node: LineageEntity) => node.type === 'dataset' && !needsAttention(node) &&
  ['CHANGED', 'UNCHANGED', 'HEALTHY', 'SUCCEEDED'].includes(node.status)
const resting = (node: LineageEntity) => ['DISABLED', 'NOT_DUE', 'SKIPPED'].includes(node.status) && !needsAttention(node)

export function computeFullImpact(graph: LineageTopology, index = indexEdges(graph.edges)) {
  const nodes = new Map(graph.nodes.map(node => [node.id, node]))
  const levels = new Map<string, ImpactLevel>()
  const queue: { id: string; scope?: string; confirmed: boolean }[] = []
  const visited = new Map<string, boolean>()
  for (const node of graph.nodes) {
    const fault = needsAttention(node)
    levels.set(node.id, fault ? 'DIRECT_FAILURE' : ['UNKNOWN', 'NEVER_RUN', 'PENDING'].includes(node.status)
      ? 'UNKNOWN' : 'UNAFFECTED')
    if (fault) queue.push({ id: node.id, confirmed: true })
  }
  for (const current of queue) {
    const key = current.id + '|' + (current.scope ?? '')
    // Revisit only when a confirmed path improves a potential one.
    if (visited.has(key) && (visited.get(key) || !current.confirmed)) continue
    visited.set(key, current.confirmed)
    for (const edge of index.forward.get(current.id) ?? []) {
      const target = nodes.get(edge.target)
      if (!target || edge.relation === 'MONITORS' || resting(target) || healthyData(target)) continue
      const scope = crossing(current.scope, edge, target.id)
      if (scope === null || levels.get(target.id) === 'DIRECT_FAILURE') continue
      // Run IDs establish association only. Confirmed impact requires consumption evidence along the path.
      const confirmed = current.confirmed && edge.grade === 'CONSUMPTION_CONFIRMED'
      if (levels.get(target.id) !== 'CONFIRMED_IMPACT')
        levels.set(target.id, confirmed ? 'CONFIRMED_IMPACT' : 'POTENTIAL_IMPACT')
      queue.push({ id: target.id, scope, confirmed })
    }
  }
  return levels
}

// Keep complete paths together. The full directory remains available for keyboard selection.
export function compactTopology(graph: LineageTopology, focus: Set<string>) {
  if (graph.nodes.length <= 40) return graph
  const ids = new Set(focus)
  const index = indexEdges(graph.edges)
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
  return { ...graph, nodes: graph.nodes.filter(node => ids.has(node.id)), edges: graph.edges.filter(edge => ids.has(edge.source) && ids.has(edge.target)) }
}

type Verdict = 'FAILED' | 'SUSPECTED' | 'PARTIAL' | 'AFFECTED' | 'UNKNOWN' | 'HEALTHY'
export const verdictLabels = { FAILED: '失败', SUSPECTED: '疑似', PARTIAL: '部分成功', AFFECTED: '受影响', UNKNOWN: '待核验', HEALTHY: '正常' }
type Stage = 'source' | 'job' | 'dataset' | 'consumer'
export interface Diagnosis {
  stages: { type: Stage; label: string; nodeId?: string; status: Verdict }[]
  primaryFaultStage?: Stage
  lane?: string
  component?: string
  failingSources: string[]
  completeness?: string
  codes: string[]
  summary: string
  impact?: string
  jobKey?: string
  runId?: string
}

export function pathDiagnosis(graph: LineageTopology, node: LineageEntity, lane?: string | null) {
  const direct = graph.diagnoses?.get(node.id)
  if (graph.branch) {
    const branch = graph.diagnosesByNode?.get(node.id)?.find(d => d.component === graph.branch && (!lane || d.lane === lane))
    if (branch) return branch
  }
  if (direct && (!lane || direct.lane === lane)) return direct
  const candidates = graph.diagnosesByNode ? graph.diagnosesByNode.get(node.id) ?? [] :
    [...(graph.diagnoses?.values() ?? [])].filter(d => d.stages.some(stage => stage.nodeId === node.id))
  const matches = candidates.filter(d => !lane || lane === d.lane)
  return matches.find(d => d.primaryFaultStage && d.primaryFaultStage !== 'source') ??
    matches.find(d => d.primaryFaultStage) ?? matches[0] ?? direct
}

export function diagnosePath(node: LineageEntity, topology: LineageTopology, taskRows: MonitorTaskRow[], health: AdminHealth | null,
  problems: MonitorProblem[], checks = monitorEvidence(health?.collectors)): Diagnosis {
  return diagnoseIndexed(node, topology, taskRows, health, problems, checks, indexEdges(topology.edges))
}

function diagnoseIndexed(node: LineageEntity, topology: LineageTopology, taskRows: MonitorTaskRow[], health: AdminHealth | null,
  problems: MonitorProblem[], checks: ReturnType<typeof monitorEvidence>, index: Adjacency): Diagnosis {
  const path = indexedPath(index, node.id, 'full')
  const members = topology.nodes.filter(n => path.ids.has(n.id))
  const datasets = members.filter(n => n.type === 'dataset' && (node.type !== 'source' || n.inputIds?.includes(node.id)))
  const failedJobs = new Set(members.filter(n => n.type === 'job' && needsAttention(n)).map(n => n.jobKey))
  const dataset = node.type === 'service' ? undefined : node.type === 'dataset' ? node :
    datasets.find(needsAttention) ?? datasets.find(n => failedJobs.has(n.jobKey)) ?? datasets[0]
  const lane = dataset?.lanes[0] ?? node.lanes[0]
  const row = taskRows.find(r => r.lane === lane)
  const component = dataset?.id.slice('dataset:'.length)
  const check = checks.find(c => c.root === lane && c.evidence.lane === component)?.evidence ??
    row?.source_checks?.find(c => c.lane === component) ?? (row?.lane === component ? row : undefined)
  const jobKey = dataset?.jobKey ?? node.jobKey
  const producer = members.find(n => n.type === 'job' && n.jobKey === jobKey) ?? (node.type === 'service' ? node : undefined)
  const job = health?.collectors.jobs.find(j => j.job_key === jobKey) ??
    (row?.job?.job_key === jobKey ? row?.job : undefined)
  const outputs = index.forward.get(producer?.id ?? '') ?? []
  const scope = outputs.find(e => e.target === dataset?.id)?.scope
  const upstream = (index.reverse.get(producer?.id ?? '') ?? []).filter(e => !scope || e.scope === scope)
  const incoming = new Set(upstream.map(e => e.source))
  const witnessed = new Set(upstream.filter(e => e.evidence === 'OBSERVED').map(e => e.source))
  const allowed = dataset?.inputIds && new Set(dataset.inputIds)
  const disabled = node.status === 'DISABLED' || dataset?.status === 'DISABLED' || producer?.status === 'DISABLED'
  const shared = outputs.some(e => e.target !== dataset?.id &&
    e.target.startsWith('dataset:'))
  const isolated = disabled || (!!dataset && (resting(dataset) || (shared && healthyData(dataset))))
  const inputs = topology.nodes.filter(n => n.type === 'source' && n.status !== 'DISABLED' &&
    (!allowed || allowed.has(n.id)) && incoming.has(n.id))
  const failingSources = isolated ? [] : inputs.filter(needsAttention).map(n => n.id)
  const source = node.type === 'source' ? node : inputs.find(n => needsAttention(n) &&
    witnessed.has(n.id)) ?? inputs.find(needsAttention) ?? inputs[0]
  const targets = new Set(index.forward.get(dataset?.id ?? '')?.map(e => e.target))
  const consumer = members.find(n => n.type === 'consumer' && targets.has(n.id) && n.lanes.includes(lane)) ??
    members.find(n => n.type === 'consumer' && targets.has(n.id))
  const problem = isolated ? undefined : problems.find(p => (p.component ?? p.root) === (component ?? lane) || p.id === 'job:' + job?.job_id)
  const failure = (check && monitorLaneFailure(check)) ?? problem?.failure
  const codes = [...new Set(failure?.groups.flatMap(g => g.codes) ?? check?.failed_items?.map(i => i.code))]
  const healthy = (n?: LineageEntity): Verdict => n && ['HEALTHY', 'SUCCEEDED', 'CHANGED', 'UNCHANGED'].includes(n.status) ? 'HEALTHY' : 'UNKNOWN'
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
  return { stages, lane, component, codes, failingSources, completeness: check && portfolioSummary(check),
    primaryFaultStage: primary?.type, jobKey, runId: dataset?.faultRunId ?? job?.run_id,
    summary: [...new Set(reasons.filter(Boolean))].join(' · '),
    impact: row?.service ? problem?.impact : affected && dataset ? problem?.impact ?? (row?.job ? '该任务暂未完成本轮运行。' : collectionImpact(component ?? lane)) : undefined }
}
