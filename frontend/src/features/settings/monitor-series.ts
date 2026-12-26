import type { Timeline } from './contracts'
import type { Entity, Topology, LineageTopology } from './monitor-topology'

const beijing = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit',
  day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
export const bucketLabel = (at: string) => beijing.format(new Date(at)).slice(5)
export const eventNames = { RELEASE: '发布', MANUAL_MAINTENANCE: '人工维护', RECOVERY: '恢复' }
export const lanes = ['状态', '执行次数', '耗时（毫秒）'] as const
export type Lane = typeof lanes[number]

export function indexAt(data: Timeline, at: string) {
  return Math.floor((Date.parse(at) - Date.parse(data.start)) / (data.bucket_seconds * 1000))
}

export function historicalGraph(graph: Topology, data: Timeline | undefined, at: string): Topology
export function historicalGraph(graph: LineageTopology, data: Timeline | undefined, at: string): LineageTopology
export function historicalGraph(graph: LineageTopology, data: Timeline | undefined, at: string): LineageTopology {
  const index = data ? indexAt(data, at) : -1
  const states = new Map(data?.segments.filter(row => row.index === index).map(row => [row.entity, row]))
  const catalog = graph.nodes.filter(node => !node.faultOnly)
  const ids = new Set(catalog.map(node => node.id))
  const unmatchedHistoricalEntities = [...states.keys()].filter(id => !ids.has(id))
  for (const id of unmatchedHistoricalEntities) {
    const type = id.split(':')[0] as Entity['type']
    const key = id.slice(type.length + 1)
    catalog.push({ id, type, label: key, lanes: [], status: 'UNKNOWN', evidence: 'DECLARED',
      jobKey: type === 'job' ? key : undefined, sourceIdentifier: type === 'source' ? key : undefined })
  }
  return {
    unmatchedHistoricalEntities, clusters: graph.clusters,
    nodes: catalog.map(node => {
      const segment = states.get(node.id)
      return { id: node.id, label: node.label, type: node.type, lanes: node.lanes,
        jobKey: node.jobKey, sourceIdentifier: node.sourceIdentifier, status: segment?.latest_status ?? 'UNKNOWN',
        hadFailure: segment?.had_failure, recoveredInBucket: segment?.recovered_in_bucket,
        runId: segment?.sample_run_id ?? undefined, faultRunId: segment?.failed_run_id ?? undefined,
        evidence: segment ? 'OBSERVED' : 'DECLARED' }
    }),
    edges: graph.edges.filter(edge => ids.has(edge.source) && ids.has(edge.target))
      .map(edge => ({ ...edge, evidence: 'DECLARED' })),
  }
}

export const backupNames = { daily: '日备', restore: '恢复验证', independent: '独立副本' }
export const hostMetrics = { memory_usage_pct: '内存使用率', disk_usage_pct: '磁盘使用率' }
export type HostMetric = keyof typeof hostMetrics
export type HostHistory = Pick<Timeline, 'start' | 'end' | 'runtime'>

export function position(data: HostHistory, at: string) {
  return 100 * (Date.parse(at) - Date.parse(data.start)) / (Date.parse(data.end) - Date.parse(data.start))
}

export function resourcePath(data: HostHistory, key: HostMetric) {
  return resourceSeries(data, key)?.path ?? ''
}

export function resourceSeries(data: HostHistory, key: HostMetric) {
  let previous: number | undefined
  const dots: { x: number; y: number }[] = []
  const commands: string[] = []
  for (const point of data.runtime) {
    const value = point[key]
    const time = Date.parse(point.at)
    if (value == null) {
      previous = undefined
      continue
    }
    const connected = previous !== undefined && time - previous < 600000
    if (!connected) dots.push({ x: position(data, point.at), y: 100 - value })
    else if (commands.at(-1)?.startsWith('M')) dots.pop()
    commands.push((connected ? 'L' : 'M') + position(data, point.at).toFixed(4) + ' ' + (100 - value))
    previous = time
  }
  return commands.length ? { path: commands.some(command => command.startsWith('L')) ? commands.join(' ') : '', dots } : undefined
}
