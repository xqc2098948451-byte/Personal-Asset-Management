import { types, type Cluster, type ClusterId, type CompoundEdge } from './monitor-clusters'
import type { EntityType } from './monitor-topology'

export const columns = Object.keys(types) as EntityType[]
export const stride = 288
const width = 212
export interface Rect { x: number; y: number; w: number; h: number }
interface Card extends Rect { ports: Map<string, number>; gutter: number }
export interface Size { width: number; height: number }

export function focusViewport(size: Size, box: Rect, zoom = 1) {
  return { zoom, x: size.width / 2 - (box.x + box.w / 2) * zoom, y: size.height / 2 - (box.y + box.h / 2) * zoom }
}

export function fitViewport(size: Size, graph: Size) {
  const zoom = Math.min(size.width / graph.width, size.height / graph.height, 1)
  return focusViewport(size, { x: 0, y: 0, w: graph.width, h: graph.height }, zoom)
}

function curve(from: Card, to: Card, port: string) {
  const x = from.x + from.w, y = from.ports.get(port) ?? from.y + from.h / 2
  const tx = to.x, ty = to.y + to.h / 2
  const start = 'M' + x + ',' + y
  const end = tx + ',' + ty
  const gap = tx - x
  if (gap > 0 && gap <= stride) {
    const mid = x + gap / 2
    return start + ' C' + mid + ',' + y + ' ' + mid + ',' + ty + ' ' + end
  }
  // Skip columns, same-level services and reverse dependencies use the inter-cluster gutter.
  const gy = from.gutter
  return start + ' C' + (x + 52) + ',' + y + ' ' + x + ',' + gy + ' ' + (x + 32) + ',' + gy +
    ' L' + (tx - 32) + ',' + gy + ' C' + tx + ',' + gy + ' ' + (tx - 52) + ',' + ty + ' ' + end
}

function arrange(groups: Cluster[], closed: Set<ClusterId>, edges: CompoundEdge[]) {
  const boxes = new Map<ClusterId, Rect>()
  const cards = new Map<string, Card>()
  const ports = new Map<string, Set<string>>()
  for (const edge of edges) {
    if (!ports.has(edge.source)) ports.set(edge.source, new Set())
    ports.get(edge.source)!.add(edge.port)
  }
  function place(id: string, box: Rect, gutter: number) {
    const keys = [...(ports.get(id) ?? [])].sort()
    const step = Math.min(22, box.h / (keys.length + 1))
    const slots = keys.map((key, i) => [key, box.y + box.h / 2 + (i - (keys.length - 1) / 2) * step] as const)
    cards.set(id, { ...box, gutter, ports: new Map(slots) })
  }
  let y = 52
  for (const group of groups) {
    const cols = columns.map(type => group.members.filter(n => n.type === type).map(n => n.id).sort())
    const used = cols.flatMap((col, i) => col.length ? [i] : [])
    const left = used[0], right = used[used.length - 1]
    const x = left * stride + 22
    const rows = Math.max(...cols.map(col => col.length))
    const collapsed = closed.has(group.id)
    const w = collapsed ? 352 : Math.max(300, (right - left) * stride + width + 32)
    const h = collapsed ? 68 : rows * 70 + 36
    const box = { x, y, w, h }
    boxes.set(group.id, box)
    if (collapsed) place('cluster:' + group.id, box, y - 11)
    else cols.forEach((col, depth) => col.forEach((id, i) => {
      place(id, { x: depth * stride + 38, y: y + 36 + (rows - col.length) * 35 + i * 70, w: width, h: 56 }, y - 11)
    }))
    y += h + 22
  }
  const paths = new Map(edges.map(e => [e.key, curve(cards.get(e.source)!, cards.get(e.target)!, e.port)]))
  return { boxes, cards, paths, width: Math.max(columns.length * stride, ...[...boxes.values()].map(b => b.x + b.w + 44)), height: y }
}

// One entry per workbench. Only geometry is retained, never statuses or receipts.
export function createLayoutCache() {
  let previous = ''
  let layout: ReturnType<typeof arrange>
  return (groups: Cluster[], closed: Set<ClusterId>, edges: CompoundEdge[]) => {
    const key = JSON.stringify([groups.map(g => [g.id, closed.has(g.id),
      g.members.map(n => [n.type, n.id]).sort()]), edges.map(e => e.key).sort()])
    if (previous !== key) {
      layout = arrange(groups, closed, edges)
      previous = key
    }
    return layout
  }
}
