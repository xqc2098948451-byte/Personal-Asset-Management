<script setup lang="ts">
import '../features/settings/matrix.css'
import { computed, ref } from 'vue'
import { api } from '../api/client'
import type { ReadTransport } from '../features/read/resource'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { useDisplaySnapshotReader } from '../features/read/display-snapshot'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import { readEnvelope } from '../features/read/contracts'
import { currentData } from '../features/risk/contracts'
import { healthData, settingsData, readSystem } from '../features/settings/contracts'
import { serviceRows } from '../features/settings/formal-task-catalog'
import { monitorProblems, monitorLanes } from '../features/settings/problem-first'
import { todayProblems } from '../features/settings/today'
import type { MonitorProblem as Problem } from '../features/settings/problem-first'
import ProblemEvidence from '../features/settings/ProblemEvidence.vue'
import MonitorOverview from '../features/settings/MonitorOverview.vue'
import CollectionTasks from '../features/settings/CollectionTasks.vue'
import CalendarStatus from '../features/settings/CalendarStatus.vue'
import type { CalendarMonitorState } from '../features/settings/calendar'
import { when } from '../features/settings/format'
import BackupStatus from '../features/settings/BackupStatus.vue'
const props = defineProps<{ transport?: ReadTransport }>()
const client = props.transport ?? api
const display = useDisplaySnapshotReader(client)
const health = display.resource('/api/v1/system/health/', raw => readSystem(raw, healthData), { key: 'monitor:health', transport: client, freshForMs: 0 })
const settings = display.resource('/api/v1/system/settings/', raw => readSystem(raw, settingsData), { key: 'monitor:settings', transport: client, freshForMs: 0 })
const risk = display.resource('/api/v1/risk/', raw => readEnvelope(raw, 'risk-goal-read-v1', currentData), { key: 'monitor:risk', transport: client, freshForMs: 0 })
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
const taskLanes = computed(() => h.value ? [...monitorLanes(h.value.collectors), ...serviceRows(h.value.collectors.sources).filter(row => row.service)] : [])
const recordedDay = computed(() => taskLanes.value.find(lane => lane.today)?.today)
const dayObservation = computed(() => healthCurrent.value ? recordedDay.value : null)
const busy = computed(() => health.busy.value || settings.busy.value || risk.busy.value)
const initialMonitorLoading = computed(() => busy.value && !health.receivedAt.value && !settings.receivedAt.value && !risk.receivedAt.value)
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
async function refresh() { await Promise.allSettled([health.refresh(), settings.refresh(), risk.refresh()]) }
async function recheck() { await Promise.allSettled([refresh(), calendarStatus.value?.refresh()]) }
const healthPaused = ref(false)
useAutoRefresh(health.refresh, () => healthPaused.value || health.busy.value, 30_000, () => !!health.error.value)
useAutoRefresh(async () => { await Promise.allSettled([settings.refresh(), risk.refresh()]) },
  () => settings.busy.value || risk.busy.value, 45_000, () => !!settings.error.value || !!risk.error.value)
const panels = { tasks: '采集任务', ops: '数据备份' }
const panel = ref<keyof typeof panels>('tasks')
</script>
<template>
  <div class="read-page settings-page monitor-page ops-console" :data-panel="panel">
    <MonitorOverview v-model:health-paused="healthPaused" :initial-loading="initialMonitorLoading" :inspection-day="inspectionDay" :inspected-at="inspectedAt" :scheduler-label="schedulerLabel"
      :scheduler-status="schedulerState" :database-status="currentHealth?.database.status"
      :backup-status="currentHealth?.backup_restore.last_backup?.status"
      :runtime-status="currentHealth?.runtime_observation?.stop_requested ? 'STOP_REQUIRED' : currentHealth?.runtime_observation?.status"
      :database-label="dbLabel" :problems="problems" :unavailable="unavailable" :busy="busy" :summary="summaryTitle"
      :stale-message="stale ? '部分快照待更新 · 上次记录仅供参考' : undefined"
      :stale-title="!healthCurrent ? '健康快照上次生成 ' + when(display.metadata.get('/api/v1/system/health/')?.generated_at) : undefined"
      :problem-note="dayObservation ? dayObservation.date + '（北京时间） · 评估 ' + when(dayObservation.evaluated_at) : '当天窗口依据尚未取得'"
      @recheck="recheck">
      <p v-if="h?.runtime_observation?.stop_requested || h?.runtime_observation?.status === 'STOP_REQUIRED'" class="stop-notice" role="alert">{{ stopLabel }}。</p>
      <div class="monitor-feedback" aria-label="系统健康读取反馈"><ResourceFeedback :hide-loading="initialMonitorLoading" source="健康检查"
        :stale-at="!display.current('/api/v1/system/health/') ? display.metadata.get('/api/v1/system/health/')?.generated_at : undefined" :busy="health.busy.value" :error="health.error.value" :has-value="!!h" :received-at="health.receivedAt.value" @retry="health.refresh" /></div>
      <div aria-label="允许设置读取反馈"><ResourceFeedback :hide-loading="initialMonitorLoading" source="配置"
        :stale-at="!display.current('/api/v1/system/settings/') ? display.metadata.get('/api/v1/system/settings/')?.generated_at : undefined" :busy="settings.busy.value" :error="settings.error.value" :has-value="!!s" :received-at="settings.receivedAt.value" @retry="settings.refresh" /></div>
      <ResourceFeedback :hide-loading="initialMonitorLoading" source="估值依据"
        :stale-at="!display.current('/api/v1/risk/') ? display.metadata.get('/api/v1/risk/')?.generated_at : undefined" :busy="risk.busy.value" :error="risk.error.value" :has-value="!!risk.value.value" :received-at="risk.receivedAt.value" @retry="risk.refresh" />
      <template #problem-evidence="{ problem }">
        <ProblemEvidence v-if="currentHealth" :h="currentHealth" :problem="problem" />
      </template>
    </MonitorOverview>
    <div class="monitor-switch" role="group" aria-label="监控分区">
      <button v-for="(title, key) in panels" :key="key" type="button" :aria-pressed="panel === key" @click="panel = key">{{ title }}</button>
    </div>
    <CollectionTasks :lanes="taskLanes" :collectors="h?.collectors" :historical="!healthCurrent && !!taskLanes.length">
      <template #calendar-details="{ active }">
        <CalendarStatus ref="calendarStatus" :visible="active" :transport="client" @status-change="calendarState = $event" />
      </template>
    </CollectionTasks>
    <BackupStatus :health="currentHealth" />
  </div>
</template>
<style scoped>
.monitor-page { grid-template-columns: minmax(0, 1fr); gap: 10px; width: 100%; }
.monitor-page :deep(.bento-card) { border-color: var(--pam-border-soft); }
.monitor-page :deep(.status-badge) { border-radius: var(--pam-pill-radius); }
.monitor-feedback:empty { display: none; }
.stop-notice { margin-bottom: 0; padding: 8px 10px; border: 1px solid var(--pam-danger-border); border-radius: var(--pam-control-radius); background: var(--pam-danger-soft); color: var(--pam-danger); font-size: 13px; }
</style>
