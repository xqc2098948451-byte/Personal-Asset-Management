<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { init } from '../../charts/graph-echarts'
import { graphHeight, monitorOptions } from '../../charts/monitor-options'
import { holdingFundName } from '../equity/fund-names'
import { theme } from '../theme/seasonal-theme'
import { bucketLabel } from './monitor-series'
import { operationalLabel, when } from './format'
import { api } from '../../api/client'
import { monitorJobs, readSourcePage, type Timeline } from './contracts'
import { historicalTopology, indexEdges, compactTopology, pathDiagnosis, verdictLabels, focusPath, needsAttention, type Entity, type Hops, type Topology } from './monitor-topology'
import type { MonitorSelection } from './useMonitorSelection'

const props = defineProps<{ graph: Topology; timeline?: Timeline; selection: MonitorSelection; historical: boolean; problemIds?: Map<string, string> }>()
const emit = defineEmits<{ clearCursor: []; selectEntity: [node?: Entity, lane?: string]; hops: [value: Hops]; task: [lane: string, open: boolean, jobKey?: string, runId?: string]; problems: [ids: string[]] }>()
const graph = computed(() => props.selection.cursorAt
  ? historicalTopology(props.graph, props.timeline, props.selection.cursorAt) : props.graph)
const expanded = ref(true)
const all = ref(false)
const mobile = ref(false)
const canvas = ref<HTMLElement>()
const picker = ref<HTMLSelectElement>()
const types = { source: '来源', job: '任务', dataset: '数据集', consumer: '使用方', service: '服务' }
const directory = computed(() => Object.entries(types).map(([type, label]) => ({
  label, items: graph.value.nodes.filter(node => node.type === type),
})))
const keyword = ref('')
const matches = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  return directory.value.map(group => ({
    ...group, items: group.items.filter(node => [group.label, node.label, node.id, operationalLabel(node.status)]
      .some(text => text.toLowerCase().includes(term))),
  })).filter(group => group.items.length)
})
const byId = computed(() => new Map(graph.value.nodes.map(node => [node.id, node])))
const selected = computed(() => byId.value.get(props.selection.entityId ?? ''))
const pickerValue = computed(() => matches.value.some(group => group.items.some(node => node.id === selected.value?.id))
  ? selected.value?.id : '')
const current = computed(() => selected.value ?? graph.value.nodes.find(node => node.lanes.length && needsAttention(node)) ??
  graph.value.nodes.find(node => node.type === 'dataset') ?? graph.value.nodes[0])
const inspector = ref<HTMLElement>()
const diagnosis = computed(() => !props.selection.cursorAt && current.value && pathDiagnosis(graph.value, current.value, props.selection.lane))
const channel = computed(() => current.value?.channel)
const purposes: Record<string, string> = {
  'eid-purchase-monitor-catalog': '基金申购公告目录', 'eid-purchase-monitor-document': '基金申购公告原文',
  'eid-nav': '基金净值', 'eid-detail': '基金详情', 'eid-live-metadata': '基金基本资料',
  'eid-live-catalog': '基金公告目录', 'eid-live-announcement': '基金公告原文',
}
function sourceLabel(identifier: string) {
  const code = identifier.match(/(?:^|\D)(\d{6})(?!\d)/)?.[1]
  if (!code || current.value?.sourceIdentifier === 'SOURCE06') return current.value?.label ?? '注册来源'
  const purpose = purposes[identifier.replace(/-\d{6}$/, '')] ?? current.value?.label ?? '注册来源'
  const name = holdingFundName(code)
  return [name === '名称未提供' ? '基金' : name, code, purpose].join(' · ')
}
const details = ref<ReturnType<typeof readSourcePage>>()
const loading = ref(false)
const detailError = ref(false)
let generation = 0
watch([() => current.value?.id, () => props.selection.cursorAt], () => {
  generation++
  details.value = undefined
  loading.value = detailError.value = false
})
async function loadSources() {
  const id = current.value?.sourceIdentifier
  if (!id || loading.value || props.selection.cursorAt) return
  const token = ++generation
  const params = new URLSearchParams({ channel: id, limit: '25' })
  if (details.value?.next_cursor) params.set('cursor', details.value.next_cursor)
  loading.value = true
  detailError.value = false
  try {
    const page = readSourcePage(await api.request('/api/v1/system/monitor/sources/?' + params))
    if (generation === token) details.value = { ...page, sources: [...(details.value?.sources ?? []), ...page.sources] }
  } catch {
    if (generation === token) detailError.value = true
  } finally {
    if (generation === token) loading.value = false
  }
}
const path = computed(() => focusPath(graph.value, current.value?.id ?? '', props.selection.hops))
const focus = computed(() => selected.value ? path.value.ids : new Set<string>())
const visible = computed(() => all.value ? graph.value : compactTopology(graph.value, focus.value))
const related = computed(() => [...(props.problemIds ?? [])].filter(([, id]) => path.value.ids.has(id)).map(([id]) => id))
const grouped = computed(() => {
  const shown = new Set(visible.value.nodes.map(node => node.id))
  return directory.value.map(group => ({ ...group, items: group.items.filter(node => !shown.has(node.id)) }))
    .filter(group => group.items.length)
})
const hiddenHealthy = computed(() => grouped.value.reduce((sum, group) => sum +
  group.items.filter(n => ['HEALTHY', 'SUCCEEDED', 'CHANGED', 'UNCHANGED'].includes(n.status)).length, 0))
const hiddenOther = computed(() => graph.value.nodes.length - visible.value.nodes.length - hiddenHealthy.value)
function laneLabel(lane: string) {
  return byId.value.get('dataset:' + lane)?.label ?? byId.value.get('service:' + lane)?.label ?? '关联任务'
}
const sections = computed(() => [
  { title: '上游', ids: [...path.value.upstream].reverse() },
  { title: '当前', ids: current.value ? [current.value.id] : [] },
  { title: '下游', ids: path.value.downstream },
])
const adjacency = computed(() => indexEdges(graph.value.edges))
const counts = computed(() => {
  const id = current.value?.id ?? ''
  const up = new Set(adjacency.value.reverse.get(id)?.map(e => e.source))
  const down = new Set(adjacency.value.forward.get(id)?.map(e => e.target))
  const direct = new Set([...up, ...down])
  const faults = graph.value.nodes.filter(n => direct.has(n.id) && n.evidence === 'OBSERVED' && needsAttention(n)).length
  return { up: up.size, down: down.size, faults }
})
const upstreamIds = computed(() => new Set(path.value.upstream))
function pathEvidence(id: string) {
  const upstream = upstreamIds.value.has(id)
  const edges = upstream ? adjacency.value.forward : adjacency.value.reverse
  const evidence = (edges.get(id) ?? []).filter(edge => path.value.ids.has(upstream ? edge.target : edge.source))
  return [...new Set(evidence.map(edge => edge.evidence === 'OBSERVED' ? '实测关联' : '声明依赖'))].join(' / ')
}
function select(id: string, lane?: string) { emit('selectEntity', byId.value.get(id), lane) }
function resetScroll() {
  for (const el of [canvas.value?.parentElement, inspector.value]) if (el) {
    el.scrollTop = 0
    el.scrollLeft = 0
  }
}
async function reveal() {
  keyword.value = ''
  expanded.value = true
  await nextTick()
  resetScroll()
  picker.value?.focus()
  picker.value?.scrollIntoView?.({ block: 'center' })
}
defineExpose({ reveal })

let chart: ReturnType<typeof init> | undefined
let observer: ResizeObserver | undefined
let media: MediaQueryList | undefined
function syncMedia() { mobile.value = !!media?.matches }
let width = 0, height = 0
function draw(reset = false) {
  const el = canvas.value
  if (!el?.clientWidth) return
  if (!chart) {
    width = el.clientWidth
    height = el.clientHeight
    chart = init(el, undefined, { renderer: 'svg' })
    chart.on('click', event => { if (event.dataType === 'node') select(event.name) })
  }
  chart.setOption(monitorOptions(visible.value, focus.value, selected.value?.id ?? null, theme.value, el.clientWidth, canvasHeight.value), reset)
}
function resize() {
  const el = canvas.value
  if (!el?.clientWidth || (chart && width === el.clientWidth && height === el.clientHeight)) return
  width = el.clientWidth
  height = el.clientHeight
  chart?.resize()
  draw()
}
const fit = ref(true)
const canvasHeight = computed(() => fit.value ? Math.min(420, graphHeight(visible.value)) : graphHeight(visible.value))
async function resetView(autoFit = true) {
  fit.value = autoFit
  await nextTick()
  if (canvas.value && height !== canvas.value.clientHeight) resize()
  resetScroll()
  draw(true)
}
function dispose() {
  observer?.disconnect()
  chart?.dispose()
  chart = undefined
}
onMounted(() => {
  media = window.matchMedia?.('(max-width: 640px)')
  syncMedia()
  media?.addEventListener?.('change', syncMedia)
})
watch(canvas, el => {
  dispose()
  if (!el) return
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(resize)
    observer.observe(el)
  }
  draw()
}, { flush: 'post' })
watch([visible, focus, theme], () => draw(), { flush: 'post' })
watch(() => props.selection.entityId, resetScroll, { flush: 'post' })
onBeforeUnmount(() => { dispose(); media?.removeEventListener?.('change', syncMedia) })
</script>

<template>
  <section class="pipeline bento-card" aria-label="数据血缘">
    <header>
      <h2>数据血缘</h2>
      <small>{{ graph.nodes.length }} 个节点</small>
      <button type="button" :aria-expanded="expanded" aria-controls="lineage-body" @click="expanded = !expanded">{{ expanded ? '收起' : '展开' }}拓扑</button>
    </header>
    <div v-if="selection.cursorAt" class="replay" role="status">
      <strong>当前目录上的历史时段回放 · {{ bucketLabel(selection.cursorAt) }}（北京时间）</strong>
      <button type="button" @click="emit('clearCursor')">返回实时</button>
      <span>目录与依赖关系固定于进入回放时，仅显示所选时段的任务和来源记录，缺少采样时状态待核验。其他面板继续实时更新。</span>
    </div>
    <div v-if="expanded" id="lineage-body">
      <p v-if="!selection.cursorAt && historical" role="status">上次快照，仅供参考</p>
      <p v-if="graph.unmatchedHistoricalEntities?.length">当前目录未匹配的历史实体（单独显示） · {{ graph.unmatchedHistoricalEntities.join('、') }}</p>
      <div class="controls">
        <input v-model="keyword" type="search" aria-label="搜索血缘节点" placeholder="搜索节点名称、类型或状态">
        <select ref="picker" :value="pickerValue" aria-label="定位血缘节点" @change="select(($event.target as HTMLSelectElement).value)">
          <option value="">{{ !matches.length ? '无匹配节点' : keyword.trim() ? '选择匹配节点' : '全部节点' }}</option>
          <optgroup v-for="group in matches" :key="group.label" :label="group.label">
            <option v-for="node in group.items" :key="node.id" :value="node.id">{{ node.label }} · {{ operationalLabel(node.status) }}</option>
          </optgroup>
        </select>
        <button v-for="value in (['full', 1] as const)" :key="value" type="button" :aria-pressed="selection.hops === value" @click="emit('hops', value)">{{ value === 1 ? '一跳' : '完整路径' }}</button>
        <button v-if="!mobile" type="button" @click="resetView()">重置视角</button>
        <button v-if="!mobile" type="button" :aria-pressed="!fit" @click="resetView(!fit)">{{ fit ? '100%' : '适配画布' }}</button>
        <button v-if="!mobile && graph.nodes.length > 40" type="button" @click="all = !all"><span v-if="!all && hiddenOther">另有 {{ hiddenOther }} 个其他节点 · </span><span v-if="!all && grouped.length">已收起 {{ hiddenHealthy }} 个正常节点 · </span>{{ all ? '精简视图' : '展开全部' }} · {{ visible.nodes.length }}/{{ graph.nodes.length }}</button>
      </div>
      <div class="layout">
        <div v-if="mobile" class="paths" aria-label="上下游路径">
          <details v-for="section in sections" :key="section.title" open>
            <summary>{{ section.title }} · {{ section.ids.length }}</summary>
            <button v-for="id in section.ids" :key="id" type="button" :aria-pressed="id === current?.id" @click="select(id)">
              {{ byId.get(id)?.label }} · {{ operationalLabel(byId.get(id)?.status) }}
              <small v-if="id !== current?.id">{{ pathEvidence(id) }}</small>
            </button>
          </details>
        </div>
        <div v-else>
          <div class="legend" aria-label="血缘图例">
            <span style="color:var(--pam-danger)">◆ 实心菱形 持续故障</span>
            <span style="color:var(--pam-warning)">◇ 空心橙菱 曾失败已恢复</span>
            <span>○ 空心圆 未知</span><span>■ 方块 已停用</span>
            <span style="color:var(--pam-success)">● 正常</span>
            <span>━ 实线 实测关联</span><span>┄ 虚线 声明依赖</span>
          </div>
          <small>拖动平移，滚轮缩放，重置视角适配画布。</small>
          <div class="columns"><span>来源</span><span>任务</span><span>数据集</span><span>使用方</span><span>服务</span></div>
          <div class="viewport" tabindex="0" role="region" aria-label="血缘图，可用上方列表定位节点">
            <div ref="canvas" aria-hidden="true" :style="{ height: canvasHeight + 'px' }" />
          </div>
          <details v-if="grouped.length" class="paths">
            <summary>已分组节点 · {{ grouped.map(group => group.label + ' ' + group.items.length).join(' / ') }}</summary>
            <template v-for="group in grouped" :key="group.label">
              <button v-for="node in group.items" :key="node.id" type="button" @click="select(node.id)">{{ group.label }} · {{ node.label }}</button>
            </template>
          </details>
        </div>
        <aside ref="inspector" v-if="current" aria-label="节点详情" aria-live="polite">
          <section v-if="diagnosis" class="diagnosis" aria-label="四阶段诊断">
            <strong>故障诊断</strong>
            <div class="stages">
              <button v-for="step in diagnosis.stages" :key="step.type" type="button" :disabled="!step.nodeId"
                :aria-pressed="step.nodeId === current.id" :class="{ fault: diagnosis.primaryFaultStage === step.type }"
                @click="step.nodeId && select(step.nodeId, diagnosis.lane)">
                {{ step.label }} · {{ verdictLabels[step.status] }}
              </button>
            </div>
            <p v-if="diagnosis.completeness">{{ diagnosis.completeness }}</p>
            <div v-if="diagnosis.failingSources.length > 1">异常来源
              <button v-for="id in diagnosis.failingSources" :key="id" type="button"
                @click="select(id, diagnosis.lane)">{{ byId.get(id)?.label }}</button>
            </div>
            <p v-if="diagnosis.codes.length">涉及 {{ diagnosis.codes.length }} 项，展开技术标识查看代码。</p>
            <p v-if="diagnosis.summary">{{ diagnosis.summary }}</p>
            <p v-if="diagnosis.impact">{{ diagnosis.impact }}</p>
            <button v-if="diagnosis.lane && diagnosis.jobKey && monitorJobs.includes(diagnosis.jobKey)" type="button"
              aria-haspopup="dialog" @click="emit('task', diagnosis.lane, true, diagnosis.jobKey, diagnosis.runId)">执行追踪</button>
            <details :key="current.id">
              <summary>技术标识</summary>
              <p>{{ current.id }}</p>
              <p v-if="diagnosis.runId">{{ diagnosis.runId }}</p>
              <p v-if="diagnosis.codes.length">失败代码 · {{ diagnosis.codes.join('、') }}</p>
            </details>
          </section>
          <details v-else :key="current.id"><summary>技术标识</summary>{{ current.id }}</details>
          <small>{{ types[current.type] }}</small>
          <h3>{{ current.label }}</h3>
          <small>直接上游 {{ counts.up }} · 直接下游 {{ counts.down }} · 相邻已确认故障 {{ counts.faults }}</small>
          <template v-if="selection.cursorAt && current.runId">
            <p>时段内最新运行 · {{ current.runId }}<span v-if="current.recoveredInBucket">（已恢复，非失败运行）</span></p>
            <button v-if="current.jobKey && monitorJobs.includes(current.jobKey) && current.lanes.length"
              type="button" aria-haspopup="dialog" @click="emit('task', current.lanes[0], true, current.jobKey, current.runId)">追踪时段内最新运行</button>
          </template>
          <button v-if="selection.cursorAt && current.faultRunId && current.jobKey && monitorJobs.includes(current.jobKey) && current.lanes.length"
            type="button" aria-haspopup="dialog" @click="emit('task', current.lanes[0], true, current.jobKey, current.faultRunId)">追踪时段内失败运行</button>
          <p v-if="current.hadFailure">{{ current.recoveredInBucket ? '时段内曾失败，随后成功' : '时段内有失败记录' }}</p>
          <dl>
            <dt>状态</dt><dd>{{ operationalLabel(current.status) }}</dd>
            <dt>证据</dt><dd>{{ current.evidence === 'OBSERVED' ? (selection.cursorAt ? '时段回执' : '快照记录') : '目录声明' }}</dd>
            <dt>{{ current.versionLabel ?? '配置版本' }}</dt><dd>{{ current.version ?? '未提供' }}</dd>
            <dt>{{ current.successLabel ?? '最近成功' }}</dt><dd>{{ when(current.lastSuccess, false) }}</dd>
          </dl>
          <details v-if="channel" :key="current.id">
            <summary>注册来源 · {{ channel.total }}</summary>
            <p>通道回执 · {{ operationalLabel(channel.receipt) }}</p>
            <p>失败 {{ channel.failed }} · 降级 {{ channel.degraded }} · 部分成功 {{ channel.partial }} · 未知 {{ channel.unknown }}</p>
            <details v-if="channel.unmapped.length || channel.unhealthySamples.length">
              <summary>来源标识与原始状态</summary>
              <p v-for="item in channel.unmapped.length ? channel.unmapped : channel.unhealthySamples" :key="item">{{ item }}</p>
            </details>
            <template v-if="channel.paginated">
              <p>已加载 {{ details?.sources.length ?? 0 }} / 总计 {{ channel.total }} 条</p>
              <article v-for="item in details?.sources" :key="item.source_id">
                <strong>{{ sourceLabel(item.identifier) }}</strong>
                <div>{{ operationalLabel(item.status) }} · {{ when(item.last_attempt_at, false) }}</div>
                <details>
                  <summary>技术标识与版本</summary>
                  标识 {{ item.identifier }} · 版本 {{ item.version }} · ID {{ item.source_id }}
                </details>
              </article>
              <p v-if="details && !details.sources.length">无注册版本明细</p>
              <p v-if="detailError" role="alert">来源明细读取失败</p>
              <button v-if="!details || details.next_cursor" type="button" :disabled="loading" @click="loadSources">
                {{ loading ? '读取中…' : detailError ? '重试' : details ? '加载更多' : '加载来源明细（含各版本）' }}
              </button>
            </template>
          </details>
          <button v-if="selected" type="button" @click="emit('selectEntity')">清除定位</button>
          <button v-if="!selection.cursorAt && related.length" type="button" aria-haspopup="dialog" @click="emit('problems', related)">关联问题 · {{ related.length }}</button>
          <div v-for="lane in selection.cursorAt ? [] : current.lanes" :key="lane" class="actions">
            <small v-if="current.lanes.length > 1">{{ laneLabel(lane) }}</small>
            <button type="button" :aria-label="'筛选任务 ' + laneLabel(lane)" @click="emit('task', lane, false)">筛选任务</button>
            <button type="button" :aria-label="'打开任务 ' + laneLabel(lane)" aria-haspopup="dialog" @click="emit('task', lane, true)">打开任务</button>
          </div>
        </aside>
      </div>
    </div>
  </section>
</template>

<style scoped>
.pipeline { min-width: 0; padding: 18px; color: var(--pam-ink); overflow-wrap: anywhere; }
.pipeline * { min-width: 0; box-sizing: border-box; }
header, .controls, .actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
h2, h3 { margin: 0; font-size: 17px; }
header button { margin-left: auto; }
small, dt { color: var(--pam-muted); font-size: 12px; }
.controls { margin: 14px 0; }
select, button, summary { font: inherit; font-size: 13px; cursor: pointer; color: var(--pam-link); padding: 7px 11px; max-width: 100%; }
input, select, button { border: 1px solid var(--pam-border-soft); border-radius: var(--pam-control-radius); background: var(--pam-surface); }
select { flex: 1 1 200px; width: 100%; text-overflow: ellipsis; }
button:hover, button[aria-pressed=true] { background: var(--pam-accent-soft); border-color: var(--pam-accent); }
:focus-visible { outline: 2px solid var(--pam-accent); outline-offset: 2px; }
.diagnosis { font-size: 12px; margin-bottom: 12px; padding-bottom: 10px; border-bottom: 1px solid var(--pam-border-soft); }
.stages { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px; margin: 8px 0; }
.stages button { padding: 6px 2px; font-size: 12px; }
.stages .fault { color: var(--pam-danger); border-color: currentColor; font-weight: bold; }
.layout { display: grid; grid-template-columns: minmax(0, 1fr) 240px; gap: 16px; }
.columns { display: grid; grid-template-columns: repeat(5, 1fr); text-align: center; margin: 12px 0; font-size: 13px; }
.controls input { flex: 1 1 170px; padding: 8px 10px; font: inherit; font-size: 13px; color: var(--pam-ink); }
.replay { margin-top: 12px; padding: 14px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; color: var(--pam-paper); background: var(--pam-ink); border-radius: var(--pam-control-radius); }
.replay span { flex-basis: 100%; font-size: 13px; }
.replay button { margin-left: auto; background: var(--pam-paper); color: var(--pam-ink); }
aside article { border-top: 1px solid var(--pam-border-soft); padding: 10px 0; font-size: 13px; }
.viewport, aside { max-height: 420px; overflow: auto; }
aside, details { padding: 12px; background: var(--pam-glass-inset); border-radius: var(--pam-control-radius); }
aside { padding-bottom: 36px; scroll-padding-bottom: 36px; }
dl { display: grid; grid-template-columns: auto 1fr; gap: 8px; font-size: 13px; }
dd { margin: 0; text-align: right; }
.actions, details { margin-top: 8px; }
.actions small { width: 100%; }
.paths button { width: 100%; display: block; text-align: left; margin: 4px 0; }
.paths small { display: block; }
@media (max-width: 960px) { .layout { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 640px) {
  .pipeline { padding: 12px; }
  .controls { display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px; }
  .controls :is(input,select) {grid-column:1/-1;min-width:0;width:100%;}
  .controls input, select, button, summary { min-height: 44px; }
  aside { max-height: none; }
}

.columns { background: var(--pam-glass-inset); border:1px solid var(--pam-border-soft); border-radius:6px; padding-block:7px; margin-bottom:0; font-weight:600; }
.columns span + span { border-left:1px solid var(--pam-border); }
.viewport { border:1px solid var(--pam-border-soft); border-top:0; border-radius:0 0 6px 6px; }
aside details { overflow-wrap:anywhere; font-size:12px; color:var(--pam-muted); }
.legend { display: flex; gap: 4px 14px; flex-wrap: wrap; color: var(--pam-muted); font-size: 12px; }
</style>
