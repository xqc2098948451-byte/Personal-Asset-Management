import { operationalLabel } from '../features/settings/format'
import { bucketLabel, eventNames, indexAt, lanes, type Lane } from '../features/settings/monitor-series'
import type { Timeline } from '../features/settings/contracts'
import type { BarSeriesOption, LineSeriesOption, GraphSeriesOption } from 'echarts/charts'
import { indexEdges, needsAttention, type EntityType, type Topology } from '../features/settings/monitor-topology'
import type { Theme } from '../features/theme/seasonal-theme'

const columns: Record<EntityType, number> = { source: 0, job: 1, dataset: 2, consumer: 3, service: 4 }
// Mirror the solid theme.css tokens. SVG presentation attributes require resolved colors.
const colors = {
  light: { success: '#0F766E', ink: '#090D16', muted: '#59677B', accent: '#2563EB', warning: '#B46A14', danger: '#B83344', surface: '#FFFFFF' },
  dark: { success: '#34D399', ink: '#F9FAFB', muted: '#90A0BA', accent: '#38BDF8', warning: '#FBBF24', danger: '#FB7185', surface: '#12151C' },
}

function resolvedColors(theme: Theme) {
  const palette = { ...colors[theme] }
  if (typeof document === 'undefined' || typeof getComputedStyle !== 'function') return palette
  const style = getComputedStyle(document.documentElement)
  for (const key of Object.keys(palette) as (keyof typeof palette)[]) {
    const value = style?.getPropertyValue?.('--pam-' + key)?.trim()
    if (value && !value.includes('var(')) palette[key] = value
  }
  return palette
}

export function monitorOptions(graph: Topology, path: Set<string>, selected: string | null, theme: Theme, width: number, height = graphHeight(graph)) {
  const palette = resolvedColors(theme)
  const names = new Map(graph.nodes.map(node => [node.id, operationalLabel(node.label)]))
  const index = indexEdges(graph.edges)
  const oneHopNeighborIds = new Set([
    ...(index.forward.get(selected ?? '') ?? []).map(edge => edge.target),
    ...(index.reverse.get(selected ?? '') ?? []).map(edge => edge.source),
  ])
  const cell = width / 5
  const rank = (id: string) => id === selected ? 0 : path.has(id) ? 1 : 2
  const ordered = [...graph.nodes].sort((a, b) => rank(a.id) - rank(b.id))
  const groups = Array.from({ length: 5 }, () => [] as string[])
  const column = new Map<string, number>()
  for (const node of ordered) {
    column.set(node.id, columns[node.type])
    groups[columns[node.type]].push(node.id)
  }
  const y = new Map<string, number>()
  const span = (Math.max(2, ...groups.map(group => group.length)) - 1) * 54
  function position(group: string[]) {
    group.forEach((id, i) => y.set(id, group.length === 1 ? span / 2 : span * i / (group.length - 1)))
  }
  groups.forEach(position)
  // Sweep by physical column, including service links that point back to consumers.
  for (const step of [1, -1]) {
    for (let col = step === 1 ? 1 : 3; col >= 0 && col < 5; col += step) {
      const group = groups[col]
      const centers = new Map<string, number>()
      for (const id of group) {
        let sum = 0, count = 0
        function include(other: string) {
          if ((col - (column.get(other) ?? col)) * step <= 0) return
          sum += y.get(other)!
          count++
        }
        for (const edge of index.reverse.get(id) ?? []) include(edge.source)
        for (const edge of index.forward.get(id) ?? []) include(edge.target)
        centers.set(id, count ? sum / count : y.get(id)!)
      }
      group.sort((a, b) => centers.get(a)! - centers.get(b)! || rank(a) - rank(b))
      position(group)
    }
  }
  const faults = new Set(ordered.filter(needsAttention).map(n => n.id))
  // A channel alert alone does not establish impact across all its declared branches.
  const affected = new Set(ordered.filter(n => n.type !== 'source' && faults.has(n.id)).map(n => n.id))
  const protectedTargets = new Set(ordered.filter(n => n.status === 'DISABLED' ||
    (n.type === 'dataset' && !needsAttention(n) && ['CHANGED', 'UNCHANGED'].includes(n.status))).map(n => n.id))
  const propagates = (source: string, target: string) => affected.has(source) && !protectedTargets.has(target)
  for (const id of affected) for (const edge of index.forward.get(id) ?? [])
    if (propagates(id, edge.target)) affected.add(edge.target)
  // ECharts fits the occupied extent. Reserve empty columns and keep a nonzero single-column view.
  const first = Math.max(0, groups.findIndex(group => group.length))
  const last = Math.max(first, ...groups.map((group, i) => group.length ? i : 0))
  const inset = first === last ? 0 : 0.5
  const top = 22, bottom = 50
  const available = Math.max(1, height - top - bottom)
  // In the fitted view, put labels beside closely spaced nodes. At 100% every row has 54px.
  const compact = available / (span / 54) < 44
  const offset = compact ? Math.max(0, cell / 2 - 16) : 0
  const series: GraphSeriesOption = {
    type: 'graph', layout: 'none', roam: true, scaleLimit: { min: 0.5, max: 2.2 },
    left: (first + inset) * cell - offset,
    right: (4 - last + inset) * cell + offset, top, bottom,
    edgeSymbol: ['none', 'arrow'], edgeSymbolSize: 7, emphasis: { scale: false },
    data: ordered.map(node => {
      const fault = faults.has(node.id)
      const col = columns[node.type]
      const active = path.has(node.id)
      const gap = available / Math.max(1, groups[col].length - 1)
      const recovered = !fault && !!(node.hadFailure && node.recoveredInBucket)
      const unknown = node.status === 'UNKNOWN' || node.status === 'NEVER_RUN'
      const disabled = node.status === 'DISABLED'
      const showLabel = gap >= 16 || selected === node.id || fault || recovered || oneHopNeighborIds.has(node.id)
      const color = fault ? palette.danger : recovered ? palette.warning : unknown || disabled ? palette.muted : palette.success
      const hollow = recovered || (unknown && !fault)
      const opacity = !path.size || active ? 1 : 0.24
      return {
        id: node.id, name: node.id, x: col * cell,
        y: y.get(node.id)!,
        symbol: fault || recovered ? 'diamond' : disabled ? 'rect' : 'circle',
        symbolSize: selected === node.id ? 22 : Math.min(fault || recovered ? 18 : 13, Math.max(5, gap - 5)),
        itemStyle: { opacity, color: hollow ? palette.surface : color,
          borderWidth: selected === node.id ? 4 : hollow ? 2 : 1,
          borderColor: color },
        label: { show: showLabel, position: compact ? 'right' : 'bottom', color: palette.ink,
          width: Math.max(1, cell - (compact ? 36 : 10)), overflow: 'truncate',
          opacity, fontWeight: fault ? 'bold' : 'normal', formatter: () => operationalLabel(node.label) },
        tooltip: { formatter: () => [names.get(node.id), operationalLabel(node.status), operationalLabel(node.evidence),
          fault && node.hadFailure && '时段内有失败记录，未观察到恢复',
          recovered && '时段内曾失败已恢复，样本为时段内最新运行'].filter(Boolean).join('\n') },
      }
    }),
    links: graph.edges.map(edge => {
      const active = path.has(edge.source) && path.has(edge.target)
      return { ...edge, lineStyle: { type: edge.evidence === 'OBSERVED' ? 'solid' : 'dashed',
        width: active ? 2.5 : 1.4, opacity: active ? 1 : path.size ? 0.12 : 0.55,
        color: faults.has(edge.target) ? palette.danger : propagates(edge.source, edge.target) ? palette.warning
          : active ? palette.accent : palette.muted },
        tooltip: { formatter: () => [names.get(edge.source), '→ ' + names.get(edge.target), edge.evidence === 'OBSERVED' ? '实测关联' : '声明依赖'].join('\n') } }
    }),
  }
  return { animation: false, tooltip: { renderMode: 'richText' as const, confine: true,
    backgroundColor: palette.surface, textStyle: { color: palette.ink } }, series: [series] }
}
export function graphHeight(graph: Topology) {
  const counts = [0, 0, 0, 0, 0]
  for (const node of graph.nodes) counts[columns[node.type]]++
  return Math.max(4, ...counts) * 54 + 18
}

function statusBar(b: Timeline['buckets'][number], palette: typeof colors[Theme]) {
  const kind = b.failed ? b.succeeded ? '混合' : '失败'
    : b.succeeded ? '成功' : b.skipped ? '跳过' : b.n ? '结果未知' : '无记录'
  const color = { 混合: palette.warning, 失败: palette.danger, 成功: palette.success,
    跳过: palette.muted, 结果未知: palette.muted, 无记录: palette.muted }[kind]
  return { value: 1, itemStyle: { color, opacity: kind === '无记录' ? 0.12 : kind === '结果未知' ? 0.45 : 1 },
    tooltip: { formatter: bucketLabel(b.at) + ' · ' + kind + '\n成功 ' + b.succeeded + ' · 失败 ' + b.failed + ' · 跳过 ' + b.skipped } }
}

export function timelineOptions(data: Timeline, theme: Theme, cursor: string | null, tab?: Lane, metric: 'jobs' | 'requests' = 'jobs') {
  const requests = metric === 'requests' && data.requests
  const buckets = requests || data.buckets
  const palette = resolvedColors(theme)
  const groups = tab ? [tab] : lanes
  const labels = buckets.map(b => bucketLabel(b.at))
  const series: (BarSeriesOption | LineSeriesOption)[] = []
  const marks = data.annotations.map(a => ({ xAxis: indexAt(data, a.at), name: eventNames[a.event] as string,
    lineStyle: { color: palette.accent } }))
  if (cursor) marks.push({ xAxis: indexAt(data, cursor), name: '选中', lineStyle: { color: palette.ink } })
  groups.forEach((group, i) => {
    const common = { xAxisIndex: i, yAxisIndex: i }
    const first = series.length
    if (group === '状态') {
      series.push({ ...common, type: 'bar', name: '状态', barWidth: '100%',
        data: buckets.map(b => statusBar(b, palette)) })
    } else if (group === '执行次数') {
      for (const [field, name, color] of [['succeeded', '成功', palette.success], ['failed', '失败', palette.danger],
        ['skipped', '跳过', palette.muted]] as const)
        series.push({ ...common, type: 'bar', name, stack: 'outcomes', itemStyle: { color }, data: buckets.map(b => b[field]) })
      if (!requests) series.push({ ...common, type: 'line', name: '重试', showSymbol: false, color: palette.accent,
        lineStyle: { type: 'dashed' }, data: buckets.map(b => b.retries) })
    } else {
      for (const [field, name, color] of [['p50_ms', '中位耗时', palette.success], ['p95_ms', '95分位慢耗时', palette.accent]] as const)
        series.push({ ...common, type: 'line', name, color, symbol: 'circle', symbolSize: 4, showAllSymbol: true,
          lineStyle: field === 'p50_ms' ? { width: 1.5, type: 'solid' } : { width: 2.5, type: 'dashed' },
          connectNulls: false,
          data: buckets.map(b => !b.n ? null : { value: b[field], symbol: b.n < 20 ? 'emptyCircle' : 'circle',
            symbolSize: b.n < 20 ? 5 : 4 }) })
    }
    series[first].markLine = { symbol: 'none', label: { show: false }, data: marks }
  })
  return {
    animation: false, series,
    tooltip: { renderMode: 'richText' as const, confine: true, backgroundColor: palette.surface, textStyle: { color: palette.ink } },
    title: groups.map((text, i) => ({ text: requests && text === '执行次数' ? '请求次数' : text, top: i * 146, left: 0, textStyle: { color: palette.ink, fontSize: 13 } })),
    grid: groups.map((_, i) => ({ left: 48, right: 12, top: i * 146 + 32, height: 82 })),
    xAxis: groups.map((_, gridIndex) => ({ type: 'category' as const, gridIndex, data: labels,
      axisLabel: { color: palette.muted, hideOverlap: true }, axisTick: { show: false } })),
    yAxis: groups.map((group, gridIndex) => ({ type: 'value' as const, gridIndex, show: group !== '状态',
      splitNumber: 3, minInterval: 1, axisLabel: { color: palette.muted }, splitLine: { lineStyle: { opacity: 0.15 } } })),
    dataZoom: [{ type: 'slider' as const, xAxisIndex: groups.map((_, i) => i), bottom: 4, height: 20,
      borderColor: palette.muted, textStyle: { color: palette.ink }, showDetail: false }],
  }
}
