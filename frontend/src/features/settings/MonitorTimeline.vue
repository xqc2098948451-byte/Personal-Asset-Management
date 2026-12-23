<script setup lang="ts">
import { computed, inject, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { routerKey } from 'vue-router'
import { api, ApiError } from '../../api/client'
import { init } from '../../charts/echarts'
import { timelineOptions } from '../../charts/monitor-options'
import { theme } from '../theme/seasonal-theme'
import { readTimeline, type Timeline } from './contracts'
import { backupNames, hostMetrics, position, resourceSeries, bucketLabel, eventNames, indexAt, lanes, type Lane } from './monitor-series'

const ranges = { current: '实时', '24h': '24 小时', '7d': '7 天' }
type Range = keyof typeof ranges
const emit = defineEmits<{ loaded: [data?: Timeline]; history: [data: Timeline]; inspect: [range: Range, at: string | null, timeline?: Timeline] }>()
const props = defineProps<{ persist?: boolean }>()
const history = inject(routerKey, null)?.options.history
function locationUrl() {
  try {
    return new URL(history?.location ?? window.location.href, 'http://localhost')
  } catch { return undefined }
}
const initial = props.persist ? locationUrl()?.searchParams : undefined
const savedRange = initial?.get('window')
const range = ref<Range>(savedRange === '24h' || savedRange === '7d' ? savedRange : props.persist ? '24h' : 'current')
const pendingAt = ref(range.value === 'current' ? null : initial?.get('cursor') ?? null)
const data = shallowRef<Timeline>()
const failed = ref(false)
const cursor = ref<number>()
const root = ref<HTMLElement>()
const events = ref<HTMLElement>()
let jumpPending = false
const canvas = ref<HTMLElement>()
const singleLane = ref(false)
const tab = ref<Lane>('状态')
const refresh = ref(0)
const bucket = computed(() => cursor.value === undefined ? undefined : data.value?.buckets[cursor.value])
const metric = ref<'jobs' | 'requests'>(range.value !== 'current' && initial?.get('metric') === 'requests' ? 'requests' : 'jobs')

// Replace this entry without triggering the app's navigation scroll reset.
function persistReplay() {
  if (!props.persist) return
  const url = locationUrl()
  if (!url) return
  const previous = url.search
  const params = url.searchParams
  if (!params.has('window') && range.value === '24h' && metric.value === 'jobs' && !bucket.value) return
  if (range.value === 'current') {
    for (const key of ['window', 'metric', 'cursor']) params.delete(key)
  } else {
    params.set('window', range.value)
    params.set('metric', metric.value)
    const at = bucket.value?.at ?? pendingAt.value
    if (at) params.set('cursor', at)
    else params.delete('cursor')
  }
  if (url.search === previous) return
  const path = url.pathname + url.search + url.hash
  try {
    if (history) history.replace(path)
    else window.history.replaceState(window.history.state, '', path)
  } catch { /* Embedded browsers may disable history writes. */ }
}
watch([range, metric, bucket, pendingAt], persistReplay, { flush: 'post', immediate: true })
const selectedStats = computed(() => {
  const i = cursor.value
  const dto = data.value
  if (!dto || i === undefined) return []
  return dto.requests ? [{ label: '任务', row: dto.buckets[i] }, { label: '来源请求', row: dto.requests[i] }]
    : [{ label: '任务与来源', row: dto.buckets[i] }]
})
const failures = computed(() => data.value?.segments.filter(s => s.index === cursor.value && s.had_failure) ?? [])
const anomalies = computed(() => {
  const dto = data.value
  if (!dto) return []
  const failedSegments = new Set(dto.segments.filter(s => s.had_failure).map(s => s.index))
  return dto.buckets.flatMap((b, i) =>
    b.failed || dto.requests?.[i]?.failed || failedSegments.has(i) ? [i] : [])
})
const previousAnomaly = computed(() => anomalies.value.filter(i => i < (cursor.value ?? Infinity)).at(-1))
const nextAnomaly = computed(() => anomalies.value.find(i => i > (cursor.value ?? -1)))
const selectedEvents = computed(() => {
  const dto = data.value
  return dto?.annotations.filter(a => indexAt(dto, a.at) === cursor.value) ?? []
})
const hostPaths = computed(() => {
  const dto = data.value
  return dto ? {
    memory_usage_pct: resourceSeries(dto, 'memory_usage_pct'),
    disk_usage_pct: resourceSeries(dto, 'disk_usage_pct'),
  } : undefined
})
const selectedHost = computed(() => {
  const dto = data.value
  return dto?.runtime.filter(p => indexAt(dto, p.at) === cursor.value) ?? []
})
const stateNames = { HEALTHY: '正常', DEGRADED: '异常', UNKNOWN: '未知' }
function inspect(index?: number) {
  cursor.value = index
  emit('inspect', range.value, bucket.value?.at ?? null, data.value)
}
function change(value: Range) {
  pendingAt.value = null
  if (range.value === value) inspect()
  else range.value = value
}
function focusSection(el?: HTMLElement) {
  el?.focus()
  el?.scrollIntoView?.({ block: 'center' })
}
function showEvents() {
  jumpPending = !events.value || range.value !== '7d'
  change('7d')
  focusSection(jumpPending ? root.value : events.value)
}
function clearCursor() {
  pendingAt.value = null
  if (bucket.value) inspect()
}
function returnLive() { change('current') }
function ensureHistory() {
  if (range.value === 'current') change('24h')
  else if (failed.value) refresh.value++
}
function selectAt(at: string) {
  const dto = data.value
  if (!dto) return false
  const i = dto.buckets.findIndex(row => row.at === at)
  if (i < 0) return false
  range.value = dto.window
  inspect(i)
  return true
}
defineExpose({ ensureHistory, selectAt, showEvents, clearCursor, returnLive })

watch([range, refresh], async ([window], [previousRange], cleanup) => {
  let active = true
  cleanup(() => { active = false })
  if (range.value === previousRange) pendingAt.value ??= bucket.value?.at ?? null
  data.value = undefined
  emit('loaded', undefined)
  failed.value = false
  inspect()
  if (window !== '7d') jumpPending = false
  if (window === 'current') return
  try {
    const request = (v: 2 | 3) => api.request('/api/v1/system/monitor/timeline/?v=' + v + '&window=' + window)
    let dto: Timeline | undefined
    try {
      dto = readTimeline(await request(3))
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 400 &&
        ['UNSUPPORTED_VERSION', 'UNSUPPORTED_SCHEMA', 'UNSUPPORTED_SCHEMA_VERSION'].includes(error.code))) throw error
    }
    if (!active) return
    // Older servers silently project unknown versions onto v1. Validate it before retrying.
    if (!dto || (!dto.requests && dto.window === window && dto.entity_type === 'all')) dto = readTimeline(await request(2))
    if (dto.window !== window || dto.entity_type !== 'all') throw new Error()
    if (!active) return
    data.value = dto
    emit('loaded', dto)
    if (!dto.requests) metric.value = 'jobs'
    if (pendingAt.value) {
      const index = dto.buckets.findIndex(row => row.at === pendingAt.value)
      if (index >= 0) inspect(index)
      pendingAt.value = null
    }
    if (dto.window === '24h') emit('history', dto)
    await nextTick()
    if (active && jumpPending) focusSection(events.value)
  } catch {
    if (active) failed.value = true
  } finally {
    if (active) jumpPending = false
  }
}, { immediate: range.value !== 'current' })

let chart: ReturnType<typeof init> | undefined
let observer: ResizeObserver | undefined
function dispose() {
  observer?.disconnect()
  chart?.dispose()
  chart = undefined
}
function draw() {
  const el = canvas.value
  if (!el?.clientWidth || !data.value) return
  singleLane.value = el.clientWidth < 760
  if (!chart) {
    chart = init(el, undefined, { renderer: 'svg' })
    chart.getZr().on('click', e => {
      const point = [e.offsetX, e.offsetY]
      if (!chart?.containPixel({ gridIndex: 'all' }, point)) return
      const index = chart.convertFromPixel({ xAxisIndex: 0 }, e.offsetX)
      if (typeof index === 'number' && data.value?.buckets[index]) inspect(index)
    })
  }
  chart.resize({ width: el.clientWidth, height: singleLane.value ? 182 : 474 })
  chart.setOption(timelineOptions(data.value, theme.value, bucket.value?.at ?? null, singleLane.value ? tab.value : undefined, metric.value),
    { replaceMerge: ['series', 'grid', 'xAxis', 'yAxis', 'title'] })
}
watch(canvas, el => {
  dispose()
  if (!el) return
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(draw)
    observer.observe(el)
  }
  draw()
}, { flush: 'post' })
watch([theme, tab, bucket, metric], draw, { flush: 'post' })
onBeforeUnmount(dispose)
</script>

<template>
  <section ref="root" class="timeline bento-card" aria-label="任务执行与维护时间线" tabindex="-1">
    <header>
      <h2>执行与维护</h2>
      <button v-for="(label, value) in ranges" :key="value" type="button" :aria-pressed="range === value"
        @click="change(value)">{{ label }}</button>
    </header>
    <template v-if="range !== 'current'">
      <p v-if="failed" role="status">时间线读取失败 <button type="button" @click="refresh++">重试</button></p>
      <p v-else-if="!data" role="status">正在读取时间线…</p>
      <template v-else>
        <small>北京时间 · {{ bucketLabel(data.start) }} 至 {{ bucketLabel(data.end) }} · 每 {{ data.bucket_seconds / 60 }} 分钟汇总任务和来源回执</small>
        <section v-if="data.runtime.length && hostPaths" class="host" aria-label="主机资源">
          <strong>主机巡检 · {{ ranges[range] }}</strong>
          <small>主机巡检定期检查服务和资源占用。绿 · 正常 / 红 · 异常 / 灰 · 未知。采样间隔达到 10 分钟时折线断开。</small>
          <div class="band">
            <span v-for="part in data.runtime_band" :key="part.start" :data-state="part.status"
              :title="bucketLabel(part.start) + ' · ' + stateNames[part.status]"
              :style="{ width: (position(data, part.end) - position(data, part.start)) + '%' }" />
          </div>
          <div class="resource-line" v-for="(label, key) in hostMetrics" :key="key">
            <small>{{ label }} · 0–100%</small>
            <svg v-if="hostPaths[key]" role="img" :aria-label="label">
              <svg viewBox="0 0 100 100" preserveAspectRatio="none">
              <path :d="hostPaths[key].path" stroke="currentColor" stroke-width="1.6" fill="none" vector-effect="non-scaling-stroke" />
              <line v-if="bucket" :x1="position(data, bucket.at)" :x2="position(data, bucket.at)" y2="100"
                stroke="var(--pam-ink)" vector-effect="non-scaling-stroke" />
              </svg>
              <circle v-for="dot in hostPaths[key].dots" :key="dot.x" :cx="dot.x + '%'" :cy="dot.y + '%'" r="2.5" fill="currentColor" />
            </svg>
            <small v-else>连续样本不足</small>
          </div>
          <div class="extent"><span>{{ bucketLabel(data.start) }}</span><span>{{ bucketLabel(data.end) }}</span></div>
        </section>
        <small v-else>本时段无主机巡检记录</small>
        <div v-if="data.requests" class="row" role="group" aria-label="统计口径">
          <button type="button" :aria-pressed="metric === 'jobs'" @click="metric = 'jobs'">任务执行</button>
          <button type="button" :aria-pressed="metric === 'requests'" @click="metric = 'requests'">来源请求</button>
        </div>
        <small v-for="note in data.coverage_notes" :key="note">{{ note }}</small>
        <p v-if="data.truncated" role="status">已达读取上限，仅显示部分记录。</p>
        <div v-if="singleLane" class="row" role="group" aria-label="指标">
          <button v-for="lane in lanes" :key="lane" type="button" :aria-pressed="tab === lane" @click="tab = lane">{{ lane === '执行次数' && metric === 'requests' ? '请求次数' : lane }}</button>
        </div>
        <div ref="canvas" :style="{ height: singleLane ? '182px' : '474px' }" aria-hidden="true" />
        <small>{{ metric === 'requests' ? '来源请求' : data.requests ? '任务完成（虚线为重试次数）' : '任务与来源（虚线为重试次数）' }} · 绿为成功，红为失败，橙为成功与失败并存，灰为跳过，淡色为无记录。</small>
        <small>耗时实线为中位数（P50），粗虚线为 95 分位（P95）。空心圆表示样本数小于 20，断线表示无样本。</small>
        <small>紫色竖线标记维护事件。异常导航同时检查任务与来源，包括时段内恢复的失败。</small>
        <div class="row">
          <select aria-label="选择历史时段" :value="cursor ?? ''" @change="inspect(Number(($event.target as HTMLSelectElement).value))">
            <option disabled value="">选择时段</option>
            <option v-for="(row, i) in data.buckets" :key="row.at" :value="i">{{ bucketLabel(row.at) }}</option>
          </select>
          <button type="button" :disabled="previousAnomaly === undefined" @click="inspect(previousAnomaly)">上一异常时段</button>
          <button type="button" :disabled="nextAnomaly === undefined" @click="inspect(nextAnomaly)">下一异常时段</button>
          <button type="button" @click="refresh++">刷新时间线</button>
        </div>
        <div v-if="bucket" class="banner" role="status">
          <strong>历史查看 · {{ bucketLabel(bucket.at) }} 起 {{ data.bucket_seconds / 60 }} 分钟</strong>
          <button type="button" @click="returnLive">返回实时</button>
          <div v-for="{ label, row } in selectedStats" :key="label">
            <strong>{{ label }}</strong> · 成功 {{ row.succeeded }} · 失败 {{ row.failed }} · 跳过 {{ row.skipped }}
            <span v-if="label !== '来源请求'"> · 重试 {{ row.retries }} · 合并槽位 {{ row.coalesced_slots }}</span>
            <div>尝试耗时 · {{ row.n }} 个样本 {{ !row.n ? '无样本' : row.small_sample ? '样本少于 20，仅供参考' : '' }}
              <span v-if="row.n"> · 中位耗时 {{ row.p50_ms }} ms · 95分位慢耗时 {{ row.p95_ms }} ms</span></div>
          </div>
          <div v-for="s in failures" :key="s.entity">{{ s.entity }} · {{ s.recovered_in_bucket ? '时段内曾失败，随后成功' :
            s.latest_status === 'FAILED' ? '最近一次失败' : '曾失败，最近一次跳过' }}</div>
          <div v-for="point in selectedHost" :key="point.at">
            {{ bucketLabel(point.at) }} · {{ stateNames[point.status] }}
            · 内存 {{ point.memory_usage_pct == null ? '—' : point.memory_usage_pct + '%' }}
            · 磁盘 {{ point.disk_usage_pct == null ? '—' : point.disk_usage_pct + '%' }}
          </div>
          <div v-for="event in selectedEvents" :key="event.at + event.event">
            {{ bucketLabel(event.at) }} · {{ eventNames[event.event] }}
          </div>
          <small>仅下方拓扑切换到历史证据，告警仍为实时状态。</small>
        </div>
        <div ref="events" class="row events" tabindex="-1">
          <span>备份事件</span>
          <span v-if="!data.backup_events.length">本时段无记录</span>
          <button v-for="event in data.backup_events" :key="event.finished_at + event.kind" type="button"
            :aria-pressed="indexAt(data, event.finished_at) === cursor" @click="inspect(indexAt(data, event.finished_at))">
            {{ bucketLabel(event.finished_at) }} · {{ backupNames[event.kind] }} · {{ event.status === 'VERIFIED' ? '已验证' : '失败' }}
          </button>
          <span>维护事件</span>
          <span v-if="!data.annotations.length">本时段无记录</span>
          <button v-for="event in data.annotations" :key="event.at + event.event" type="button"
            @click="inspect(indexAt(data, event.at))">{{ bucketLabel(event.at) }} · {{ eventNames[event.event] }}</button>
        </div>
        <small>备份事件按实际完成时间显示，维护事件记录发布、人工维护或恢复，供对照异常发生时间；恢复记录不能证明备份验证通过。</small>
      </template>
    </template>
  </section>
</template>

<style scoped>
.timeline { padding: 16px; min-width: 0; color: var(--pam-ink); }
header, .row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
h2 { margin: 0 auto 0 0; font-size: 17px; }
.row, small { display: flex; margin-top: 10px; }
button, select { padding: 6px 10px; color: inherit; border: 1px solid var(--pam-muted); border-radius: 8px; background: var(--pam-surface); cursor: pointer; }
button:disabled { opacity: .5; cursor: default; }
button[aria-pressed=true], .banner { color: var(--pam-accent); border-color: currentColor; }
.banner { padding: 12px; margin-top: 10px; border-left: 3px solid; line-height: 1.8; }
.banner button { margin-left: 8px; }
.events { max-height: 140px; overflow: auto; }
.host { margin-top: 16px; }
.host .resource-line > svg { display: block; width: 100%; height: 64px; color: var(--pam-accent); background: var(--pam-inset); }
.band, .extent { display: flex; justify-content: space-between; margin-top: 6px; font-size: 12px; }
.band span { height: 10px; background: var(--pam-muted); }
.band [data-state="HEALTHY"] { background: var(--pam-success); }
.band [data-state="DEGRADED"] { background: var(--pam-danger); }

.host { display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:5px 14px; margin:8px 0 12px; }
.host > :not(.resource-line) {grid-column:1/-1;}
.host .resource-line > svg {height:52px;border-radius:4px;}
.host .resource-line + .resource-line > svg {color:var(--pam-success);}
.timeline .row button[aria-pressed=true],.timeline header button[aria-pressed=true] { background:var(--pam-accent-soft);box-shadow:inset 0 -2px var(--pam-accent); }

</style>
