<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import LineageCanvas from './LineageCanvas.vue'
import LineageImpactTable from './LineageImpactTable.vue'
import { colors, countImpact, groupNodes, levels, types, type ClusterId } from './monitor-clusters'
import { impactRows, type ImpactRow } from './monitor-impact'
import { authorizationFailed, expired, exportImpact, loadImpact, unavailable, type ServerImpact } from './lineage-service'
import { holdingFundName } from '../equity/fund-names'
import { bucketLabel } from './monitor-series'
import { operationalLabel, when } from './format'
import { api } from '../../api/client'
import { monitorJobs, readSourcePage, type Timeline } from './contracts'
import { historicalTopology, indexEdges, computeFullImpact, pathDiagnosis, verdictLabels, focusPath, needsAttention, type LineageEntity, type Hops, type LineageTopology, type Direction } from './monitor-topology'
import type { MonitorSelection } from './useMonitorSelection'

const props = defineProps<{ graph: LineageTopology; timeline?: Timeline; selection: MonitorSelection; historical: boolean; problemIds?: Map<string, string> }>()
const emit = defineEmits<{ clearCursor: []; selectEntity: [node?: LineageEntity, lane?: string, branch?: string]; direction: [value: Direction]; hops: [value: Hops]; task: [lane: string, open: boolean, jobKey?: string, runId?: string]; problems: [ids: string[]] }>()
const graph = computed(() => props.selection.cursorAt
  ? historicalTopology(props.graph, props.timeline, props.selection.cursorAt) : props.graph)
const expanded = ref(true)
const mobile = ref(false)
const picker = ref<HTMLSelectElement>()
const directory = computed(() => Object.entries(types).map(([type, label]) => ({
  label, items: graph.value.nodes.filter(node => node.type === type),
})))
const keyword = ref('')
function matchesTerm(node: LineageEntity, level: string, term: string) {
  return !term || [types[node.type], node.label, node.id, node.status, operationalLabel(node.status), level,
    ...(graph.value.diagnoses?.get(node.id)?.codes ?? [])].some(text => text.toLowerCase().includes(term))
}
const matches = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  return directory.value.map(group => ({
    ...group, items: group.items.filter(node => matchesTerm(node, levels[impact.value.get(node.id) ?? 'UNKNOWN'], term)),
  })).filter(group => group.items.length)
})
const byId = computed(() => new Map(graph.value.nodes.map(node => [node.id, node])))
const selected = computed(() => byId.value.get(props.selection.entityId ?? ''))
const current = computed(() => selected.value ?? graph.value.nodes.find(node => node.lanes.length && needsAttention(node)) ??
  graph.value.nodes.find(node => node.type === 'dataset') ?? graph.value.nodes[0])
const pickerValue = computed(() => matches.value.some(group => group.items.some(node => node.id === current.value?.id))
  ? current.value?.id : '')
const inspector = ref<HTMLElement>()
const diagnosis = computed(() => props.selection.cursorAt || !current.value ? undefined :
  pathDiagnosis({ ...graph.value, branch: props.selection.branch }, current.value, props.selection.lane))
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
const inventory = ref<InstanceType<typeof LineageImpactTable>>()
const canvas = ref<InstanceType<typeof LineageCanvas>>()
const table = ref(false)
const abnormal = ref(false)
const observed = ref(false)
const group = ref<ClusterId | ''>('')
const closed = ref(new Set<ClusterId>())
const directions = { both: '全部链路', upstream: '仅上游溯源', downstream: '仅下游影响' }
const server = shallowRef<ServerImpact>()
const readingImpact = ref(false)
const impactError = ref('')
const denied = ref(false)
const blocked = computed(() => readingImpact.value || denied.value || !!impactError.value)
function reportFailure(error: unknown) {
  if (authorizationFailed(error)) denied.value = true
  impactError.value = denied.value ? '血缘访问权限不足或会话已变更，请重新登录后刷新。'
    : expired(error) ? '血缘快照已过期，请刷新后重试。' : '血缘读取失败，请刷新后重试。'
}
const request = computed(() => {
  // Legacy health payloads have no extended directory. Replay is pinned to its own local graph.
  if (props.historical || props.selection.cursorAt || !graph.value.clusters || !current.value) return
  return { root: current.value.id, direction: props.selection.direction, hops: props.selection.hops, observed: observed.value }
})
// A synchronous generation also invalidates a change followed by an immediate undo.
let requestSeq = 0
watch([request, keyword, abnormal, group], () => { requestSeq++ }, { flush: 'sync' })
watch(request, async (query, _, onCleanup) => {
  server.value = undefined
  readingImpact.value = !!query
  if (!denied.value) impactError.value = ''
  if (!query) return
  let active = true
  onCleanup(() => { active = false })
  try {
    const result = await loadImpact(query, byId.value, () => active)
    if (active && result) {
      server.value = result
      denied.value = false
      impactError.value = ''
    }
  } catch (error) {
    if (active) reportFailure(error)
  } finally {
    if (active) readingImpact.value = false
  }
}, { immediate: true })
const impact = computed(() => {
  const local = graph.value.impactByNode ?? computeFullImpact(graph.value)
  if (!server.value) return local
  const merged = new Map(local)
  for (const row of server.value.rows) merged.set(row.node.id, row.level)
  return merged
})
const summary = computed(() => countImpact(impact.value.keys(), impact.value))
const business = computed(() => groupNodes(graph.value, impact.value))
const groups = computed(() => business.value.clusters.filter(g => !group.value || group.value === g.id))
const matching = computed(() => new Set(matches.value.flatMap(g => g.items.map(n => n.id)).filter(id =>
  (!abnormal.value || impact.value.get(id) !== 'UNAFFECTED') && (!group.value || business.value.owners.get(id) === group.value))))
const edges = computed(() => observed.value ? graph.value.edges.filter(e => e.evidence === 'OBSERVED') : graph.value.edges)
const path = computed(() => focusPath({ ...graph.value, edges: edges.value }, current.value?.id ?? '', props.selection.hops, props.selection.direction))
const rows = computed(() => {
  if (denied.value) return []
  if (!server.value) return impactRows(graph.value, current.value?.id ?? '', path.value, impact.value, business.value.owners)
    .filter(row => matching.value.has(row.node.id))
  const term = keyword.value.trim().toLowerCase()
  return server.value.rows.filter(row => (!group.value || group.value === row.group) &&
    (!abnormal.value || row.level !== 'UNAFFECTED') && matchesTerm(row.node, levels[row.level], term))
})
async function downloadCsv(ordered: ImpactRow[], active: () => boolean, save: (blob?: Blob) => void) {
  const view = server.value
  if (!view || blocked.value) return
  // The parent generation pins focus, direction, hops and filters. The child
  // pins ordering and download sequence. Only this request can replace its snapshot.
  const sequence = requestSeq
  const currentView = (expected: ServerImpact) => active() && sequence === requestSeq && server.value === expected
  try {
    let blob: Blob
    try {
      blob = await exportImpact(view, ordered)
    } catch (error) {
      if (!currentView(view)) return
      if (!expired(error)) throw error
      const fresh = await loadImpact(view.query, byId.value, () => currentView(view), false)
      if (!currentView(view)) return
      if (!fresh) return save()
      server.value = fresh
      await nextTick()
      const selected = inventory.value?.ordered
      if (!currentView(fresh) || !selected?.length) return
      const refreshed = await exportImpact(fresh, selected)
      if (currentView(fresh)) save(refreshed)
      return
    }
    if (currentView(view)) save(blob)
  } catch (error) {
    if (!active() || sequence !== requestSeq) return
    if (unavailable(error)) save()
    else reportFailure(error)
  }
}
const related = computed(() => [...(props.problemIds ?? [])].filter(([, id]) => path.value.ids.has(id)).map(([id]) => id))
const branches = computed(() => graph.value.diagnosesByNode?.get(current.value?.id ?? '') ?? [])
const scopes = computed(() => [...new Set([...path.value.edges].flatMap(edge =>
  edge.scope && (edge.source === current.value?.id || edge.target === current.value?.id) ? [edge.scope] : []))])
function switchBranch(component: string) {
  const branch = branches.value.find(b => b.component === component)
  if (branch) emit('selectEntity', current.value, branch.lane, component)
}
function toggle(id: ClusterId) {
  if (closed.value.has(id)) closed.value.delete(id)
  else closed.value.add(id)
}
function collapseHealthy() {
  for (const g of groups.value) if (g.counts.UNAFFECTED === g.members.length &&
    !g.members.some(n => n.id === current.value?.id || n.recoveredInBucket)) closed.value.add(g.id)
}
function resetFilters() {
  keyword.value = group.value = ''
  abnormal.value = observed.value = false
}
function locate() {
  const id = (keyword.value.trim() && !pickerValue.value ? matches.value[0]?.items[0] : current.value)?.id
  if (id && id === selected.value?.id) focusNode(id)
  else if (id) select(id)
}
function focusNode(id: string) {
  const owner = business.value.owners.get(id)
  if (owner) closed.value.delete(owner)
  if (group.value && group.value !== owner) group.value = ''
  table.value = false
  nextTick(() => {
    canvas.value?.center(id)
    if (inspector.value) inspector.value.scrollTop = 0
  })
}
function select(id: string, lane?: string) {
  const node = byId.value.get(id)
  if (node) {
    keyword.value = ''
    if (impact.value.get(id) === 'UNAFFECTED') abnormal.value = false
    focusNode(id)
  }
  emit('selectEntity', node, lane, lane ? diagnosis.value?.component : undefined)
}
async function reveal() {
  resetFilters()
  expanded.value = true
  await nextTick()
  if (current.value) focusNode(current.value.id)
  await nextTick()
  picker.value?.focus()
  picker.value?.scrollIntoView?.({ block: 'center' })
}
defineExpose({ reveal })

let media: MediaQueryList | undefined
function syncMedia() { mobile.value = !!media?.matches }
onMounted(() => {
  media = window.matchMedia?.('(max-width: 640px)')
  syncMedia()
  media?.addEventListener?.('change', syncMedia)
})
onBeforeUnmount(() => media?.removeEventListener?.('change', syncMedia))
function laneLabel(lane: string) {
  return byId.value.get('dataset:' + lane)?.label ?? byId.value.get('service:' + lane)?.label ?? '关联任务'
}
const sections = computed(() => [
  { title: '上游', ids: [...path.value.upstream].reverse().filter(id => matching.value.has(id)) },
  { title: '当前', ids: current.value ? [current.value.id] : [] },
  { title: '下游', ids: path.value.downstream.filter(id => matching.value.has(id)) },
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
const badges = computed(() => new Map(rows.value.map(row => [row.node.id, row.badges.join(' / ')])))
function pathEvidence(id: string) {
  if (id === current.value?.id) return '当前焦点'
  return badges.value.get(id)
}
</script>

<template>
  <section class="pipeline bento-card mtx-card" aria-label="数据血缘">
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
      <div class="kpis" aria-label="完整图影响态势">
        <strong>完整图影响态势</strong>
        <span :style="{ color: colors.DIRECT_FAILURE }">直接故障 {{ summary.DIRECT_FAILURE }}</span>
        <span :style="{ color: colors.POTENTIAL_IMPACT }">确认 / 潜在影响 {{ summary.CONFIRMED_IMPACT + summary.POTENTIAL_IMPACT }}</span>
        <span>待核验 {{ summary.UNKNOWN }}</span>
        <span :style="{ color: colors.UNAFFECTED }">未受影响 {{ summary.UNAFFECTED }}</span>
        <small>当前路径 {{ current ? path.ids.size : 0 }} 个实体 · 已折叠 {{ groups.filter(g => closed.has(g.id)).length }} 个业务簇</small>
      </div>
      <div class="controls">
        <div class="row">
          <div class="search">
            <input v-model="keyword" type="search" aria-label="搜索血缘节点" placeholder="搜索名称、代码或状态" @keydown.enter.prevent="locate">
            <select ref="picker" :value="pickerValue" aria-label="定位血缘节点" @change="select(($event.target as HTMLSelectElement).value)">
              <option value="">{{ !matches.length ? '无匹配节点' : keyword.trim() ? '选择匹配节点' : '全部节点' }}</option>
              <optgroup v-for="item in matches" :key="item.label" :label="item.label">
                <option v-for="node in item.items" :key="node.id" :value="node.id">{{ node.label }} · {{ operationalLabel(node.status) }}</option>
              </optgroup>
            </select>
            <button type="button" class="primary" :disabled="!matches.length" @click="locate">定位居中</button>
          </div>
          <div class="segment" role="group" aria-label="血缘方向">
            <button v-for="(label, dir) in directions" :key="dir" type="button" :aria-pressed="selection.direction === dir"
              @click="emit('direction', dir)">{{ label }}</button>
          </div>
          <div class="segment" role="group" aria-label="血缘跳数">
            <button v-for="value in ([1, 2, 3, 'full'] as const)" :key="value" type="button" :aria-pressed="selection.hops === value"
              @click="emit('hops', value)">{{ value === 'full' ? '完整路径' : value === 1 ? '一跳' : value + '跳' }}</button>
          </div>
          <div class="row views">
            <div class="segment" role="group" aria-label="切换血缘视图">
              <button type="button" :aria-pressed="!table" @click="table = false">血缘图谱</button>
              <button type="button" :aria-pressed="table" @click="table = true">影响清单</button>
            </div>
            <button type="button" :disabled="blocked || !rows.length" @click="inventory?.download()">导出 CSV</button>
          </div>
        </div>
        <div class="row filters">
          <small>筛选</small>
          <button type="button" :aria-pressed="abnormal" @click="abnormal = !abnormal">仅异常</button>
          <button type="button" :aria-pressed="observed" @click="observed = !observed">仅实测</button>
          <select v-model="group" aria-label="分组" @change="nextTick(() => canvas?.fit())">
            <option value="">全部分组</option>
            <option v-for="g in business.clusters" :key="g.id" :value="g.id">{{ g.label }}</option>
          </select>
          <button type="button" @click="resetFilters">重置</button>
          <div v-if="!mobile && !table" class="row views">
            <small>业务簇</small>
            <button type="button" @click="collapseHealthy">折叠纯正常簇</button>
            <button type="button" @click="closed.clear()">展开全部簇</button>
          </div>
        </div>
      </div>
      <p v-if="impactError" role="alert">{{ impactError }}</p>
      <div class="layout">
        <div class="pane">
          <LineageImpactTable ref="inventory" v-show="table" :rows="rows" :label="current?.label"
            :blocked="blocked" :server-csv="server ? downloadCsv : undefined" @locate="select" />
          <div v-if="mobile && !table" class="paths" aria-label="上下游路径">
            <details v-for="section in sections" :key="section.title" open>
              <summary>{{ section.title }} · {{ section.ids.length }}</summary>
              <button v-for="id in section.ids" :key="id" type="button" :aria-pressed="id === current?.id" @click="select(id)">
                {{ byId.get(id)?.label }} · {{ operationalLabel(byId.get(id)?.status) }}
                <small>{{ levels[impact.get(id) ?? 'UNKNOWN'] }} · {{ pathEvidence(id) }}</small>
              </button>
            </details>
          </div>
          <LineageCanvas v-if="!mobile" v-show="!table" ref="canvas" :groups="groups" :closed="closed" :edges="edges"
            :impact="impact" :path="path" :current="current?.id" :selected="selected?.id" :matches="matching" @toggle="toggle" @select="select" />
        </div>
        <aside ref="inspector" v-if="current" aria-label="节点详情" aria-live="polite">
          <small>节点详情 · {{ types[current.type] }} · {{ levels[impact.get(current.id) ?? 'UNKNOWN'] }}</small>
          <h3>{{ current.label }}</h3>
          <small>直接上游 {{ counts.up }} · 直接下游 {{ counts.down }} · 相邻已确认故障 {{ counts.faults }}</small>
          <p v-if="scopes.length" class="scope">当前路径作用域 · {{ scopes.join(' / ') }}</p>
          <section v-if="diagnosis" class="diagnosis" aria-label="四阶段诊断">
            <strong>四阶段诊断</strong>
            <small v-if="branches.length > 1"> · {{ branches.length }} 个分支</small>
            <select v-if="branches.length > 1" aria-label="诊断分支" :value="diagnosis.component"
              @change="switchBranch(($event.target as HTMLSelectElement).value)">
              <option v-for="b in branches" :key="b.component" :value="b.component">
                {{ byId.get('dataset:' + b.component)?.label ?? b.component }} · {{ b.component }}
              </option>
            </select>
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
.pipeline { min-width: 0; color: var(--pam-ink); overflow-wrap: anywhere; font-size: 12px; }
.pipeline * { min-width: 0; box-sizing: border-box; }
header, .row, .kpis, .actions, .search, .segment { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }
h2, h3 { margin: 0; font-size: 16px; }
header button, .views, .kpis small { margin-left: auto; }
small, dt, .kpis span { color: var(--pam-muted); font-size: 12px; }
.kpis { padding: 10px 0; }
.kpis span { background: var(--bg-muted, var(--pam-inset)); border-radius: var(--pam-control-radius); padding: 4px 7px; font-weight: 600; }
.controls { border: 1px solid var(--pam-border-soft); border-radius: 4px 4px 0 0; padding: 10px; background: var(--bg-muted, var(--pam-inset)); }
.search { flex: 1 1 350px; max-width: 465px; flex-wrap: nowrap; }
.search input, .search select { flex: 1 1 0; width: 0; }
.search select { max-width: 180px; }
select, button, summary, input { font: inherit; font-size: 12px; color: var(--pam-ink); padding: 6px 9px; max-width: 100%; }
select, button, summary { cursor: pointer; }
input, select, button, .segment { border: 1px solid var(--pam-border-soft); border-radius: var(--pam-control-radius); background: var(--pam-surface); }
select { text-overflow: ellipsis; }
button { color: var(--pam-link); }
.segment { padding: 2px; gap: 1px; }
.segment button { border: 0; padding: 5px 8px; border-radius: var(--pam-control-radius); }
button:disabled { opacity: .6; cursor: default; }
button:hover, button[aria-pressed=true] { background: var(--pam-accent-soft); border-color: var(--pam-accent); }
.segment button[aria-pressed=true], .primary { background: var(--pam-accent); color: var(--pam-paper); font-weight: 600; }
.filters { margin-top: 9px; }
.filters > :is(select,button) { border-radius: var(--pam-control-radius); padding-block: 4px; }
:focus-visible { outline: 2px solid var(--pam-accent); outline-offset: 2px; }
.layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(270px, 26%); border: 1px solid var(--pam-border-soft); border-top: 0; border-radius: 0 0 10px 10px; overflow: hidden; }
aside { max-height: 608px; overflow: auto; padding: 14px; border-left: 1px solid var(--pam-border-soft); }
aside h3 { margin: 5px 0; }
aside article { border-top: 1px solid var(--pam-border-soft); padding: 10px 0; }
aside details, .paths details { padding: 6px; background: var(--bg-muted, var(--pam-inset)); border-radius: var(--pam-control-radius); margin: 8px 0; }
aside > button { margin: 5px 4px 0 0; }
.scope { color: var(--pam-muted); background: var(--bg-muted, var(--pam-inset)); padding: 6px; }
.diagnosis { margin-top: 12px; padding-block: 12px; border-block: 1px solid var(--pam-border-soft); }
.diagnosis select { width: 100%; margin-top: 6px; }
.stages { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px; margin: 8px 0; }
.stages button { padding: 6px 2px; }
.stages .fault { color: var(--pam-danger); border-color: currentColor; font-weight: bold; }
dl { display: grid; grid-template-columns: auto 1fr; gap: 8px; }
dd { margin: 0; text-align: right; }
.actions { margin-top: 8px; }
.actions small { width: 100%; }
.replay { margin-top: 12px; padding: 12px; background: var(--pam-accent-soft); border-radius: var(--pam-control-radius); }
.replay span { display: block; }
.paths button { width: 100%; display: block; text-align: left; margin: 4px 0; }
.paths small { display: block; }
@media (max-width: 960px) {
  .layout { grid-template-columns: minmax(0, 1fr); }
  aside { border-left: none; border-top: 1px solid var(--pam-border-soft); }
}
@media (max-width: 640px) {
  .pipeline { padding: 10px; }
  .controls { padding: 6px; }
  .views, .kpis small { margin-left: 0; }
  .controls input, select, button, summary { min-height: 44px; padding-inline: 6px; }
  .segment { flex: 1 0 100%; }
  .segment button { flex: 1; padding-inline: 3px; }
  .views { width: 100%; }
  .views .segment { flex: 1; }
  .filters small { display: none; }
  .filters select { flex: 1; }
  .search { flex-wrap: wrap; }
  .search input { flex-basis: 100%; width: 100%; }
  .search select { max-width: none; }
  aside { max-height: none; padding: 10px; }
}
</style>
