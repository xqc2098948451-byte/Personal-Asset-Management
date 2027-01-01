<script setup lang="ts">
import '../features/settings/matrix.css'
import { computed, nextTick, ref, shallowRef, watch } from 'vue'
import InspectionWindows from '../features/settings/InspectionWindows.vue'
import MonitorTimeline from '../features/settings/MonitorTimeline.vue'
import type { Timeline } from '../features/settings/contracts'
import PipelineTopology from '../features/settings/PipelineTopology.vue'
import { buildTopology, readMonitorHealth, type LineageEntity } from '../features/settings/monitor-topology'
import { useMonitorSelection } from '../features/settings/useMonitorSelection'
import { api } from '../api/client'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { useDisplaySnapshotReader } from '../features/read/display-snapshot'
import BackupStatus from '../features/settings/BackupStatus.vue'
import CalendarStatus from '../features/settings/CalendarStatus.vue'
import CollectionTasks from '../features/settings/CollectionTasks.vue'
import FormalOperations from '../features/settings/FormalOperations.vue'
import MonitorOverview from '../features/settings/MonitorOverview.vue'
import { adminSettingsData, monitorJobs, readSystem } from '../features/settings/contracts'
import { operationalLabel, runtimeReasons, when } from '../features/settings/format'
import { serviceProblems, collectionImpact, collectionJobLane, collectionProblemEvidence, monitorEvidence, monitorLanes, monitorWindowErrorSummary, type MonitorProblem } from '../features/settings/problem-first'
import { todayProblems } from '../features/settings/today'
import { accountRefresh, formalJobName, formalTaskRows } from '../features/settings/formal-task-catalog'

const healthPath = '/api/v1/system/health/'
const settingsPath = '/api/v1/system/settings/'
let refreshHealth = false
const display = useDisplaySnapshotReader({
  request(path, options) {
    if (path === healthPath && refreshHealth) {
      refreshHealth = false
      return api.request(healthPath + '?refresh=1', options)
    }
    return api.request(path, options)
  },
})
const readOptions = { retainErrorWhileRefreshing: true }
const health = display.resource(healthPath, readMonitorHealth, undefined, readOptions)
const settings = display.resource(settingsPath, raw => readSystem(raw, adminSettingsData), undefined, readOptions)
const healthData = health.value
const settingsData = settings.value
const currentHealth = computed(() => !health.error.value && display.current(healthPath) ? healthData.value : null)
const settingsCurrent = computed(() => !settings.error.value && display.current(settingsPath))
const historical = computed(() => (!!healthData.value && !currentHealth.value) || (!!settingsData.value && !settingsCurrent.value))
const busy = computed(() => health.busy.value || settings.busy.value)
const taskList = computed(() => formalTaskRows(monitorLanes(healthData.value?.collectors), healthData.value?.collectors.jobs ?? [], healthData.value?.collectors.sources))
const calendarTask = computed(() => taskList.value.rows.find(row => row.lane === 'calendar'))
const inspectedAt = computed(() => healthData.value?.scheduler.observed_at ?? health.receivedAt.value)
const inspectionDay = computed(() => inspectedAt.value ? when(inspectedAt.value).slice(0, 10) : null)
const jobVersions = computed(() => new Map(settingsCurrent.value
  ? settingsData.value?.data_versions.job_config_versions.map(row => [row.job_key, row.version]) : []))

const schedulerState = computed(() => {
  const scheduler = currentHealth.value?.scheduler
  if (!scheduler || scheduler.status !== 'HEALTHY') return scheduler?.status ?? 'UNKNOWN'
  const observed = Date.parse(scheduler.observed_at ?? '')
  const expires = Date.parse(scheduler.lease_expires_at ?? '')
  const now = display.now.value
  return observed <= now + 15_000 && now < Math.min(expires + 5_000, observed + scheduler.heartbeat_deadline_seconds * 1000 + 5_000)
    ? 'HEALTHY' : 'UNKNOWN'
})
const schedulerLabel = computed(() => schedulerState.value === 'HEALTHY' ? '运行中' : schedulerState.value === 'DEGRADED' ? '需核对' : '待核验')
const databaseLabel = computed(() => {
  const database = currentHealth.value?.database
  if (!database || database.status === 'UNKNOWN') return '待核验'
  return database.status === 'HEALTHY' && database.schema.status === 'HEALTHY'
    ? '可读取' : '需核对'
})

const problems = computed(() => {
  const rows: MonitorProblem[] = []
  function add(id: string, kind: MonitorProblem['kind'], title: string, impact: string,
    details: Partial<Omit<MonitorProblem, 'id' | 'kind' | 'title' | 'impact'>> = {}) {
    rows.push({ id, root: id, kind, title, impact, source: '正式环境', reason: null,
      checkedAt: null, businessDate: null, lastSuccess: null, nextCheck: null, ...details,
      technical: [...(details.technical ?? []), ...(details.reason ? [details.reason] : [])] })
  }
  if (health.error.value) add('read:health', '无法判断', '运行状态读取失败', '调度、数据库和任务状态暂待核对。')
  if (settings.error.value) add('read:settings', '无法判断', '运行配置读取失败', '数据代次和版本记录暂待核对。')
  const data = currentHealth.value
  if (!data) return rows

  const { database, scheduler, collectors } = data
  const missingCollections = taskList.value.rows.filter(lane => lane.lane !== accountRefresh && taskList.value.unconnected.has(lane.lane)).length
  if (missingCollections) add('collection-coverage', '资料待补', '正式采集回执待接入',
    missingCollections + ' 项任务的更新结果暂时无法确认。', { reason: 'FORMAL_RECEIPT_MISSING' })
  const backups = data.formal_backup
  rows.push(...serviceProblems(collectors.sources))
  if (!backups) add('backup:missing', '无法判断', '备份记录待核实', '暂时无法确认能否恢复最新数据。', { reason: 'BACKUP_EVIDENCE_MISSING' })
  else for (const [key, name, impact] of [
    ['daily', '本机备份', '今天的数据可能还没有可用的备份。'],
    ['restore', '本机恢复验证', '尚不能确认本轮备份可以还原。'],
  ] as const) {
    const record = backups[key]
    if (record.status === 'VERIFIED') continue
    const failed = record.status === 'FAILED' || record.status === 'OVERDUE'
    const outcome = { FAILED: '失败', OVERDUE: '逾期', PREVIOUS_VERIFIED: '仅上次通过', PENDING: '待核实', UNKNOWN: '待核实' }
    add('backup:' + key, failed ? '运行异常' : '资料待补', name + outcome[record.status], impact, {
      source: '例行备份', reason: record.status, checkedAt: record.checked_at, failureStage: record.failure_stage,
      technical: record.failure_stage ? [record.failure_stage] : [],
    })
  }
  const runtime = data.formal_runtime
  const alerts = runtimeReasons(runtime)
  for (const code of alerts) {
    const uncertain = code === 'CHECK_PENDING' || code.startsWith('OBSERVATION_')
    const warning = ['FORMAL_TLS_EXPIRING', 'FORMAL_MEMORY_USAGE_HIGH', 'FORMAL_DISK_USAGE_HIGH'].includes(code)
    const storage = code === runtime?.storage_guard_reason || /DISK|STORAGE_GUARD|STOP_REQUESTED/.test(code)
    const impact = code === 'STOP_REQUESTED' ? '采集任务可能暂停，页面上的数据可能滞后。'
      : storage ? '新数据写入和备份可能受影响。'
        : /TLS|HTTPS/.test(code) ? '浏览器可能无法安全访问系统。' : '网页访问、定时任务或数据更新可能受影响。'
    add('runtime:' + code, uncertain ? '无法判断' : warning ? '资料待补' : '运行异常',
      code === 'STOP_REQUESTED' ? '采集保护' : storage ? '磁盘空间与保护检查'
        : /TLS|HTTPS/.test(code) ? '网站安全访问' : code === 'FORMAL_MEMORY_USAGE_HIGH' ? '主机内存' : '核心服务巡检', impact,
      { reason: code, source: '独立巡检', checkedAt: runtime?.sampled_at })
  }
  if (!alerts.length && runtime?.status !== 'HEALTHY')
    add('runtime-observation', runtime?.status === 'DEGRADED' ? '运行异常' : '无法判断',
      '正式巡检需核对', '无法确认核心服务、安全访问和磁盘保护是否正常。', { checkedAt: runtime?.sampled_at })
  const business = data.formal_business
  if (business?.daily_snapshot?.reason === 'SNAPSHOT_SYNC_FAILED' || business?.daily_snapshot?.reason === 'DAILY_SNAPSHOT_MISSING')
    add('daily-snapshot', '运行异常', '日资产快照更新失败', '历史页可能缺少最新的每日资产记录。', { reason: business.daily_snapshot.reason })
  if (business) {
    const checks = [
      ['bond-duration', '债券久期', business.bond_duration], ['bond-ytm', '债券收益率', business.bond_ytm],
      ['purchase', '基金申购规则', business.purchase_execution], ['monthly-snapshot', '月末快照', business.snapshot_missing],
    ] as const
    for (const [root, name, affected] of checks) if (affected)
      add(root, '资料待补', name + '待核对', affected + ' 个账户缺少完整依据。')
  }
  if (database.status !== 'HEALTHY' || database.schema.status !== 'HEALTHY')
    add('database', '运行异常', '数据库需核对', '数据库读取或结构状态尚未通过核验。', {
      reason: database.reason ?? database.schema.reason, checkedAt: health.receivedAt.value,
    })
  if (schedulerState.value !== 'HEALTHY')
    add('scheduler', schedulerState.value === 'DEGRADED' ? '运行异常' : '无法判断', '调度与租约需核对',
      '暂时无法确认定时任务能否按时启动，请核对最近心跳和租约到期时间。', { reason: scheduler.reason, checkedAt: scheduler.observed_at })
  const collectionChecks = monitorEvidence(collectors)
  for (const { root, evidence } of collectionChecks) {
    if (evidence.status !== 'FAILED' && evidence.status !== 'PARTIAL') continue
    const { id, impact, ...details } = collectionProblemEvidence(root, evidence)
    add(id, '采集异常', evidence.name + (evidence.status === 'PARTIAL' ? '部分成功' : '检查失败'), impact, details)
  }
  const failedLanes = rows.filter(row => row.kind === '采集异常' &&
    row.today?.phase !== 'DISABLED' && row.today?.status !== 'DISABLED').map(row => row.root)
  const matchesLane = (lane: string, root: string) => lane === root || lane.startsWith(root + '-')
  for (const job of collectors.jobs) {
    const root = collectionJobLane(job.job_key)
    if (!job.enabled || job.status !== 'FAILED') continue
    const workerFailure = job.error_category?.startsWith('WORKER_')
    if (!workerFailure && failedLanes.some(lane => matchesLane(lane, root))) continue
    if (!workerFailure && collectors.lanes?.some(lane => lane.succeeded_count != null && matchesLane(lane.lane, root) &&
      lane.today?.status === 'FAILED' && job.scheduled_slot &&
      Date.parse(lane.today.window_start ?? '') === Date.parse(job.scheduled_slot))) continue
    const name = formalJobName(job.job_key)
    add('job:' + job.job_id, '运行异常', name + '运行失败',
      root !== job.job_key ? collectionImpact(root) : '该任务暂未完成本轮运行。', {
      reason: job.error_category ?? job.reason, checkedAt: job.last_attempt_at,
      lastSuccess: job.last_success_at, technical: [job.job_key], errorSummary: job.error_summary,
    })
  }
  const checksByLane = new Map(collectionChecks.map(({ evidence }) => [evidence.lane, evidence]))
  return todayProblems(rows, data).map(row => ({
    ...row, errorSummary: row.errorSummary ?? monitorWindowErrorSummary(row, checksByLane.get(row.component ?? row.root)),
  }))
})

const topology = computed(() => buildTopology(taskList.value.rows, healthData.value, jobVersions.value, problems.value))
const pipeline = ref<InstanceType<typeof PipelineTopology>>()
const overview = ref<InstanceType<typeof MonitorOverview>>()
const { selection, selectEntity } = useMonitorSelection()
const timelinePanel = ref<InstanceType<typeof MonitorTimeline>>()
const timeline = shallowRef<Timeline>()
const playbackCatalog = shallowRef<typeof topology.value>()
const hostHistory = shallowRef<Timeline>()
function inspectHistory(range: string, at: string | null, data?: Timeline) {
  if (!at) playbackCatalog.value = undefined
  else if (!busy.value || healthData.value) playbackCatalog.value ??= topology.value
  selection.range = range
  selection.cursorAt = at
  if (data) timeline.value = data
}
// A restored timeline can arrive before the initial health catalog.
watch(busy, loading => {
  if (!loading && selection.cursorAt) playbackCatalog.value ??= topology.value
})
const laneFilter = ref<string | null>(null)
const catalog = computed(() => playbackCatalog.value ?? topology.value)
const selectedGraph = computed(() => ({ ...catalog.value, direction: selection.direction, branch: selection.branch }))
const openTask = ref<{ lane: string; trace?: boolean; jobKey?: string; runId?: string } | null>(null)
const traceLanes = computed(() => {
  const result = new Map<string, string>()
  for (const problem of problems.value) {
    const node = topology.value.nodes.find(item => item.id === topology.value.problemIds.get(problem.id))
    const lane = node?.lanes[0]
    if (lane && node?.jobKey && monitorJobs.includes(node.jobKey)) result.set(problem.id, lane)
  }
  return result
})
function traceProblem(problem: MonitorProblem) {
  const lane = traceLanes.value.get(problem.id)
  const node = topology.value.nodes.find(item => item.id === topology.value.problemIds.get(problem.id))
  if (lane) inspectTask(lane, true, node?.jobKey, node?.faultRunId ?? node?.runId)
}
function choose(node?: LineageEntity, lane?: string, branch?: string) {
  const original = (playbackCatalog.value ?? topology.value).nodes.find(n => n.id === node?.id)
  selectEntity(original ?? node, lane, branch)
  laneFilter.value = null
}
function inspectCell(at: string, id: string) {
  if (!timelinePanel.value?.selectAt(at)) return
  const node = (playbackCatalog.value ?? topology.value).nodes.find(node => node.id === id)
  choose(node ?? { id, type: 'job', jobKey: id.slice(4), label: id.slice(4), lanes: [], status: 'UNKNOWN', evidence: 'DECLARED' })
  revealGraph()
}
function revealGraph() {
  panel.value = 'graph'
  nextTick(() => pipeline.value?.reveal())
}
function showHistory() {
  panel.value = 'inspection'
  nextTick(() => timelinePanel.value?.showEvents())
}
function locateProblem(problem: MonitorProblem) {
  timelinePanel.value?.clearCursor()
  const id = topology.value.problemIds.get(problem.id)
  const node = topology.value.nodes.find(node => node.id === id)
  selectEntity(node, node?.lanes.includes(problem.root) ? problem.root : undefined, problem.component)
  laneFilter.value = null
  revealGraph()
}
function locateLane(lane: string, reveal: boolean, options?: { fullChain?: boolean; nodeId?: string; branch?: string }) {
  selection.cursorAt = null
  if (options?.fullChain) {
    selection.hops = 'full'
    selection.direction = 'both'
  }
  timelinePanel.value?.clearCursor()
  const nodes = topology.value.nodes.filter(node => node.lanes.includes(lane))
  const target = nodes.find(node => node.id === options?.nodeId) ?? nodes.find(node => node.id === 'dataset:' + lane)
  selectEntity(target ?? nodes.find(node => node.type === 'dataset') ?? nodes[0], lane, options?.branch)
  if (reveal) revealGraph()
}
function inspectTask(lane: string, open: boolean, jobKey?: string, runId?: string) {
  panel.value = 'tasks'
  if (open) openTask.value = { lane, trace: !!jobKey, jobKey, runId }
  else {
    laneFilter.value = lane
    selection.locateSequence++
  }
}
watch([topology, () => selection.cursorAt], ([graph, at]) => {
  if (at) return
  if (selection.entityId && !graph.nodes.some(node => node.id === selection.entityId)) choose()
  if (laneFilter.value && !taskList.value.rows.some(row => row.lane === laneFilter.value)) laneFilter.value = null
})

const unavailable = computed(() => !currentHealth.value || !settingsCurrent.value)
const summary = computed(() => unavailable.value ? '当前运行资料待核验'
  : problems.value.length ? problems.value.length + ' 项需要关注' : '已读取的运行状态未发现异常')

async function refresh() {
  refreshHealth = true
  await Promise.all([health.refresh(), settings.refresh()])
}
const healthPaused = ref(false)
useAutoRefresh(health.refresh, () => healthPaused.value || health.busy.value, 30_000, () => !!health.error.value)
useAutoRefresh(settings.refresh, () => settings.busy.value, 45_000, () => !!settings.error.value)
const sections = { overview: '概况', timeline: '时间线', tasks: '采集任务', lineage: '数据血缘', ops: '运维' }
function jumpToSection(key: keyof typeof sections) {
  // Keep replay parameters and avoid the router's navigation scroll reset.
  document.getElementById('sec-' + key)?.scrollIntoView({ block: 'start' })
}
const panels = { inspection: '巡检', tasks: '任务', graph: '血缘', ops: '运维' }
const panel = ref<keyof typeof panels>('inspection')
</script>

<template>
  <div class="read-page admin-monitor ops-console" :data-panel="panel">
    <nav class="desktop-sections" aria-label="桌面监控分区">
      <a v-for="(title, key) in sections" :key="key" :href="'#sec-' + key"
        @click.prevent="jumpToSection(key)">{{ title }}</a>
    </nav>
    <MonitorOverview v-model:health-paused="healthPaused" :initial-loading="busy && !health.receivedAt.value && !settings.receivedAt.value" :inspection-day="inspectionDay" :inspected-at="inspectedAt" :scheduler-label="schedulerLabel"
      :scheduler-status="schedulerState" :database-status="currentHealth?.database.status === 'HEALTHY' ? currentHealth.database.schema.status : currentHealth?.database.status"
      :scheduler-generation="currentHealth?.scheduler.generation"
      :backup-status="currentHealth?.formal_backup?.daily?.status"
      :runtime-status="currentHealth?.formal_runtime?.stop_requested ? 'STOP_REQUIRED' : currentHealth?.formal_runtime?.status"
      :database-label="databaseLabel" :problems="problems" :unavailable="unavailable" :busy="busy" :summary="summary"
      :stale-message="historical ? '部分状态待更新 · 上次记录仅供参考' : undefined"
      :problem-note="currentHealth ? '正式环境 · 最近读取 ' + when(health.receivedAt.value) : '当前运行状态待重新读取'"
      ref="overview" topology formal :trace-lanes="traceLanes" @trace="traceProblem" @select-entity="locateProblem" @recheck="refresh">
      <template #navigation>
    <div class="monitor-switch" role="group" aria-label="监控分区">
      <button v-for="(title, key) in panels" :key="key" type="button" :aria-pressed="panel === key" @click="panel = key">{{ title }}</button>
    </div>
      </template>
      <ResourceFeedback hide-loading source="健康检查"
        :stale-at="!display.current(healthPath) ? display.metadata.get(healthPath)?.generated_at : undefined" :busy="health.busy.value" :error="health.error.value" :has-value="!!healthData"
        :received-at="health.receivedAt.value" @retry="health.refresh" />
      <ResourceFeedback hide-loading source="配置"
        :stale-at="!display.current(settingsPath) ? display.metadata.get(settingsPath)?.generated_at : undefined" :busy="settings.busy.value" :error="settings.error.value" :has-value="!!settingsData"
        :received-at="settings.receivedAt.value" @retry="settings.refresh" />
    </MonitorOverview>
    <InspectionWindows v-if="timeline" :timeline="timeline" />
    <MonitorTimeline class="mtx-card" id="sec-timeline" persist ref="timelinePanel" @loaded="timeline = $event" @inspect="inspectHistory" @history="hostHistory = $event" />
    <CollectionTasks id="sec-tasks" formal topology :timeline="timeline" :cursor-at="selection.cursorAt"
      @request-history="timelinePanel?.ensureHistory()" @inspect-cell="inspectCell" :graph="topology" :lane-filter="laneFilter"
      :locate-sequence="selection.locateSequence" :open-task="openTask" @clear-lane="laneFilter = null"
      @select-lane="locateLane" :lanes="taskList.rows" :unconnected="healthData ? taskList.unconnected : undefined"
      :job-versions="jobVersions" :collectors="healthData?.collectors" :historical="!!healthData && !currentHealth"
      :formal-history="currentHealth?.collectors.formal_reference_history" review-purchase-notices
      @purchase-review-committed="refresh">
      <template #calendar-details="{ active }">
        <CalendarStatus v-if="active" :path="settingsPath + '?calendar=1'" />
      </template>
    </CollectionTasks>
    <PipelineTopology id="sec-lineage" @clear-cursor="timelinePanel?.returnLive()" :timeline="timeline" ref="pipeline" :graph="selectedGraph" :selection="selection" :historical="!!healthData && !currentHealth"
      :problem-ids="topology.problemIds" @problems="panel = 'inspection'; nextTick(() => overview?.showRelated($event))"
      @select-entity="choose" @direction="selection.direction = $event" @hops="selection.hops = $event" @task="inspectTask" />
    <FormalOperations id="sec-ops" :history="hostHistory" :health="currentHealth" :settings="settingsCurrent ? settingsData : null" :now="display.now.value" />
    <BackupStatus formal @history="showHistory" :formal-evidence="currentHealth?.formal_backup" />
    <section v-if="calendarTask" class="calendar-link bento-card mtx-card" aria-labelledby="calendar-heading">
      <div>
        <h2 id="calendar-heading">交易日历</h2>
        <small>{{ historical ? '上次记录' : '更新任务' }} · {{ operationalLabel(calendarTask.job?.status ?? calendarTask.status) }} ·
          查看交易日、休市安排和官方来源</small>
      </div>
      <button type="button" aria-haspopup="dialog" @click="inspectTask('calendar', true)">查看日历与检查记录</button>
    </section>
  </div>
</template>

<style scoped>
.admin-monitor {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  width: 100%;
  min-width: 0;
}
.calendar-link { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 12px; align-items: center; padding: 16px; }
.calendar-link h2 { margin: 0 0 4px; font-size: 16px; }
.calendar-link small { color: var(--pam-muted); }
.calendar-link button { min-height: 42px; padding: 6px 14px; border-radius: var(--pam-pill-radius); background: var(--pam-accent-soft); color: var(--pam-link); border: 1px solid var(--pam-accent-border); }
@media (max-width: 480px) { .calendar-link button { width: 100%; } }
</style>
