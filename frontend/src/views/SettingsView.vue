<script setup lang="ts">
import { computed, ref } from 'vue'
import { api } from '../api/client'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { useDisplaySnapshotReader } from '../features/read/display-snapshot'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import { readEnvelope } from '../features/read/contracts'
import { currentData } from '../features/risk/contracts'
import { healthData, settingsData, readSystem } from '../features/settings/contracts'
import { monitorProblems, monitorLanes, problemGroups } from '../features/settings/problem-first'
import { todayProblems } from '../features/settings/today'
import type { MonitorProblem as Problem } from '../features/settings/problem-first'
import ProblemEvidence from '../features/settings/ProblemEvidence.vue'
import MonitorProblem from '../features/settings/MonitorProblem.vue'
import CollectionTasks from '../features/settings/CollectionTasks.vue'
import CalendarStatus from '../features/settings/CalendarStatus.vue'
import type { CalendarMonitorState } from '../features/settings/calendar'
import { when } from '../features/settings/format'
import BackupStatus from '../features/settings/BackupStatus.vue'
const props = defineProps<{ transport?: ReadTransport }>()
const client = props.transport ?? api
const display = useDisplaySnapshotReader(client)
const health = useResource(() => display.read('/api/v1/system/health/', raw => readSystem(raw, healthData)), { key: 'monitor:health', transport: client, freshForMs: 0 })
const settings = useResource(() => display.read('/api/v1/system/settings/', raw => readSystem(raw, settingsData)), { key: 'monitor:settings', transport: client, freshForMs: 0 })
const risk = useResource(() => display.read('/api/v1/risk/', raw => readEnvelope(raw, 'risk-goal-read-v1', currentData)), { key: 'monitor:risk', transport: client, freshForMs: 0 })
const stale = computed(() => ['/api/v1/system/health/', '/api/v1/system/settings/', '/api/v1/risk/'].some(path => display.metadata.has(path) && !display.current(path)))
const h = computed(() => health.value.value), s = computed(() => settings.value.value)
const healthCurrent = computed(() => !health.error.value && display.current('/api/v1/system/health/'))
const currentHealth = computed(() => healthCurrent.value ? h.value : null)
const calendarStatus = ref<InstanceType<typeof CalendarStatus> | null>(null)
const calendarState = ref<CalendarMonitorState>({ status: 'UNKNOWN', reason: 'CALENDAR_STATUS_UNAVAILABLE', checkedAt: null })
const current = computed(() => monitorProblems({ health: health.error.value || !display.current('/api/v1/system/health/') ? null : h.value,
  settings: settings.error.value || !display.current('/api/v1/system/settings/') ? null : s.value,
  risk: risk.error.value || !display.current('/api/v1/risk/') ? null : risk.value.value?.data,
  receivedAt: health.receivedAt.value, riskCheckedAt: risk.value.value?.calculated_at ?? null }))
const calendarProblem = computed<Problem | null>(() => {
  const state = calendarState.value
  if (state.reason === 'CALENDAR_STATUS_UNAVAILABLE' && !state.checkedAt && !h.value) return null
  if (!state.currentUnknown?.length && ['ACTIVE', 'DISABLED', 'PARTIAL'].includes(state.status)) return null
  if (current.value.problems.some(row => row.root === 'calendar' && row.reason === state.reason)) return null
  return { id: 'calendar-update', root: 'calendar', kind: state.status === 'DEGRADED' ? '采集异常' : state.currentUnknown?.length ? '资料待补' : '无法判断',
    title: '交易日历需核对', source: '官方开放日历', impact: state.currentUnknown?.length ? `${state.currentUnknown.join('、')}当前开放日缺少完整依据，相关定投日期暂无法确认。` : '官方日历的当前更新状态无法核实。',
    reason: state.reason, checkedAt: state.checkedAt, businessDate: null, nextCheck: null, lastSuccess: null, technical: [state.reason] }
})
const readFailures = computed(() => ([{ key: 'health', title: '健康资料读取失败', resource: health },
  { key: 'settings', title: '监控设置读取失败', resource: settings }, { key: 'risk', title: '估值与规则依据读取失败', resource: risk }]).filter(row => row.resource.error.value).map(row => ({
    id: `read:${row.key}`, root: `read:${row.key}`, kind: '无法判断' as const, title: row.title,
    source: '监控读取', impact: '本次读取未成功，上次记录仅作历史依据，不能代表当前正常。', reason: null,
    checkedAt: null, businessDate: null, nextCheck: null, lastSuccess: row.resource.receivedAt.value, technical: [row.key],
  })))
const stopLabel = computed(() => h.value?.runtime_observation?.stop_requested
  ? '已发现保护性停止，需核实恢复情况' : '已达到保护性停止条件，需核实执行情况')
const stopProblem = computed<Problem | null>(() => !healthCurrent.value && (h.value?.runtime_observation?.stop_requested === true || h.value?.runtime_observation?.status === 'STOP_REQUIRED') ? {
  id: 'display-stop', root: 'display-stop', kind: '运行异常', title: stopLabel.value,
  source: '独立巡检', impact: '网页或采集任务可能受保护机制限制；后台展示更新不会撤销停止标记。',
  reason: h.value?.runtime_observation?.stop_requested ? 'STOP_REQUESTED' : 'STOP_REQUIRED', checkedAt: display.metadata.get('/api/v1/system/health/')?.safety_checked_at ?? health.receivedAt.value,
  businessDate: null, nextCheck: null, lastSuccess: null, technical: [h.value?.runtime_observation?.stop_requested ? 'STOP_REQUESTED' : 'STOP_REQUIRED'],
} : null)
const problems = computed(() => todayProblems([...current.value.problems.filter(row => !(health.error.value && row.id === 'runtime-observation')),
  ...(stopProblem.value ? [stopProblem.value] : []), ...(calendarProblem.value ? [calendarProblem.value] : []), ...readFailures.value], currentHealth.value))
// Recorded task identities and inspection times survive expiry. Current conclusions stay gated.
const taskLanes = computed(() => monitorLanes(h.value?.collectors))
const recordedDay = computed(() => taskLanes.value.find(lane => lane.today)?.today)
const dayObservation = computed(() => healthCurrent.value ? recordedDay.value : null)
const groups = computed(() => problemGroups(problems.value))
const busy = computed(() => health.busy.value || settings.busy.value || risk.busy.value)
const unavailable = computed(() => stale.value || !!readFailures.value.length || !h.value || !risk.value.value ||
  !h.value.collectors.lanes?.length || h.value.collectors.lanes.some(lane => !lane.today || lane.today.phase === 'UNKNOWN'))
const summaryTitle = computed(() => health.busy.value && !display.metadata.has('/api/v1/system/health/') ? '正在核对当前运行状态' : unavailable.value ? '当前运行状态无法判断' : problems.value.length ? `有 ${problems.value.length} 项需要关注` : '当前已核实的项目运行正常')
const inspectedAt = computed(() => recordedDay.value?.evaluated_at ?? h.value?.runtime_observation?.sampled_at
  ?? h.value?.scheduler.observed_at)
const inspectionDay = computed(() => recordedDay.value?.date ?? (inspectedAt.value ? when(inspectedAt.value).slice(0, 10) : null))
const schedulerState = computed(() => {
  const lease = h.value?.scheduler
  if (!lease || health.error.value) return 'UNKNOWN'
  const now = display.now.value
  const info = display.metadata.get('/api/v1/system/health/')
  // An independently refreshed safety observation may outlive the task projection.
  if (info?.safety_checked_at !== undefined || info?.safety_valid_until !== undefined) {
    const checked = Date.parse(info.safety_checked_at ?? ''), until = Date.parse(info.safety_valid_until ?? '')
    if (!(checked <= now && now < until)) return 'UNKNOWN'
  } else if (!healthCurrent.value) return 'UNKNOWN'
  if (lease.status === 'HEALTHY') {
    const observed = Date.parse(lease.observed_at ?? ''), expires = Date.parse(lease.lease_expires_at ?? '')
    if (!(observed <= now && now < observed + lease.heartbeat_deadline_seconds * 1000 && now < expires)) return 'UNKNOWN'
  }
  return lease.status
})
const schedulerLabel = computed(() => schedulerState.value === 'HEALTHY' ? '运行中' : schedulerState.value === 'DEGRADED' ? '需核对' : '待核验')
const dbLabel = computed(() => {
  const db = h.value?.database
  if (!db || db.status === 'UNKNOWN') return '待核验'
  const state = db.status === 'HEALTHY' ? (db.write_elapsed_ms != null ? '可读写' : '可读取') : '需核对'
  return healthCurrent.value ? state : '上次' + state
})
const issueDrawer = ref<HTMLDialogElement | null>(null)
function dismissIssueBackdrop(event: MouseEvent) {
  const drawer = issueDrawer.value
  if (drawer && event.clientX < drawer.getBoundingClientRect().left) drawer.close()
}
async function refresh() { await Promise.allSettled([health.refresh(), settings.refresh(), risk.refresh()]) }
async function recheck() { await Promise.allSettled([refresh(), calendarStatus.value?.refresh()]) }
useAutoRefresh(health.refresh, () => health.busy.value, 10_000)
useAutoRefresh(async () => { await Promise.allSettled([settings.refresh(), risk.refresh()]) },
  () => settings.busy.value || risk.busy.value, 45_000)
</script>
<template>
  <div class="read-page settings-page monitor-page">
    <h1 class="monitor-sr">系统监控</h1>
    <div class="monitor-dateline"><span>检查日 <time>{{ inspectionDay ?? '—' }}</time></span>
      <small v-if="stale" role="status" data-snapshot-stale :title="!healthCurrent ? '健康快照上次生成 ' + when(display.metadata.get('/api/v1/system/health/')?.generated_at) : undefined">部分快照待更新 · 上次记录仅供参考</small>
    </div>
    <section class="monitor-summary" data-monitor-summary aria-labelledby="monitor-overview-title">
      <h2 id="monitor-overview-title">运行概况与需处理事项</h2>
      <div class="monitor-stats">
        <div><span>调度与租约</span><strong>{{ schedulerLabel }}</strong></div>
        <div><span>数据库</span><strong>{{ dbLabel }}</strong></div>
        <div><span id="issue-count-label">需处理事项</span><button class="issue-count" type="button" data-open-problems aria-haspopup="dialog" aria-controls="monitor-problems" aria-labelledby="issue-count-label issue-count-value" @click="issueDrawer?.showModal()"><strong id="issue-count-value">{{ unavailable ? (problems.length ? `已知 ${problems.length} 项` : '待核验') : `${problems.length} 项` }}</strong></button></div>
        <div><span>最近检查（北京）</span><strong>{{ inspectedAt ? when(inspectedAt).slice(11,19) : '—' }}</strong></div>
      </div>
      <span class="monitor-sr">{{ summaryTitle }}</span>
      <p v-if="h?.runtime_observation?.stop_requested || h?.runtime_observation?.status === 'STOP_REQUIRED'" class="stop-notice" role="alert">{{ stopLabel }}。</p>
      <div class="monitor-feedback" aria-label="系统健康读取反馈"><ResourceFeedback :busy="health.busy.value" :error="health.error.value" :has-value="!!h" :received-at="health.receivedAt.value" @retry="health.refresh" /></div>
      <div aria-label="允许设置读取反馈"><ResourceFeedback :busy="settings.busy.value" :error="settings.error.value" :has-value="!!s" :received-at="settings.receivedAt.value" @retry="settings.refresh" /></div>
      <ResourceFeedback :busy="risk.busy.value" :error="risk.error.value" :has-value="!!risk.value.value" :received-at="risk.receivedAt.value" @retry="risk.refresh" />
      <dialog ref="issueDrawer" class="monitor-issues" id="monitor-problems" data-current-problems aria-label="当前运行问题" @click.self="dismissIssueBackdrop">
        <header class="issue-heading"><h2>需处理事项</h2>
          <button class="drawer-close" type="button" aria-label="关闭异常详情" autofocus @click="issueDrawer?.close()">×</button></header>
        <p class="read-note" data-monitor-day>{{ dayObservation ? `${dayObservation.date}（北京时间） · 评估 ${when(dayObservation.evaluated_at)}` : '当天窗口依据尚未取得' }}</p>
        <p v-if="!problems.length" class="read-empty">{{ busy ? '正在读取监控资料…' : unavailable ? '尚未取得完整监控资料，请重新读取。' : '当前没有需要关注的问题。' }}</p>
        <div v-for="category in groups" :key="category.kind" class="monitor-category"><h3>{{ category.kind }} <span>{{ category.count }} 项</span></h3>
          <MonitorProblem v-for="problem in category.rows" :key="problem.id" :problem="problem">
            <ProblemEvidence v-if="currentHealth" :h="currentHealth" :problem="problem" />
          </MonitorProblem>
        </div>
        <button v-if="unavailable || problems.length" type="button" data-monitor-refresh :disabled="busy" @click="recheck">{{ busy ? '正在读取' : '重新读取' }}</button>
      </dialog>
    </section>
    <CollectionTasks :lanes="taskLanes" :collectors="h?.collectors" :historical="!healthCurrent && !!taskLanes.length">
      <template #calendar-details="{ active }">
        <CalendarStatus ref="calendarStatus" :visible="active" :transport="client" @status-change="calendarState = $event" />
      </template>
    </CollectionTasks>
    <BackupStatus :health="currentHealth" />
  </div>
</template>
<style scoped>
.monitor-page { display:block; width:100%; min-width:0; }
.monitor-sr { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); margin:-1px; }
.monitor-dateline { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:6px 12px; margin:0 0 18px; padding-bottom:11px; border-bottom:1px solid var(--pam-border); color:var(--pam-muted); font-size:12px; }
.monitor-dateline span { display:flex; align-items:center; gap:8px; }.monitor-dateline small { font-size:11px; }
.monitor-dateline time { font:14px/1.55 Bahnschrift, "Segoe UI", sans-serif; color:var(--pam-ink); }
.monitor-stats { display:grid; grid-template-columns:1.2fr .9fr .9fr 1.25fr; gap:0; padding:3px 0 13px; margin-bottom:13px; }
.monitor-stats > div { padding:1px 16px; border-left:1px solid var(--pam-border); min-width:0; }
.monitor-stats > div:first-child { padding-left:0; border:0; }
.monitor-stats span { display:block; font-size:12px; color:var(--pam-muted); }
.monitor-stats strong { display:block; margin-top:3px; font-size:15px; line-height:1.55; color:var(--pam-ink); font-weight:650; }
.monitor-stats .issue-count { display:block; padding:0; min-height:0; background:transparent; border:0; border-radius:0; }
.issue-count strong { color:var(--pam-link); }
.issue-count:hover strong { text-decoration:underline; }
.monitor-feedback:empty { display: none; }
.stop-notice { color:var(--pam-danger); border-left:2px solid; padding-left:8px; font-size:13px; }
.monitor-issues { position:fixed; inset:0 0 0 auto; box-sizing:border-box; width:min(100%, 580px); max-width:none; height:100dvh; max-height:none; margin:0; padding:24px; overflow:auto; overscroll-behavior:contain; border:0; border-left:1px solid var(--pam-border); background:var(--pam-surface); color:var(--pam-ink); }
.monitor-issues::backdrop { background:rgb(36 39 36 / 28%); }
.issue-heading { display:flex; align-items:center; justify-content:space-between; gap:12px 24px; }
.issue-heading h2 { margin:0; font-size:20px; }
.issue-heading .drawer-close { flex-shrink:0; width:34px; height:34px; padding:0; font:24px/1 "Segoe UI", sans-serif; }
.monitor-category { margin:16px 0; }
.monitor-category > h3 { margin:0; padding:6px 8px; background:var(--pam-paper); font-size:13px; }
.monitor-category > h3 span { font-size:12px; color:var(--pam-muted); font-weight:400; margin-left:8px; }
#monitor-overview-title { margin:0 0 12px; font-size:16px; font-weight:650; }
@media(max-width: 650px) {
  .monitor-stats { grid-template-columns: 1fr 1fr; gap: 12px; padding:3px 0 12px; }
  .monitor-stats > div { padding:0 0 0 8px; }
  .monitor-stats > div:nth-child(3) { border:0; padding-left:0; }
  .monitor-dateline { margin-bottom:12px; }
  .monitor-issues { padding:16px; }
}
</style>
