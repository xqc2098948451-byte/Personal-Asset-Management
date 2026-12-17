import { operationalLabel } from '../features/settings/format'
import { bucketLabel, eventNames, indexAt, lanes, type Lane } from '../features/settings/monitor-series'
import type { Timeline } from '../features/settings/contracts'
import type { BarSeriesOption, LineSeriesOption, GraphSeriesOption } from 'echarts/charts'
import { needsAttention, type EntityType, type Topology } from '../features/settings/monitor-topology'
import type { Theme } from '../features/theme/seasonal-theme'

const columns: Record<EntityType, number> = { source: 0, job: 1, dataset: 2, consumer: 3, service: 3 }
// Mirror the solid theme.css tokens. SVG presentation attributes require resolved colors.
const colors = {
  light: { success: '#0F766E', ink: '#17192E', muted: '#656B8A', accent: '#4E46B4', warning: '#AA6100', danger: '#B83344', surface: '#FDFDFF' },
  dark: { success: '#34D399', ink: '#F8FAFC', muted: '#90A0BA', accent: '#818CF8', warning: '#FBBF24', danger: '#FB7185', surface: '#171E2E' },
}

export function monitorOptions(graph: Topology, path: Set<string>, selected: string | null, theme: Theme, width: number) {
  const palette = colors[theme]
  const names = new Map(graph.nodes.map(node => [node.id, operationalLabel(node.label)]))
  const counts = [0, 0, 0, 0]
  for (const node of graph.nodes) counts[columns[node.type]]++
  const index = [0, 0, 0, 0]
  const rows = Math.max(...counts, 2)
  const cell = Math.floor(width / 4)
  const rank = (id: string) => id === selected ? 0 : path.has(id) ? 1 : 2
  const ordered = [...graph.nodes].sort((a, b) => rank(a.id) - rank(b.id))
  const faults = new Set(ordered.filter(needsAttention).map(n => n.id))
  // A channel alert alone does not establish impact across all its declared branches.
  const affected = new Set(ordered.filter(n => n.type !== 'source' && faults.has(n.id)).map(n => n.id))
  for (const id of affected) for (const edge of graph.edges) if (edge.source === id) affected.add(edge.target)
  const series: GraphSeriesOption = {
    type: 'graph', layout: 'none', roam: false, left: cell / 2, right: cell / 2, top: 18, bottom: 38,
    edgeSymbol: ['none', 'arrow'], edgeSymbolSize: 7, emphasis: { scale: false },
    data: ordered.map(node => {
      const fault = faults.has(node.id)
      const col = columns[node.type]
      const active = path.has(node.id)
      const opacity = !path.size || active ? 1 : 0.24
      return {
        id: node.id, name: node.id, x: col * cell,
        y: index[col]++ * 54 * (rows - 1) / Math.max(1, counts[col] - 1),
        symbol: fault ? 'diamond' : 'circle',
        symbolSize: selected === node.id ? 22 : fault ? 18 : 13,
        itemStyle: { opacity, color: fault ? palette.danger : active ? palette.accent : palette.muted,
          borderWidth: selected === node.id ? 4 : fault ? 3 : 1,
          borderColor: selected === node.id ? palette.accent : fault ? palette.danger : palette.surface },
        label: { show: true, position: 'bottom', color: palette.ink, width: cell - 10, overflow: 'truncate',
          opacity, fontWeight: fault ? 'bold' : 'normal', formatter: () => operationalLabel(node.label) },
        tooltip: { formatter: () => [names.get(node.id), operationalLabel(node.status), operationalLabel(node.evidence)].join('\n') },
      }
    }),
    links: graph.edges.map(edge => {
      const active = path.has(edge.source) && path.has(edge.target)
      return { ...edge, lineStyle: { type: edge.evidence === 'OBSERVED' ? 'solid' : 'dashed',
        width: active ? 2.5 : 1.4, opacity: active ? 1 : path.size ? 0.12 : 0.55,
        color: faults.has(edge.target) ? palette.danger : affected.has(edge.source) ? palette.warning
          : active ? palette.accent : palette.muted },
        tooltip: { formatter: () => [names.get(edge.source), '→ ' + names.get(edge.target), edge.evidence === 'OBSERVED' ? '实测关联' : '声明依赖'].join('\n') } }
    }),
  }
  return { animation: false, tooltip: { renderMode: 'richText' as const, confine: true,
    backgroundColor: palette.surface, textStyle: { color: palette.ink } }, series: [series] }
}
export function graphHeight(graph: Topology) {
  const counts = [0, 0, 0, 0]
  for (const node of graph.nodes) counts[columns[node.type]]++
  return Math.max(4, ...counts) * 54 + 2
}

export function timelineOptions(data: Timeline, theme: Theme, cursor: string | null, tab?: Lane) {
  const palette = colors[theme]
  const groups = tab ? [tab] : lanes
  const labels = data.buckets.map(b => bucketLabel(b.at))
  const series: (BarSeriesOption | LineSeriesOption)[] = []
  const marks = data.annotations.map(a => ({ xAxis: indexAt(data, a.at), name: eventNames[a.event] as string,
    lineStyle: { color: palette.accent } }))
  if (cursor) marks.push({ xAxis: indexAt(data, cursor), name: '选中', lineStyle: { color: palette.ink } })
  groups.forEach((group, i) => {
    const common = { xAxisIndex: i, yAxisIndex: i }
    const first = series.length
    if (group === '状态') {
      series.push({ ...common, type: 'bar', name: '状态', barWidth: '100%',
        data: data.buckets.map(b => ({ value: 1, itemStyle: {
          color: b.failed ? palette.danger : b.skipped ? palette.muted : b.succeeded ? palette.success : palette.muted,
          opacity: b.failed || b.succeeded || b.skipped ? 1 : 0.12,
        }, tooltip: { formatter: b.failed ? '失败' : b.skipped ? '跳过' : b.succeeded ? '成功' : '暂无样本或未知' } })) })
    } else if (group === '执行次数') {
      for (const [field, name, color] of [['succeeded', '成功', palette.success], ['failed', '失败', palette.danger],
        ['skipped', '跳过', palette.muted]] as const)
        series.push({ ...common, type: 'bar', name, stack: 'outcomes', itemStyle: { color }, data: data.buckets.map(b => b[field]) })
      series.push({ ...common, type: 'line', name: '重试', showSymbol: false, color: palette.accent,
        data: data.buckets.map(b => b.retries) })
    } else {
      for (const [field, name, color] of [['p50_ms', '中位耗时', palette.success], ['p95_ms', '95分位慢耗时', palette.accent]] as const)
        series.push({ ...common, type: 'line', name, color, symbol: 'circle', symbolSize: 4, showAllSymbol: true,
          data: data.buckets.map(b => b[field]) })
    }
    series[first].markLine = { symbol: 'none', label: { show: false }, data: marks }
  })
  return {
    animation: false, series,
    tooltip: { renderMode: 'richText' as const, confine: true, backgroundColor: palette.surface, textStyle: { color: palette.ink } },
    title: groups.map((text, i) => ({ text, top: i * 146, left: 0, textStyle: { color: palette.ink, fontSize: 13 } })),
    grid: groups.map((_, i) => ({ left: 48, right: 12, top: i * 146 + 32, height: 82 })),
    xAxis: groups.map((_, gridIndex) => ({ type: 'category' as const, gridIndex, data: labels,
      axisLabel: { color: palette.muted, hideOverlap: true }, axisTick: { show: false } })),
    yAxis: groups.map((group, gridIndex) => ({ type: 'value' as const, gridIndex, show: group !== '状态',
      splitNumber: 3, minInterval: 1, axisLabel: { color: palette.muted }, splitLine: { lineStyle: { opacity: 0.15 } } })),
    dataZoom: [{ type: 'slider' as const, xAxisIndex: groups.map((_, i) => i), bottom: 4, height: 20,
      borderColor: palette.muted, textStyle: { color: palette.ink }, showDetail: false }],
  }
}
