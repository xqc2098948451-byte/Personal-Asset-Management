import { clusterNames, levels, types, type ClusterId } from './monitor-clusters'
import type { EvidenceGrade, ImpactLevel, LineageTopology, focusPath } from './monitor-topology'

export const grades = {
  CONSUMPTION_CONFIRMED: '确认消费', RUN_RECEIPT: '运行回执', WINDOW_MATCH: '窗口匹配', DECLARED: '目录声明',
}
export function impactRows(graph: LineageTopology, root: string, path: ReturnType<typeof focusPath>,
  impact: Map<string, ImpactLevel>, owners: Map<string, ClusterId>) {
  const upstream = new Set(path.upstream)
  const evidence = new Map<string, Set<EvidenceGrade>>()
  for (const edge of path.edges) {
    const id = upstream.has(edge.source) ? edge.source : edge.target
    if (!evidence.has(id)) evidence.set(id, new Set())
    evidence.get(id)!.add(edge.grade ?? (edge.evidence === 'OBSERVED' ? 'RUN_RECEIPT' : 'DECLARED'))
  }
  return graph.nodes.filter(n => path.ids.has(n.id)).map(node => {
    const distance = path.distance.get(node.id)!
    const direction = node.id === root ? '当前' : upstream.has(node.id) ? '上游' : '下游'
    const level = impact.get(node.id) ?? 'UNKNOWN'
    const group = owners.get(node.id)!
    const badges = [...(evidence.get(node.id) ?? [])].map(g => grades[g])
    if (!badges.length) badges.push(node.evidence === 'OBSERVED' ? '节点记录' : grades.DECLARED)
    return { root, node, group, level, badges, direction, distance, reason: graph.diagnoses?.get(node.id)?.summary ?? '' }
  })
}
export type ImpactRow = ReturnType<typeof impactRows>[number]

function cell(value: string | number) {
  const text = String(value)
  const prefix = /^\s*[=+\-@\t\r\n]/.test(text) ? "'" : ''
  return '"' + prefix + text.replace(/"/g, '""') + '"'
}
export function impactCsv(rows: ImpactRow[]) {
  const header = ['root', 'direction', 'hop_distance', 'entity_id', 'entity_type', 'label', 'raw_status',
    'impact_level', 'evidence_grade', 'last_success', 'reason', 'cluster']
  const data = rows.map(({ root, direction, distance, node, level, badges, reason, group }) =>
    [root, direction, distance, node.id, types[node.type], node.label, node.status,
      levels[level], badges.join(' / '), node.lastSuccess ?? '', reason, clusterNames[group]])
  return '\uFEFF' + [header, ...data].map(row => row.map(cell).join(',')).join('\r\n')
}
