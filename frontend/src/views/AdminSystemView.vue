<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import MonitorTimeline from '../features/settings/MonitorTimeline.vue'
import type { Timeline } from '../features/settings/contracts'
import PipelineTopology from '../features/settings/PipelineTopology.vue'
import { buildTopology, readMonitorHealth, type Entity } from '../features/settings/monitor-topology'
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
import { when } from '../features/settings/format'
import { collectionImpact, collectionJobLane, collectionProblemEvidence, monitorEvidence, monitorLanes, monitorWindowErrorSummary, type MonitorProblem } from '../features/settings/problem-first'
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
    missingCollections + ' 项原采集任务尚无正式回执。')
  const backups = data.formal_backup
  const backupStates = [backups?.daily.status, backups?.restore.status, backups?.independent.status]
  if (backupStates.includes('FAILED') || backupStates.includes('OVERDUE'))
    add('backup', '运行异常', '例行备份或验证需核对', '有一项正式备份、恢复验证或独立副本回执失败或逾期。')
  else if (backupStates.some(status => status !== 'VERIFIED'))
    add('backup', '资料待补', '例行备份回执待接入', '暂无法在监控页确认正式例行备份、恢复验证和独立副本。')
  const runtime = data.formal_runtime
  if (runtime?.status !== 'HEALTHY')
    add('runtime-observation', runtime?.status === 'DEGRADED' ? '运行异常' : '无法判断',
      '正式巡检需核对', '核对正式服务、HTTPS 和保护状态。', { reason: runtime?.reason, checkedAt: runtime?.sampled_at })
  const business = data.formal_business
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
      '当前调度心跳或租约尚未通过核验。', { reason: scheduler.reason, checkedAt: scheduler.observed_at })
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
    if (!job.enabled || job.status !== 'FAILED' || failedLanes.some(lane => matchesLane(lane, root))) continue
    if (collectors.lanes?.some(lane => lane.succeeded_count != null && matchesLane(lane.lane, root) &&
      lane.today?.status === 'FAILED' && job.scheduled_slot &&
      Date.parse(lane.today.window_start ?? '') === Date.parse(job.scheduled_slot))) continue
    const name = formalJobName(job.job_key)
    add('job:' + job.job_id, '运行异常', (name === job.job_key ? '后台任务' : name) + '运行失败',
      root === 'fx-rate' ? collectionImpact(root) : '该任务暂未完成本轮运行。', {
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
const hostHistory = shallowRef<Timeline>()
function inspectHistory(range: string, at: string | null, data?: Timeline) {
  selection.range = range
  selection.cursorAt = at
  timeline.value = at ? data : undefined
}
const laneFilter = ref<string | null>(null)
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
  if (lane) inspectTask(lane, true, node?.jobKey, node?.runId)
}
function choose(node?: Entity, lane?: string) {
  selectEntity(node, lane)
  laneFilter.value = null
}
function locateProblem(problem: MonitorProblem) {
  timelinePanel.value?.clearCursor()
  const id = topology.value.problemIds.get(problem.id)
  choose(topology.value.nodes.find(node => node.id === id))
  pipeline.value?.reveal()
}
function locateLane(lane: string, reveal: boolean, options?: { fullChain?: boolean; nodeId?: string }) {
  selection.cursorAt = null
  if (options?.fullChain) selection.hops = 'full'
  timelinePanel.value?.clearCursor()
  const nodes = topology.value.nodes.filter(node => node.lanes.includes(lane))
  const target = nodes.find(node => node.id === options?.nodeId) ?? nodes.find(node => node.id === 'dataset:' + lane)
  selectEntity(target ?? nodes.find(node => node.type === 'dataset') ?? nodes[0], lane)
  if (reveal) pipeline.value?.reveal()
}
function inspectTask(lane: string, open: boolean, jobKey?: string, runId?: string) {
  if (open) openTask.value = { lane, trace: !!jobKey, jobKey, runId }
  else laneFilter.value = lane
}
watch(topology, graph => {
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
useAutoRefresh(health.refresh, () => health.busy.value, 30_000, () => !!health.error.value)
useAutoRefresh(settings.refresh, () => settings.busy.value, 45_000, () => !!settings.error.value)
</script>

<template>
  <div class="read-page admin-monitor">
    <MonitorOverview :initial-loading="busy && !health.receivedAt.value && !settings.receivedAt.value" :inspection-day="inspectionDay" :inspected-at="inspectedAt" :scheduler-label="schedulerLabel"
      :scheduler-generation="currentHealth?.scheduler.generation"
      :database-label="databaseLabel" :problems="problems" :unavailable="unavailable" :busy="busy" :summary="summary"
      :stale-message="historical ? '部分状态待更新 · 上次记录仅供参考' : undefined"
      :problem-note="currentHealth ? '正式环境 · 最近读取 ' + when(health.receivedAt.value) : '当前运行状态待重新读取'"
      ref="overview" topology formal :trace-lanes="traceLanes" @trace="traceProblem" @select-entity="locateProblem" @recheck="refresh">
      <ResourceFeedback hide-loading source="健康检查"
        :stale-at="!display.current(healthPath) ? display.metadata.get(healthPath)?.generated_at : undefined" :busy="health.busy.value" :error="health.error.value" :has-value="!!healthData"
        :received-at="health.receivedAt.value" @retry="health.refresh" />
      <ResourceFeedback hide-loading source="配置"
        :stale-at="!display.current(settingsPath) ? display.metadata.get(settingsPath)?.generated_at : undefined" :busy="settings.busy.value" :error="settings.error.value" :has-value="!!settingsData"
        :received-at="settings.receivedAt.value" @retry="settings.refresh" />
    </MonitorOverview>
    <MonitorTimeline ref="timelinePanel" @inspect="inspectHistory" @history="hostHistory = $event" />
    <PipelineTopology :timeline="timeline" ref="pipeline" :graph="topology" :selection="selection" :historical="!!healthData && !currentHealth"
      :problem-ids="topology.problemIds" @problems="overview?.showRelated($event)"
      @select-entity="choose" @hops="selection.hops = $event" @task="inspectTask" />
    <FormalOperations :history="hostHistory" :health="currentHealth" :settings="settingsCurrent ? settingsData : null" :now="display.now.value" />
    <CollectionTasks formal topology :graph="topology" :lane-filter="laneFilter" :open-task="openTask" @clear-lane="laneFilter = null"
      @select-lane="locateLane" :lanes="taskList.rows" :unconnected="healthData ? taskList.unconnected : undefined"
      :job-versions="jobVersions" :collectors="healthData?.collectors" :historical="!!healthData && !currentHealth"
      :formal-history="currentHealth?.collectors.formal_reference_history" review-purchase-notices
      @purchase-review-committed="refresh">
      <template #calendar-details="{ active }">
        <CalendarStatus v-if="active" :path="settingsPath + '?calendar=1'" />
      </template>
    </CollectionTasks>
    <BackupStatus formal @history="timelinePanel?.showEvents()" :formal-evidence="currentHealth?.formal_backup" />
  </div>
</template>

<style scoped>
.admin-monitor {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
  width: 100%;
  min-width: 0;
}
</style>
