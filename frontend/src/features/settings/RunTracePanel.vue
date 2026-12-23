<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import { api } from '../../api/client'
import { readRuns, readRunDetail, type RunDetail } from './contracts'
import { formalJobName } from './formal-task-catalog'
import { diagnosticStatus, failureExplanation, httpDescription, operationalLabel, operationalReason, spanPhase, troubleshooting, when } from './format'

const props = defineProps<{ jobs: string[]; trace?: boolean; runId?: string; enabled: boolean }>()
const tabs = ['概览', '执行追踪', '输入输出', '版本']
const tab = ref(props.trace ? 1 : 0)
const traceActivated = ref(!!props.trace)
const id = useId()
watch(tab, next => { if (next !== 0) traceActivated.value = true })
watch(() => props.trace, next => {
  if (next) {
    tab.value = 1
    traceActivated.value = true
  }
})
function navigate(event: KeyboardEvent) {
  const next = ({ ArrowRight: (tab.value + 1) % 4, ArrowLeft: (tab.value + 3) % 4,
    Home: 0, End: 3 } as Record<string, number>)[event.key]
  if (next === undefined) return
  event.preventDefault()
  tab.value = next
  document.getElementById(id + '-tab-' + next)?.focus()
}

const path = '/api/v1/system/monitor/runs/'
const job = ref('')
const range = ref('7d')
const cursor = ref('')
const page = ref<ReturnType<typeof readRuns>>()
const selected = ref('')
const detail = ref<RunDetail>()
const listError = ref(false)
const detailError = ref(false)
const refresh = ref(0)
const targetRun = computed(() => job.value === props.jobs[0] ? props.runId : undefined)
watch(() => props.jobs.join(','), () => {
  if (!props.jobs.includes(job.value)) job.value = props.jobs[0] ?? ''
}, { immediate: true })
watch([job, range, targetRun], () => { cursor.value = '' })
watch([job, range, cursor, refresh, traceActivated, targetRun, () => props.enabled], async ([key, window, after, , activated, target], previous, cleanup) => {
  let active = true
  cleanup(() => { active = false })
  if (!activated || !props.enabled || !key) {
    page.value = undefined
    selected.value = ''
    listError.value = false
    return
  }
  // Changing the target within an already loaded job only needs the detail request.
  if (target && page.value && previous?.[0] === key && previous[1] === window &&
      previous[2] === after && previous[5] !== target) {
    selected.value = target
    return
  }
  page.value = undefined
  selected.value = ''
  listError.value = false
  const params = new URLSearchParams({ job_key: key, window, limit: '20' })
  if (after) params.set('cursor', after)
  try {
    const result = readRuns(await api.request(path + '?' + params))
    if (!active) return
    if (result.runs.some(row => row.job_key !== key)) throw new Error()
    page.value = result
    selected.value = target && !after ? target : result.runs[0]?.run_id ?? ''
  } catch { if (active) listError.value = true }
}, { immediate: true })
watch(selected, async (run, _, cleanup) => {
  let active = true
  cleanup(() => { active = false })
  detail.value = undefined
  detailError.value = false
  if (!run) return
  try {
    const result = readRunDetail(await api.request(path + encodeURIComponent(run) + '/'))
    if (result.run.run_id !== run || result.run.job_key !== job.value) throw new Error()
    if (active) {
      detail.value = result
      if (page.value && !page.value.runs.some(row => row.run_id === run)) page.value.runs.unshift(result.run)
    }
  } catch { if (active) detailError.value = true }
})

type Span = RunDetail['spans'][number]
const filters = ['全部', '仅异常', '等待与重试', '慢阶段'] as const
const filter = ref<typeof filters[number]>('全部')
const comparing = ref(false)
const maxDuration = computed(() => Math.max(1, ...(page.value?.runs ?? []).map(r => r.duration_ms ?? 0)))
const abnormal = new Set(['FAILED', 'INTERRUPTED', 'PARTIAL', 'UNKNOWN'])
const waiting = new Set(['WAIT', 'RETRY'])
function matches(span: Span) {
  switch (filter.value) {
    case '仅异常': return abnormal.has(span.state)
    case '等待与重试': return waiting.has(span.state)
    case '慢阶段': return (span.duration_ms ?? 0) >= 500
    default: return true
  }
}
function shape(span: Span) {
  if (!span.started_at) return 'end-tick'
  if (!span.finished_at) return 'open-right'
  if (span.duration_ms === null) return 'unknown'
  return span.duration_ms > 0 ? 'bar' : 'point'
}
function tone(state: string) {
  if (abnormal.has(state)) return 'error'
  if (waiting.has(state)) return 'warn'
  return ['OK', 'UNCHANGED', 'PUBLISHED'].includes(state) ? 'success' : 'neutral'
}
const spanTime = (span: Span) => Date.parse((span.started_at ?? span.finished_at)!)
const timeline = computed(() => {
  const data = detail.value
  if (!data) return { cards: [], marks: [] }
  const origin = Date.parse(data.run.first_started_at ?? data.run.scheduled_slot)
  const attempts = [...data.attempts].sort((a, b) => a.number - b.number)
  const spans = [...data.spans].sort((a, b) => spanTime(a) - spanTime(b))
  const commits = data.milestones.map(m => Date.parse(m.committed_at))
  const start = Math.min(origin, ...spans.map(spanTime), ...attempts.map(a => Date.parse(a.started_at)), ...commits)
  const end = Math.max(start + 1, ...commits, ...spans.map(s => spanTime(s) + (s.duration_ms ?? 0)),
    ...spans.map(s => s.finished_at ? Date.parse(s.finished_at) : spanTime(s)),
    ...attempts.map(a => Date.parse(a.finished_at ?? a.started_at)))
  const percent = (ms: number) => ms * 100 / (end - start) + '%'
  function interval(at: number, ms = 0) {
    return { left: percent(at - start), width: percent(ms) }
  }
  const cards = attempts.map((a, index) => {
    const previous = attempts[index - 1]?.finished_at
    const gap = previous ? Date.parse(a.started_at) - Date.parse(previous) : 0
    const rows = spans.filter(s => s.attempt === a.number && matches(s)).map(s => ({
      ...s, offset: spanTime(s) - origin, shape: shape(s), tone: tone(s.state),
      style: interval(spanTime(s), s.duration_ms ?? 0),
    }))
    return { ...a, rows, wait: previous && gap > 0 ? { gap, style: interval(Date.parse(previous), gap) } : null }
  })
  return { cards, marks: commits.map(at => interval(at)) }
})
function spanExplanation(span: RunDetail['spans'][number]) {
  const parts = [span.code, span.reason].filter((code): code is string => !!code).map(operationalReason)
  if (span.http_status) parts.push(httpDescription(span.http_status))
  return [...new Set(parts)].join(' · ')
}
const selectedRun = computed(() => detail.value?.run ?? page.value?.runs.find(row => row.run_id === selected.value))
const duration = (ms: number | null) => ms === null ? '耗时未知' : ms + ' ms'
const advice = computed(() => troubleshooting(selectedRun.value?.error_category).replace('STOP_REQUESTED', '停采保护'))
const facets = computed(() => detail.value?.facets)
</script>

<template>
  <slot v-if="!enabled" />
  <div v-else class="trace">
    <div role="tablist" aria-label="任务详情" @keydown="navigate">
      <button v-for="(label, i) in tabs" :id="id + '-tab-' + i" :key="label" type="button" role="tab"
        :aria-selected="tab === i" :aria-controls="id + '-panel-' + i" :tabindex="tab === i ? 0 : -1"
        @click="tab = i">{{ label }}</button>
    </div>
    <div v-show="tab === 0" :id="id + '-panel-0'" role="tabpanel" :aria-labelledby="id + '-tab-0'" tabindex="0"><slot /></div>
    <div v-show="tab !== 0">
      <p v-if="!job">该任务暂无可追踪的采集作业。</p>
      <template v-else>
        <h3 v-if="jobs.length === 1">{{ formalJobName(job) }}</h3>
        <div class="controls">
          <select v-if="jobs.length > 1" v-model="job" aria-label="采集作业"><option v-for="key in jobs" :key="key" :value="key">{{ formalJobName(key) }}</option></select>
          <select v-model="range" aria-label="运行时间范围"><option value="24h">近 24 小时</option><option value="7d">近 7 天</option></select>
          <select v-if="page?.runs.length" v-model="selected" aria-label="运行记录">
            <option v-if="!selected" disabled value="">请选择运行记录</option>
            <option v-for="row in page.runs" :key="row.run_id" :value="row.run_id">{{ when(row.scheduled_slot, false) }} · {{ operationalLabel(row.status) }}</option>
          </select>
          <button v-if="page?.next_cursor" type="button" @click="cursor = page.next_cursor">更早记录</button>
          <button type="button" @click="cursor = ''; refresh++">刷新最新记录</button>
        </div>
        <div v-if="page?.runs.length" class="comparison">
          <button type="button" :aria-expanded="comparing" @click="comparing = !comparing">
            {{ comparing ? '收起' : '查看' }}最近运行对比
          </button>
          <div v-if="comparing">
            <button v-for="row in page.runs" :key="row.run_id" type="button" class="run-row"
              :aria-pressed="row.run_id === selected" @click="selected = row.run_id">
              <span>{{ when(row.scheduled_slot, false) }} · {{ operationalLabel(row.status) }}</span>
              <span>{{ duration(row.duration_ms) }} · 尝试 {{ row.attempt }} 次</span>
              <span class="track"><i class="bar" :style="{ width: (row.duration_ms ?? 0) * 100 / maxDuration + '%' }" /></span>
              <small v-if="row.error_category || row.error_summary">{{ failureExplanation(row.error_category, row.error_summary) }}</small>
            </button>
          </div>
        </div>
        <div v-if="listError || detailError" role="alert">
          <template v-if="detailError && selected === targetRun">目标运行未在当前列表中找到或详情无法核实。</template>
          {{ listError ? '运行列表读取失败，请刷新重试。' : '运行详情读取失败，请刷新重试。' }}
          <details v-if="detailError && selected === targetRun && !page?.runs.some(row => row.run_id === selected)">
            <summary>技术详情</summary>目标运行未在当前列表中找到 · {{ runId }}
          </details>
        </div>
        <div v-else-if="page && !selected && targetRun" role="status">
          目标运行未在当前列表中找到 · 可切换时间范围或查看更早记录。
          <details><summary>技术详情</summary>目标运行未在当前列表中找到 · {{ runId }}</details>
        </div>
        <p v-else-if="page && !selected" role="status">该时段没有运行记录。</p>
        <p v-else-if="!detail" role="status">正在读取运行记录…</p>
        <p v-else-if="!detail.complete" role="status">{{ detail.truncated ? '证据已截断' : '追踪证据不完整' }}，仅展示已记录的时间点。</p>
        <p v-if="detail?.diagnostic_status">{{ diagnosticStatus(detail.diagnostic_status) }}</p>
        <template v-if="selectedRun">
          <p v-if="selectedRun.error_category || selectedRun.error_summary" class="cause">
            {{ failureExplanation(selectedRun.error_category, selectedRun.error_summary) }}
          </p>
          <p v-if="selectedRun.status === 'FAILED'">{{ advice }}</p>
          <details :key="selectedRun.run_id">
            <summary>技术详情</summary>
            <p>{{ selectedRun.job_key }} · {{ selectedRun.run_id }} · {{ selectedRun.error_category }}</p>
            <p v-if="detail">{{ detail.facets.inputs.lane }} · {{ detail.diagnostic_status }}</p>
            <p v-for="attempt in detail?.attempts" :key="attempt.number">第 {{ attempt.number }} 次 · {{ attempt.status }} {{ attempt.error_category }}</p>
            <p v-for="(span, index) in detail?.spans" :key="index">{{ span.attempt }} · {{ span.phase }} · {{ span.state }} {{ span.code }} {{ span.reason }} {{ span.item }}</p>
          </details>
        </template>
      </template>
      <div v-show="tab === 1" :id="id + '-panel-1'" role="tabpanel" :aria-labelledby="id + '-tab-1'" tabindex="0">
        <template v-if="detail">
          <h3>{{ operationalLabel(detail.run.status) }} · {{ duration(detail.run.duration_ms) }}</h3>
          <p>{{ detail.run.first_started_at ? '相对首次启动时间' : '相对计划时间' }} · {{ when(detail.run.first_started_at ?? detail.run.scheduled_slot) }}</p>
          <div class="filters" role="group" aria-label="阶段筛选">
            <button v-for="label in filters" :key="label" type="button" :aria-pressed="filter === label"
              @click="filter = label">{{ label }}</button>
          </div>
          <small v-if="filter === '慢阶段'">耗时至少 500 ms</small>
          <div v-if="timeline.marks.length" class="commits">
            <small>批次提交时间</small>
            <div class="track" aria-hidden="true">
              <i v-for="(mark, i) in timeline.marks" :key="i" class="milestone" :style="mark" />
            </div>
          </div>
          <template v-for="card in timeline.cards" :key="card.number">
            <div v-if="card.wait" class="retry-gap">
              重试等待 · {{ duration(card.wait.gap) }}
              <div class="track" aria-hidden="true"><i :style="card.wait.style" /></div>
            </div>
            <article>
              <strong>第 {{ card.number }} 次尝试 · {{ operationalLabel(card.status) }}</strong>
              <p v-if="card.error_category" class="cause">{{ operationalReason(card.error_category) }}</p>
              <p>{{ when(card.started_at, false) }} · {{ duration(card.duration_ms) }}</p>
              <small v-if="!card.rows.length">没有符合条件的阶段记录</small>
              <div v-for="(span, n) in card.rows" :key="n" class="phase">
                {{ spanPhase(span.phase) }} · {{ operationalLabel(span.state) }} · {{ span.offset >= 0 ? '+' : '' }}{{ span.offset }} ms
                <small v-if="span.code || span.reason || span.http_status">{{ spanExplanation(span) }}</small>
                <small>{{ span.shape === 'open-right' ? '无结束记录' : span.shape === 'end-tick' ? '仅结束点' : duration(span.duration_ms) }}</small>
                <div class="track" aria-hidden="true">
                  <i v-if="span.shape !== 'unknown'" :class="[span.shape, span.tone]" :style="span.style" />
                </div>
              </div>
            </article>
          </template>
          <p v-if="!timeline.cards.length">暂无尝试记录。</p>
          <details v-if="detail.milestones.length"><summary>运行级批次提交 · {{ detail.milestones.length }}</summary>
            <p v-for="(m, i) in detail.milestones" :key="i">{{ when(m.committed_at) }}</p>
          </details>
        </template>
      </div>
      <div v-show="tab === 2" :id="id + '-panel-2'" role="tabpanel" :aria-labelledby="id + '-tab-2'" tabindex="0">
        <template v-if="facets">
          <h3>排期与执行</h3><p>{{ when(facets.schedule.scheduled_slot) }} · 合并 {{ facets.schedule.coalesced_slots }} 个时段</p>
          <p>{{ operationalLabel(facets.execution.status) }} · 尝试 {{ facets.execution.attempt_count }} 次 · 失败 {{ facets.quality.failed_attempts }} 次</p>
          <h3>输入</h3><p>{{ formalJobName(job) }} · 来源截至 {{ when(facets.inputs.latest_source_as_of) }}</p>
          <h3>输出</h3><p>提交 {{ facets.outputs.batch_count }} 批 · 最近成功数据日 {{ facets.outputs.last_success_data_date ?? '未提供' }}</p>
        </template>
      </div>
      <div v-show="tab === 3" :id="id + '-panel-3'" role="tabpanel" :aria-labelledby="id + '-tab-3'" tabindex="0">
        <template v-if="facets && detail">
          <h3>本次配置 v{{ facets.version.config_version }}</h3>
          <p>围栏代次 {{ detail.run.fencing_generation }}</p>
          <p v-if="facets.version.previous_config_version === null">没有更早的成功运行可供比较。</p>
          <p v-else>上次成功配置 v{{ facets.version.previous_config_version }} · 版本绑定{{ facets.version.bindings_changed ? '已变化' : '未变化' }}</p>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cause { color: var(--pam-danger); font-weight: 600; }
.trace { min-width: 0; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
[role=tablist] { position: sticky; top: 0; z-index: 1; display: grid; grid-template-columns: repeat(4, 1fr); background: var(--pam-surface); }
[role=tab] { min-height: 44px; padding: 0; font-size: 14px; color: inherit; background: transparent; border: 0; }
[role=tab][aria-selected=true] { color: var(--pam-link); font-weight: 700; box-shadow: inset 0 -3px currentColor; }
.controls { display: flex; gap: 8px; flex-wrap: wrap; margin: 14px 0; }
.controls > * { max-width: 100%; min-width: 0; min-height: 40px; }
article { margin: 12px 0; border: 1px solid var(--pam-border); border-radius: 12px; padding: 12px; }
summary { cursor: pointer; padding: 8px 0; }
.phase { font-size: 13px; margin: 8px 0; }
small { display: block; }
.filters { display: flex; flex-wrap: wrap; gap: 6px; }
.filters button, .comparison button {
  min-height: 36px; padding: 6px 10px; border-radius: 16px; color: inherit;
  border: 1px solid var(--pam-border); background: var(--pam-surface); cursor: pointer;
}
.trace button[aria-pressed=true] { color: var(--pam-link); background: var(--pam-accent-soft); border-color: currentColor; }
.comparison .run-row { display: grid; grid-template-columns: 1fr auto; width: 100%; gap: 6px; text-align: left; margin-top: 5px; border-radius: 6px; }
.run-row :is(small, .track) { grid-column: 1 / -1; }
.commits, .retry-gap { padding: 0 13px; margin-top: 12px; }
.track { position: relative; height: 10px; margin: 6px 4px; background: var(--pam-border-soft); border-radius: 4px; color: var(--pam-link); }
.track i { position: absolute; top: 0; height: 100%; }
.track .error { color: var(--pam-danger); }
.track .warn, .retry-gap { color: var(--pam-warning); }
.track .success { color: var(--pam-success); }
.track .neutral { color: var(--pam-muted); }
.bar, .point { background: currentColor; border-radius: 2px; }
.phase .bar { min-width: 2px; }
.track .point { min-width: 8px; height: 8px; transform: translate(-50%, 1px) rotate(45deg); }
.open-right { min-width: 8px; border: 2px solid currentColor; border-right: 0; transform: translateX(-2px); }
.end-tick, .milestone { border-left: 2px solid currentColor; transform: translateX(-1px); }
.retry-gap i { border-top: 2px dashed var(--pam-warning); margin-top: 4px; }
@media (max-width: 640px) { .comparison { display: none; } }
@media (max-width: 440px) { .controls { display: grid; grid-template-columns: minmax(0, 1fr); } }
</style>
