<script setup lang="ts">
import { computed, ref } from 'vue'
import { problemGuidance, problemReason, problemGroups, type MonitorProblem as Problem } from './problem-first'
import MonitorProblem from './MonitorProblem.vue'
import { errorSummary, when } from './format'

const props = defineProps<{
  inspectionDay?: string | null
  inspectedAt?: string | null
  schedulerLabel: string
  schedulerGeneration?: number | null
  databaseLabel: string
  problems: Problem[]
  unavailable: boolean
  initialLoading?: boolean
  busy: boolean
  problemNote: string
  summary: string
  staleMessage?: string
  staleTitle?: string
  formal?: boolean
  topology?: boolean
  traceLanes?: ReadonlyMap<string, string>
}>()
const emit = defineEmits<{ recheck: []; selectEntity: [problem: Problem]; trace: [problem: Problem] }>()
function locate(problem: Problem) {
  issueDrawer.value?.close()
  emit('selectEntity', problem)
}

const categories = computed(() => problemGroups(props.problems))
const severity = { 运行异常: '高', 采集异常: '高', 无法判断: '中', 资料待补: '低' } as const
function rankProblem(a: Problem, b: Problem) {
  const rank = (row: Problem) => ['STOP_REQUESTED', 'STOP_REQUIRED'].includes(row.reason ?? '') ? 0
    : ['LOW_DISK_SPACE', 'FORMAL_POSTGRES_DOWN', 'FORMAL_TLS_EXPIRED'].includes(row.reason ?? '') ? 1
      : row.kind === '运行异常' ? 2 : row.kind === '采集异常' ? 3 : row.kind === '无法判断' ? 4 : 5
  return rank(a) - rank(b)
}
const ordered = computed(() => categories.value.flatMap(group => group.rows).sort(rankProblem))
const priority = computed(() => ordered.value.slice(0, 3))
const verdict = computed(() => {
  const first = priority.value[0]
  if (!first) return ''
  if (first.reason === 'STOP_REQUESTED') return '系统已请求停采，请先联系维护者'
  if (first.reason === 'STOP_REQUIRED') return '需要停采保护，请先联系维护者'
  return { 运行异常: '部分服务或任务异常，请优先处理', 采集异常: '部分数据未能更新，请核对采集结果',
    无法判断: '部分状态无法确认，请先复查', 资料待补: '部分资料待核对' }[first.kind]
})
const urgency = { 高: '优先处理', 中: '尽快核实', 低: '稍后核对' }
function priorityAction(row: Problem) {
  if (row.service || row.reason?.startsWith('WORKER_') || row.root.startsWith('runtime:') || row.root.startsWith('backup:')
    || row.reason === 'STOP_REQUESTED' || row.reason === 'STOP_REQUIRED') return problemGuidance(row).next
  if (row.root === 'scheduler') return '查看最近心跳时间，请维护者核对调度服务。'
  if (row.root === 'database') return '查看数据库服务和结构检查结果，请维护者核对。'
  if (row.root === 'collection-coverage') return '在采集任务中筛选“待接入”，查看缺少记录的任务。'
  if (row.id.startsWith('job:')) return '查看任务的最近检查时间和失败明细。'
  if (row.failure?.retry) return row.failure.retry
  if (row.kind === '采集异常') return '查看任务的失败明细和下一检查时间。'
  if (row.root.startsWith('read:')) return '重新读取，持续失败时联系维护者。'
  if (row.root.startsWith('account:')) return '到对应资产页核对已保存的份额、成本和日期。'
  return '展开问题详情，将检查时间和技术依据交给维护者核对。'
}
const keyword = ref('')
const level = ref('')
const kind = ref('')
const related = ref<Set<string> | null>(null)
function showRelated(ids: string[]) {
  clearFilters()
  related.value = new Set(ids)
  issueDrawer.value?.showModal()
}
defineExpose({ showRelated })
function clearFilters() {
  related.value = null
  keyword.value = level.value = kind.value = ''
}
const groups = computed(() => {
  const query = keyword.value.trim().toLowerCase()
  return problemGroups(props.problems.filter(row =>
    (!related.value || related.value.has(row.id)) &&
    (!level.value || severity[row.kind] === level.value) && (!kind.value || row.kind === kind.value)
    && (!query || [row.title, row.kind, row.source, row.reason, row.impact, problemReason(row), errorSummary(row.errorSummary),
      ...(row.failure?.groups.flatMap(group => [group.label, ...group.codes]) ?? [])]
      .some(text => text?.toLowerCase().includes(query)))))
})
const issueDrawer = ref<HTMLDialogElement | null>(null)
const codeLimit = 8
const expandedCodes = ref(new Set<string>())
const groupKey = (id: string, reason: string | null) => JSON.stringify([id, reason])
function toggleCodes(key: string) {
  if (!expandedCodes.value.delete(key)) expandedCodes.value.add(key)
}
function dismissIssueBackdrop(event: MouseEvent) {
  const drawer = issueDrawer.value
  if (!drawer) return
  const { left, right, top, bottom } = drawer.getBoundingClientRect()
  if (event.clientX < left || event.clientX >= right || event.clientY < top || event.clientY >= bottom) drawer.close()
}
</script>

<template>
  <h1 class="monitor-sr">系统监控</h1>
  <div v-if="!formal" class="monitor-dateline">
    <span>检查日 <time>{{ inspectionDay ?? '—' }}</time></span>
    <small v-if="staleMessage" role="status" data-snapshot-stale :title="staleTitle">{{ staleMessage }}</small>
  </div>
  <section :id="formal ? 'sec-overview' : undefined" class="monitor-summary bento-card" data-monitor-summary aria-labelledby="monitor-overview-title">
    <h2 id="monitor-overview-title">运行概况与需处理事项</h2>
    <div class="monitor-stats" :class="{ 'monitor-readings': formal }">
      <div v-if="formal" class="monitor-checked">
        <span>检查日 <time :datetime="inspectionDay ?? undefined">{{ inspectionDay ?? '—' }}</time></span>
        <strong><time v-if="inspectedAt" :datetime="inspectedAt" :title="when(inspectedAt)">{{ when(inspectedAt).slice(11, 19) }}</time><template v-else>—</template></strong>
      </div>
      <div>
        <span>调度与租约</span>
        <strong :title="schedulerGeneration != null ? `第 ${schedulerGeneration} 代` : undefined">{{ schedulerLabel }}</strong>
      </div>
      <div><span>数据库</span><strong>{{ databaseLabel }}</strong></div>
      <div>
        <span id="issue-count-label">需处理事项</span>
        <button class="issue-count" :class="{ 'issue-alert': problems.length > 0 }" type="button" data-open-problems aria-haspopup="dialog"
          aria-controls="monitor-problems" aria-labelledby="issue-count-label issue-count-value"
          @click="clearFilters(); issueDrawer?.showModal()">
          <strong id="issue-count-value">{{ unavailable ? (problems.length ? '已知 ' + problems.length + ' 项' : '待核验') : problems.length + ' 项' }}</strong>
        </button>
      </div>
      <div v-if="!formal"><span>最近检查（北京）</span><strong>{{ inspectedAt ? when(inspectedAt).slice(11,19) : '—' }}</strong></div>
      <button v-else class="monitor-recheck" type="button" :disabled="busy"
        @click="$emit('recheck')">{{ busy ? '正在复查' : '复查' }}</button>
    </div>
    <small v-if="formal && staleMessage" class="monitor-stale" role="status" data-snapshot-stale
      :title="staleTitle">{{ staleMessage }}</small>
    <div class="issue-summary">
      <span>{{ summary }}</span>
      <strong v-if="verdict">{{ verdict }}</strong>
      <button v-if="problems.length" type="button" class="view-all" aria-haspopup="dialog" aria-controls="monitor-problems"
        @click="clearFilters(); issueDrawer?.showModal()">查看全部 {{ problems.length }} 项</button>
    </div>
    <slot name="navigation" />
    <div v-if="priority.length" class="priorities" aria-label="优先关注">
      <article v-for="row in priority" :key="row.id" :data-priority="severity[row.kind]">
        <h3><span>{{ urgency[severity[row.kind]] }}</span>{{ row.title }}</h3>
        <dl>
          <dt>原因</dt><dd>{{ problemReason(row) }}</dd>
          <dt>影响</dt><dd>{{ row.impact }}</dd>
          <dt>建议</dt><dd>{{ priorityAction(row) }}</dd>
        </dl>
        <div v-if="topology || traceLanes?.has(row.id)" class="priority-actions" data-priority-actions>
          <button v-if="topology" type="button" @click="emit('selectEntity', row)">定位血缘</button>
          <button v-if="traceLanes?.has(row.id)" type="button" aria-haspopup="dialog" @click="emit('trace', row)">执行追踪</button>
        </div>
      </article>
    </div>
    <p v-if="initialLoading" role="status" class="read-notice">正在读取资料…</p>
    <slot />
    <dialog ref="issueDrawer" class="monitor-issues" id="monitor-problems" data-current-problems
      aria-label="当前运行问题" @close="clearFilters" @click.self="dismissIssueBackdrop">
      <header class="issue-heading">
        <h2>需处理事项 <small v-if="topology">共 {{ problems.length }} 项</small></h2>
        <button class="drawer-close" type="button" aria-label="关闭异常详情" autofocus @click="issueDrawer?.close()">关闭</button>
      </header>
      <div class="issue-body">
        <p class="read-note" data-monitor-day>{{ problemNote }}</p>
        <div v-if="problems.length" class="issue-filters">
          <button v-if="related" type="button" @click="clearFilters">仅关联问题 · 清除筛选</button>
          <input v-model="keyword" type="search" aria-label="搜索问题" placeholder="搜索问题、来源或代码">
          <div role="group" aria-label="严重度">
            <button v-for="value in ['', '高', '中', '低']" :key="value" type="button" :aria-pressed="level === value"
              @click="level = value">{{ value || '全部严重度' }}</button>
          </div>
          <div role="group" aria-label="问题类别">
            <button type="button" :aria-pressed="!kind" @click="kind = ''">全部类别</button>
            <button v-for="item in categories" :key="item.kind" type="button" :aria-pressed="kind === item.kind"
              @click="kind = item.kind">{{ item.kind }}</button>
          </div>
          <p v-if="!groups.length" role="status" class="read-empty">没有匹配的问题。<button type="button" @click="clearFilters">清除筛选</button></p>
        </div>
        <p v-if="!problems.length && !initialLoading" class="read-empty">{{ unavailable ? '尚未取得完整监控资料，请重新读取。' : '当前没有需要关注的问题。' }}</p>
        <div v-for="category in groups" :key="category.kind" class="monitor-category">
          <h3>{{ category.kind }} <span>{{ category.count }} 项</span></h3>
          <MonitorProblem v-for="problem in category.rows" :key="problem.id" :problem="problem" :formal="formal">
            <template #failure-details>
              <button v-if="topology" type="button" @click="locate(problem)">在拓扑中查看</button>
              <button v-if="traceLanes?.has(problem.id)" type="button" aria-haspopup="dialog"
                @click="issueDrawer?.close(); emit('trace', problem)">执行追踪</button>
              <p v-if="problem.errorSummary" class="problem-error-summary"><strong>错误摘要</strong> {{ errorSummary(problem.errorSummary) }}</p>
              <section v-if="problem.failure?.groups.length" class="problem-failures" aria-label="待处理明细">
                <h4>待处理明细</h4>
                <ul>
                  <li v-for="group in problem.failure.groups" :key="groupKey(problem.id, group.reason)">
                    <strong>{{ group.label }} · {{ group.codes.length }} 项</strong>
                    <p>受影响代码 <template v-for="(code, index) in (expandedCodes.has(groupKey(problem.id, group.reason)) ? group.codes : group.codes.slice(0, codeLimit))" :key="code">
                      {{ index ? '、' : '' }}<span>{{ code }}<template v-if="group.details.get(code)">（{{ group.details.get(code) }}）</template></span>
                    </template></p>
                    <button v-if="group.codes.length > codeLimit" type="button"
                      :aria-expanded="expandedCodes.has(groupKey(problem.id, group.reason))"
                      @click="toggleCodes(groupKey(problem.id, group.reason))">
                      {{ expandedCodes.has(groupKey(problem.id, group.reason)) ? '收起代码' : `展开全部 ${group.codes.length} 个代码` }}
                    </button>
                    <p>{{ group.impact }}{{ group.retry }}</p>
                  </li>
                </ul>
              </section>
            </template>
            <slot name="problem-evidence" :problem="problem" />
          </MonitorProblem>
        </div>
        <button v-if="unavailable || problems.length" type="button" data-monitor-refresh :disabled="busy"
          @click="$emit('recheck')">{{ busy ? '正在读取' : '重新读取' }}</button>
      </div>
    </dialog>
  </section>
</template>

<style scoped>
.issue-summary { display: flex; align-items: center; gap: 4px 12px; flex-wrap: wrap; margin: 10px 0 0; font-size: 13px; color: var(--pam-muted); }
.issue-summary strong { color: var(--pam-ink); }
.view-all { margin-left: auto; padding: 7px 13px; background: var(--pam-accent-soft); border: 1px solid var(--pam-accent-border); color: var(--pam-link); }
.priorities { margin-top: 10px; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 10px; }
.priorities article { --tone: var(--pam-link); min-width: 0; overflow-wrap: anywhere; border: 1px solid var(--pam-border-soft); border-left: 3px solid var(--tone); border-radius: var(--pam-control-radius); background: var(--pam-glass-inset); padding: 12px; }
.priorities [data-priority="高"] { --tone: var(--pam-danger); }
.priorities [data-priority="中"] { --tone: var(--pam-warning); }
.priorities h3 { margin: 0 0 6px; font-size: 14px; }
.priorities h3 span { color: var(--tone); font-size: 12px; margin-right: 8px; }
.priorities dl { display: grid; grid-template-columns: auto 1fr; gap: 4px 10px; font-size: 13px; line-height: 1.55; margin: 0; }
.priorities dt { color: var(--pam-muted); }
.priorities dd { margin: 0; }
.priority-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.priority-actions button { min-height: 44px; padding: 6px 12px; color: var(--pam-link); background: var(--pam-accent-soft); border: 1px solid var(--pam-accent-border); }
@media(max-width: 480px) {
  .monitor-summary .issue-summary { display: grid; gap: 4px; grid-template-columns: 1fr auto; }
  .issue-summary .view-all { grid-area: 1 / 2 / 3; min-height: 42px; }
  .priorities { gap: 6px; margin-top: 6px; }
  .priorities article { padding: 6px 8px; }
  .priorities h3 { margin-bottom: 2px; }
  .priorities dl { gap: 2px 6px; font-size: 12px; line-height: 1.4; }
  .issue-filters input { min-width: 0; }
}
.issue-filters, .issue-filters div { display: flex; flex-wrap: wrap; gap: 6px; }
.issue-filters input, .issue-filters div { width: 100%; }
.issue-filters button { padding: 5px 10px; font-size: 13px; }
.issue-filters button[aria-pressed=true] { background: var(--pam-accent-soft); color: var(--pam-link); border-color: var(--pam-accent-border); }
.monitor-sr { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); margin:-1px; }
.monitor-summary { padding: clamp(12px, 2vw, 20px); }
.monitor-summary button { border-radius: var(--pam-pill-radius); }
.monitor-dateline { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:6px 12px; padding:0 2px; color:var(--pam-muted); font-size:12px; }
.monitor-dateline span { display:flex; align-items:center; gap:8px; }
.monitor-dateline small { font-size:11px; }
.monitor-dateline time { font:14px/1.55 var(--pam-numeric-font); font-variant-numeric: tabular-nums; color:var(--pam-ink); }
.monitor-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); }
.monitor-stats:not(.monitor-readings) { gap: 8px; }
.monitor-stats:not(.monitor-readings) > div { min-width: 0; padding: 8px 10px; border: 1px solid var(--pam-border-soft); border-radius: var(--pam-control-radius); background: var(--pam-glass-inset); box-shadow: var(--pam-glass-rim); }
.monitor-readings {
  grid-template-columns: minmax(0, 1.3fr) repeat(3, minmax(0, 1fr)) auto;
  align-items: start;
  padding: 14px 16px;
  gap: 10px 0;
  border-radius: var(--pam-control-radius);
  background: var(--pam-glass-inset);
  border: 1px solid var(--pam-border-soft);
  box-shadow: var(--pam-glass-rim);
}
.monitor-readings > div { display: grid; grid-template-rows: auto auto; min-width: 0; padding-inline: clamp(8px, 1.6vw, 20px); }
.monitor-readings > div:first-child { padding-left: 0; }
.monitor-readings > div + div { border-left: 1px solid var(--pam-border-soft); }
.monitor-readings time { font-family: var(--pam-numeric-font); font-variant-numeric: tabular-nums; }
.monitor-readings .monitor-checked > span { white-space: normal; }
.monitor-stale { display: block; margin-top: 8px; color: var(--pam-muted); }
.monitor-stats span { display:block; font-size:12px; color:var(--pam-muted); }
.monitor-stats strong { display:block; margin-top:3px; font-size:15px; line-height:1.55; color:var(--pam-ink); font-weight:650; font-variant-numeric: tabular-nums; }
.monitor-stats .issue-count { display:block; margin-top:3px; padding:2px 10px; min-height:30px; border: 1px solid var(--pam-accent-border); background:var(--pam-accent-soft); border-radius:var(--pam-pill-radius); text-align: left; }
.monitor-stats .issue-count strong { margin-top:0; color:var(--pam-link); }
.monitor-readings .issue-count { justify-self: start; }
.monitor-stats .issue-alert { border-color: var(--pam-warning-border); background: var(--pam-warning-soft); }
.monitor-stats .issue-alert strong { color: var(--pam-warning); }
.monitor-recheck {
  align-self: center;
  min-height: 36px;
  padding: 5px 14px;
  border-color: var(--pam-accent-border);
  background: var(--pam-glass);
  color: var(--pam-link);
  white-space: nowrap;
}
.monitor-recheck:hover:not(:disabled) { background: var(--pam-accent-soft); }
.issue-count:hover strong { text-decoration:underline; text-decoration-color: currentColor; }
.monitor-issues { overflow-wrap:anywhere; position:fixed; inset:0 0 0 auto; box-sizing:border-box; width:min(100%, 580px); max-width:none; height:100dvh; max-height:none; margin:0; padding:24px; overflow:auto; overscroll-behavior:contain; border:0; border-left:1px solid var(--pam-border); border-start-start-radius:var(--pam-radius); border-end-start-radius:var(--pam-radius); background:var(--pam-surface-solid, var(--pam-surface)); color:var(--pam-ink); box-shadow:var(--pam-dialog-shadow); }
.issue-heading { display:flex; align-items:center; justify-content:space-between; gap:12px 24px; padding-bottom:12px; border-bottom:1px solid var(--pam-border-soft); }
.issue-heading h2 { margin:0; font-size:20px; }
.issue-heading .drawer-close { flex-shrink:0; min-width:48px; min-height:36px; padding:4px 8px; font-size:14px; }
.monitor-category { margin:16px 0; }
.monitor-category > h3 { margin:0; padding:6px 10px; background:var(--pam-glass-inset); border-radius:var(--pam-control-radius); font-size:13px; }
.monitor-category > h3 span { font-size:12px; color:var(--pam-muted); font-weight:400; margin-left:8px; }
.monitor-category :deep(.monitor-problem) { margin-top: 0; padding-inline: 0; border-top: 1px solid var(--pam-border-soft); }
.monitor-category :deep(.monitor-problem > summary:focus-visible) { outline-offset: -2px; }
.problem-error-summary { margin:12px 0 0; }
.problem-failures { margin-top:16px; border-top:1px solid var(--pam-border-soft); padding-top:12px; }
.problem-failures h4 { margin:0; font-size:13px; }
.problem-failures ul { margin:0; padding:0; list-style:none; }
.problem-failures li { margin-top:8px; padding:8px 10px; border:1px solid var(--pam-border-soft); border-radius:var(--pam-control-radius); background:var(--pam-surface); }
.problem-failures p { margin:4px 0; }
.problem-failures button { min-height:28px; padding:2px 8px; font-size:12px; }
#monitor-overview-title { margin:0 0 8px; font-size:var(--pam-panel-size); font-weight:600; }
@media(max-width: 800px) {
  .monitor-readings { grid-template-columns: repeat(2, minmax(0, 1fr)); padding: 12px; }
  .monitor-readings > div:nth-child(3) { border-left: 0; padding-left: 0; }
  .monitor-recheck { grid-column: 1 / -1; justify-self: stretch; }
}
@media(max-width: 650px) {
  .monitor-summary .priorities article { padding: 5px 8px; }
  .monitor-summary .priorities dl { font-size: 12px; line-height: 1.4; gap: 2px 6px; }
  .monitor-stats:not(.monitor-readings) { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .monitor-stats:not(.monitor-readings) > div {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 2px 4px;
    padding: 4px 6px;
  }
  .monitor-stats:not(.monitor-readings) :is(strong, .issue-count) { margin: 0; }
  .monitor-stats strong { font-size: var(--pam-kpi-size); }
  .monitor-summary > .monitor-stale { margin-bottom: 0; }
  .monitor-issues { --dialog-space: 16px; }
}

.monitor-issues[open] {
  display: flex;
  flex-direction: column;
  height: var(--pam-vvh, 100dvh);
  padding: calc(var(--dialog-space, 24px) + var(--pam-safe-top)) calc(var(--dialog-space, 24px) + var(--pam-safe-right))
    calc(var(--dialog-space, 24px) + var(--pam-safe-bottom)) calc(var(--dialog-space, 24px) + var(--pam-safe-left));
  overflow: hidden;
}
.issue-heading { position: sticky; top: 0; flex: none; background: var(--pam-surface); }
.issue-body { min-width: 0; min-height: 0; overflow-y: auto; overscroll-behavior: contain; }
@media (pointer: coarse) {
  .issue-heading button, .problem-failures button, .issue-count, .monitor-recheck { min-width: 44px; min-height: 44px; }
}

@media(min-width:961px) {
  .monitor-readings ~ .priorities { grid-template-columns: minmax(0,1fr); gap: 5px; }
  .monitor-readings ~ .priorities article { display:grid;grid-template-columns: minmax(135px,20%) 1fr minmax(110px,18%);align-items:center;gap:12px;padding:8px 12px; }
  .priorities h3, .priority-actions { margin:0; }
  .priority-actions { justify-content:end; }
  .priority-actions button { min-height:32px; padding:4px 8px; }
  .priorities dl { font-size:12px;gap:2px 8px; }
}
</style>
