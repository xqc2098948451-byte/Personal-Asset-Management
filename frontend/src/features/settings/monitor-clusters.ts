import type { Edge, ImpactLevel, LineageEntity, LineageTopology } from './monitor-topology'

export const clusterNames = {
  fund_nav: '基金净值与资料', dividend: '红利基金', index_nasdaq_sp: '纳指与标普',
  bond: '债券与利率', macro: '宏观与黄金', portfolio_ops: '组合估值与运维',
}
export type ClusterId = keyof typeof clusterNames
export const types = { host: '宿主', source: '来源', job: '任务', dataset: '数据集', derived: '衍生指标', consumer: '使用方', service: '服务' }
export const levels = {
  DIRECT_FAILURE: '直接故障', CONFIRMED_IMPACT: '已确认影响', POTENTIAL_IMPACT: '潜在影响',
  UNKNOWN: '待核验', UNAFFECTED: '未受影响',
}
export const colors = {
  DIRECT_FAILURE: 'var(--pam-danger)', CONFIRMED_IMPACT: 'var(--pam-danger)', POTENTIAL_IMPACT: 'var(--pam-warning)',
  UNKNOWN: 'var(--pam-muted)', UNAFFECTED: 'var(--pam-success)',
}
export function countImpact(ids: Iterable<string>, impact: Map<string, ImpactLevel>) {
  const counts = { DIRECT_FAILURE: 0, CONFIRMED_IMPACT: 0, POTENTIAL_IMPACT: 0, UNKNOWN: 0, UNAFFECTED: 0 }
  for (const id of ids) counts[impact.get(id) ?? 'UNKNOWN']++
  return counts
}

function classify(key: string): ClusterId | undefined {
  if (/dividend/i.test(key)) return 'dividend'
  if (/nasdaq|sp500/i.test(key)) return 'index_nasdaq_sp'
  if (/bond|yield|SOURCE0[56]|UDR015|chinamoney/i.test(key)) return 'bond'
  if (/gold|fx-rate|calendar|SGE_|XAU_|:cash/i.test(key)) return 'macro'
  if (/fund-portfolio|fund-overlap|snapshot|valuation|backup|formal-account|retention/i.test(key)) return 'portfolio_ops'
  if (/fund|purchase|SOURCE0[124]|eid|announcement|:returns/i.test(key)) return 'fund_nav'
}

export function groupNodes(graph: LineageTopology, impact: Map<string, ImpactLevel>) {
  const owners = new Map<string, ClusterId>()
  // Manifest groups bind split checks to the same business lane.
  for (const cluster of graph.clusters ?? []) {
    const group = classify(cluster.id)
    if (group) for (const id of cluster.members) owners.set(id, group)
  }
  const groups = new Map<ClusterId, LineageEntity[]>()
  for (const id of Object.keys(clusterNames) as ClusterId[]) groups.set(id, [])
  for (const node of graph.nodes) {
    const id = owners.get(node.id) ?? classify(node.id) ??
      (node.lanes.length === 1 ? classify(node.lanes[0]) : undefined) ?? 'portfolio_ops'
    groups.get(id)!.push(node)
    owners.set(node.id, id)
  }
  const clusters = [...groups].filter(([, members]) => members.length).map(([id, members]) => ({
    id, label: clusterNames[id], members, counts: countImpact(members.map(n => n.id), impact),
  }))
  return { clusters, owners }
}

export type Cluster = ReturnType<typeof groupNodes>['clusters'][number]
export interface CompoundEdge {
  key: string
  source: string
  target: string
  port: string
  evidence: Edge['evidence'] | 'MIXED'
  originals: Edge[]
}

// Projection is presentation-only. Never traverse the contracted graph.
export function projectEdges(edges: Edge[], clusters: Cluster[], collapsed: Set<ClusterId>) {
  const endpoints = new Map<string, string>()
  for (const group of clusters) for (const node of group.members)
    endpoints.set(node.id, collapsed.has(group.id) ? 'cluster:' + group.id : node.id)
  const links = new Map<string, CompoundEdge>()
  for (const edge of edges) {
    const source = endpoints.get(edge.source), target = endpoints.get(edge.target)
    if (!source || !target || source === target) continue
    const scope = source.startsWith('job:') ? edge.scope : null
    const key = JSON.stringify([source, target, scope])
    const link = links.get(key)
    if (link) {
      if (link.evidence !== edge.evidence) link.evidence = 'MIXED'
      link.originals.push(edge)
    } else links.set(key, { key, source, target, port: scope || target, evidence: edge.evidence, originals: [edge] })
  }
  return [...links.values()]
}
