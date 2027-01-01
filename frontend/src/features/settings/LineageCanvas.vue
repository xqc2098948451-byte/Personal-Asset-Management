<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { colors, levels, projectEdges, types, type Cluster, type ClusterId } from './monitor-clusters'
import { columns, createLayoutCache, fitViewport, focusViewport, stride } from './monitor-layout'
import type { Edge, ImpactLevel, focusPath } from './monitor-topology'
import { operationalLabel } from './format'

const props = defineProps<{
  groups: Cluster[]; closed: Set<ClusterId>; edges: Edge[]; impact: Map<string, ImpactLevel>
  path: ReturnType<typeof focusPath>; current?: string; selected?: string; matches: Set<string>
}>()
const emit = defineEmits<{ select: [id: string]; toggle: [id: ClusterId] }>()
const projected = computed(() => projectEdges(props.edges, props.groups, props.closed))
const cachedLayout = createLayoutCache()
const layout = computed(() => cachedLayout(props.groups, props.closed, projected.value))
const viewport = ref<HTMLElement>()
const size = ref({ width: 800, height: 540 })
const camera = ref({ x: 0, y: 0, zoom: 1 })
const minimap = ref(true)
const transform = computed(() => 'translate(' + camera.value.x + ' ' + camera.value.y + ') scale(' + camera.value.zoom + ')')
const bounds = computed(() => props.groups.map(group => {
  const counts = group.counts
  const affected = counts.CONFIRMED_IMPACT + counts.POTENTIAL_IMPACT
  const focused = group.members.some(n => props.path.ids.has(n.id))
  const color = counts.DIRECT_FAILURE ? 'var(--pam-danger)' : affected ? 'var(--pam-warning)' :
    focused ? 'var(--pam-accent)' : 'var(--pam-muted)'
  return { ...layout.value.boxes.get(group.id)!, ...group, color, affected, focused, collapsed: props.closed.has(group.id) }
}))
const cards = computed(() => props.groups.flatMap(group => props.closed.has(group.id) ? [] : group.members.map(node => {
  const pos = layout.value.cards.get(node.id)!
  const level = props.impact.get(node.id) ?? 'UNKNOWN'
  const distance = props.path.distance.get(node.id)
  const tag = node.recoveredInBucket ? '曾失败已恢复' : level === 'UNAFFECTED' ? operationalLabel(node.status) : levels[level]
  const color = node.recoveredInBucket ? 'var(--pam-warning)' : node.status === 'DISABLED' ? 'var(--pam-muted)' : colors[level]
  const opacity = !props.matches.has(node.id) ? 0.15 : distance === undefined ? 0.45 : 1
  const slots = [...pos.ports].map(([key, y]) => ({
    key, y, label: key === 'bond_quote' ? '报价' : key === 'bond_contract' ? '合约' : '',
  }))
  return { ...pos, node, color, opacity, tag, slots, distance }
})))
const paths = computed(() => projected.value.map(edge => {
  const active = edge.originals.some(e => props.path.edges.has(e))
  const kind = edge.evidence
  const grade = kind === 'MIXED' ? '混合 · 实测 + 声明' : kind === 'OBSERVED' ? '实测关联' : '目录声明'
  const color = kind === 'MIXED' ? 'var(--pam-warning)' : active ? 'var(--pam-accent)' : 'var(--pam-muted)'
  return { ...edge, active, grade, color, d: layout.value.paths.get(edge.key) }
}).sort((a, b) => Number(a.active) - Number(b.active)))

let mode: 'initial' | 'fit' | 'manual' = 'initial'
function fit() {
  mode = 'fit'
  const frame = { ...size.value, height: size.value.height - 30 }
  camera.value = fitViewport(frame, layout.value)
  camera.value.y += 30
}
function center(id = props.current) {
  const box = id && layout.value.cards.get(id)
  if (!box) return fit()
  mode = 'manual'
  const zoom = Math.min(1.35, Math.max(0.95, camera.value.zoom))
  camera.value = focusViewport(size.value, box, zoom)
}
function initialView() {
  center()
  if (props.selected || mode === 'fit') return
  mode = 'initial'
  // Older catalogs can omit the host column. Keep the first populated layer in view.
  const left = Math.min(...bounds.value.map(b => b.x))
  camera.value.x = Math.min(camera.value.x, 14 - left * camera.value.zoom)
  const top = 38 - (bounds.value[0]?.y ?? 0) * camera.value.zoom
  if (camera.value.y < top && top - camera.value.y < 80) camera.value.y = top
}
defineExpose({ center, fit })
function zoomBy(factor: number, x = size.value.width / 2, y = size.value.height / 2) {
  mode = 'manual'
  const old = camera.value
  const zoom = Math.min(2.5, Math.max(0.05, old.zoom * factor))
  camera.value = { zoom, x: x - (x - old.x) * zoom / old.zoom, y: y - (y - old.y) * zoom / old.zoom }
}
function wheel(e: WheelEvent) {
  const rect = viewport.value!.getBoundingClientRect()
  zoomBy(e.deltaY > 0 ? 0.9 : 1.1, e.clientX - rect.left, e.clientY - rect.top)
}
let drag: { x: number; y: number; id: number } | undefined
function start(e: PointerEvent) {
  if (e.button || (e.target as Element).closest('[role=button]')) return
  viewport.value?.setPointerCapture(e.pointerId)
  drag = { id: e.pointerId, x: e.clientX - camera.value.x, y: e.clientY - camera.value.y }
}
function move(e: PointerEvent) {
  if (drag?.id !== e.pointerId) return
  mode = 'manual'
  camera.value = { ...camera.value, x: e.clientX - drag.x, y: e.clientY - drag.y }
}
function jump(e: MouseEvent) {
  const svg = e.currentTarget as SVGSVGElement
  const matrix = svg.getScreenCTM()
  if (!matrix) return
  mode = 'manual'
  const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(matrix.inverse())
  camera.value = focusViewport(size.value, { x: p.x, y: p.y, w: 0, h: 0 }, camera.value.zoom)
}
let observer: ResizeObserver | undefined
function resize() {
  const el = viewport.value
  if (!el?.clientWidth) return
  const old = size.value
  size.value = { width: el.clientWidth, height: el.clientHeight || 540 }
  if (mode === 'fit') fit()
  else if (mode === 'initial' && !props.selected) initialView()
  else {
    camera.value.x += (size.value.width - old.width) / 2
    camera.value.y += (size.value.height - old.height) / 2
  }
}
onMounted(() => {
  resize()
  if (props.selected) center()
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(resize)
    observer.observe(viewport.value!)
  }
})
onBeforeUnmount(() => observer?.disconnect())
watch(layout, (next, previous) => {
  if (!previous.cards.size && next.cards.size) {
    initialView()
  } else if (mode === 'fit') fit()
  else if (props.current && mode === 'initial' && !props.selected && !props.closed.size) initialView()
  else if (props.current) {
    const group = props.groups.find(g => g.members.some(n => n.id === props.current))
    center(group && props.closed.has(group.id) ? 'cluster:' + group.id : props.current)
  }
}, { flush: 'post' })
</script>

<template>
  <div class="graph">
    <div class="chrome">
      <div class="legend" aria-label="血缘图例">
        <span :style="{ color: colors.DIRECT_FAILURE }">● 直接故障</span>
        <span :style="{ color: colors.POTENTIAL_IMPACT }">● 潜在影响 / 曾失败</span>
        <span :style="{ color: colors.UNAFFECTED }">● 未受影响</span>
        <span>━ 实测</span><span>┄ 声明</span><span :style="{ color: colors.POTENTIAL_IMPACT }">┉ 混合</span>
      </div>
      <div class="tools">
        <button type="button" aria-label="缩小" @click="zoomBy(0.8)">−</button>
        <output>{{ Math.round(camera.zoom * 100) }}%</output>
        <button type="button" aria-label="放大" @click="zoomBy(1.25)">＋</button>
        <button type="button" @click="fit">适配</button>
        <button type="button" :aria-pressed="minimap" @click="minimap = !minimap">小地图</button>
      </div>
    </div>
    <div ref="viewport" class="viewport" @wheel.prevent="wheel" @pointerdown="start" @pointermove="move"
      @pointerup="drag = undefined" @pointercancel="drag = undefined" @lostpointercapture="drag = undefined">
      <svg class="main" width="100%" height="100%" role="group" aria-label="交互式数据血缘图">
        <defs>
          <marker id="lineage-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
            <path d="M0 0L10 5L0 10Z" fill="var(--pam-muted)" />
          </marker>
        </defs>
        <g class="world" :transform="transform">
          <rect v-for="(type, i) in columns" :key="type" :x="i * stride" y="0" :width="stride" :height="layout.height"
            fill="var(--pam-muted)" :fill-opacity="i % 2 ? 0.05 : 0" />
          <g v-for="b in bounds" :key="b.id">
            <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h" :stroke="b.color" :stroke-opacity="b.focused ? 1 : 0.55"
              stroke-width="1.5" stroke-dasharray="6 4" rx="4" :fill="b.collapsed ? 'var(--pam-surface)' : b.color" :fill-opacity="b.collapsed ? 1 : 0.045" />
          </g>
          <path v-for="e in paths" :key="e.key" :d="e.d" :data-evidence="e.evidence" :data-active="e.active"
            fill="none" :stroke="e.color" :stroke-opacity="e.active ? 0.95 : e.evidence === 'MIXED' ? 0.7 : 0.22"
            :stroke-width="e.active ? 2.4 : 1.4" :stroke-dasharray="e.evidence === 'MIXED' ? '8 3 2 3' : e.evidence === 'DECLARED' ? '5 4' : undefined"
            marker-end="url(#lineage-arrow)">
            <title>{{ e.grade }} · {{ e.originals.length }} 条关联 · {{ e.source }} → {{ e.target }}</title>
          </path>
          <g v-for="b in bounds" :key="b.id" :transform="'translate(' + b.x + ' ' + b.y + ')'" tabindex="0" role="button"
            :aria-label="(b.collapsed ? '展开' : '收起') + b.label" :aria-expanded="!b.collapsed" :data-cluster="b.id"
            @click="emit('toggle', b.id)" @keydown.enter.prevent="emit('toggle', b.id)" @keydown.space.prevent="emit('toggle', b.id)">
            <rect :width="b.w" :height="b.collapsed ? b.h : 30" fill="transparent" />
            <text x="14" :y="b.collapsed ? 26 : 21" font-weight="600">{{ b.label }} ({{ b.members.length }})</text>
            <text v-if="b.collapsed" x="14" y="49" class="muted">已折叠 · 故障 {{ b.counts.DIRECT_FAILURE }} · 影响 {{ b.affected }} · 待核验 {{ b.counts.UNKNOWN }}</text>
            <text v-else-if="b.counts.DIRECT_FAILURE" x="165" y="21" :fill="colors.DIRECT_FAILURE">● {{ b.counts.DIRECT_FAILURE }} 异常</text>
            <rect :x="b.collapsed ? 280 : 234" :y="b.collapsed ? 20 : 5" width="54" height="23" rx="4" class="card" stroke="var(--pam-border)" />
            <text :x="b.collapsed ? 307 : 261" :y="b.collapsed ? 36 : 21" text-anchor="middle">{{ b.collapsed ? '+ 展开' : '− 收起' }}</text>
          </g>
          <g v-for="c in cards" :key="c.node.id" :data-node-id="c.node.id" :opacity="c.opacity" role="button" tabindex="0"
            :aria-label="c.node.label + ' · ' + c.tag" :aria-pressed="current === c.node.id"
            @click="emit('select', c.node.id)" @keydown.enter.prevent="emit('select', c.node.id)" @keydown.space.prevent="emit('select', c.node.id)">
            <title>{{ c.node.label }} · {{ c.node.id }} · {{ operationalLabel(c.node.status) }} · {{ c.tag }}</title>
            <rect v-if="current === c.node.id" :x="c.x - 4" :y="c.y - 4" :width="c.w + 8" :height="c.h + 8" rx="4"
              fill="none" stroke="var(--pam-accent)" stroke-width="3" />
            <rect :x="c.x" :y="c.y" :width="c.w" :height="c.h" rx="4" class="card" :stroke="c.color" stroke-width="1.5" />
            <rect :x="c.x" :y="c.y" width="5" :height="c.h" rx="2" :fill="c.color" />
            <text :x="c.x + 13" :y="c.y + 20" class="muted">{{ types[c.node.type] }}{{ c.distance ? ' · ' + c.distance + ' 跳' : '' }}</text>
            <text :x="c.x + c.w - 10" :y="c.y + 20" :fill="c.color" text-anchor="end">{{ c.tag.slice(0, 9) }}</text>
            <text :x="c.x + 13" :y="c.y + 42" font-weight="600">{{ c.node.label.length > 14 ? c.node.label.slice(0, 14) + '…' : c.node.label }}</text>
            <g v-for="slot in c.slots" :key="slot.key" :data-port="slot.key">
              <title>{{ slot.key }}</title>
              <circle :cx="c.x + c.w" :cy="slot.y" :r="c.slots.length > 6 ? 2 : 4" fill="var(--pam-accent)" stroke="var(--pam-surface)" />
              <text v-if="slot.label" :x="c.x + c.w + 7" :y="slot.y - 3" class="port">{{ slot.label }}</text>
            </g>
          </g>
        </g>
        <g class="depth" pointer-events="none">
          <rect width="100%" height="30" class="card" />
          <text v-for="(type, i) in columns" :key="type" :x="camera.x + (i + 0.5) * stride * camera.zoom" y="20" text-anchor="middle">
            Lv{{ i }}{{ camera.zoom > 0.28 ? ' · ' + types[type] : '' }}
          </text>
        </g>
      </svg>
      <svg v-if="minimap" class="mini" :viewBox="'0 0 ' + layout.width + ' ' + layout.height" aria-label="血缘小地图"
        @pointerdown.stop @click.stop="jump">
        <rect v-for="b in bounds" :key="b.id" :x="b.x" :y="b.y" :width="b.w" :height="b.h" :fill="b.color" opacity=".22" />
        <rect v-for="c in cards" :key="c.node.id" :x="c.x" :y="c.y" :width="c.w" :height="c.h" :fill="c.color" :opacity="c.opacity" />
        <rect :x="-camera.x / camera.zoom" :y="-camera.y / camera.zoom" :width="size.width / camera.zoom" :height="size.height / camera.zoom"
          fill="var(--pam-accent)" fill-opacity=".09" stroke="var(--pam-accent)" stroke-width="2" vector-effect="non-scaling-stroke" />
      </svg>
    </div>
  </div>
</template>

<style scoped>
.chrome, .tools, .legend { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
.chrome { justify-content: space-between; padding: 8px 10px; font-size: 12px; color: var(--pam-muted); }
.legend { gap: 4px 10px; }
button { cursor: pointer; font: inherit; border-radius: var(--pam-control-radius); border: 1px solid var(--pam-border); background: var(--pam-surface); color: var(--pam-link); padding: 3px 7px; }
button:hover, button[aria-pressed=true] { background: var(--pam-accent-soft); }
output { min-width: 40px; text-align: center; }
.viewport { position: relative; height: 540px; overflow: hidden; background: var(--bg-muted, var(--pam-inset)); touch-action: none; cursor: grab; user-select: none; border-top: 1px solid var(--pam-border-soft); }
.viewport:active { cursor: grabbing; }
.main { display: block; font: 12px var(--pam-font); fill: var(--pam-ink); }
.card { fill: var(--pam-surface); }
.muted { fill: var(--pam-muted); }
.port { paint-order: stroke; stroke: var(--pam-surface); stroke-width: 3px; }
[role=button] { cursor: pointer; }
[role=button]:is(:hover,:focus-visible) { opacity: 1; outline: 2px solid var(--pam-accent); }
.mini { position: absolute; right: 12px; bottom: 12px; width: 150px; height: 102px; cursor: crosshair; border: 1px solid var(--pam-border); border-radius: var(--pam-control-radius); background: var(--pam-surface); }
</style>
