<script setup lang="ts">
import { computed } from 'vue'
import { api } from '../api/client'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { useDisplaySnapshotReader } from '../features/read/display-snapshot'
import { label } from '../features/read/format'
import { useResource } from '../features/read/resource'
import BackupStatus from '../features/settings/BackupStatus.vue'
import CollectionTasks from '../features/settings/CollectionTasks.vue'
import MonitorOverview from '../features/settings/MonitorOverview.vue'
import { adminHealthData, adminSettingsData, readSystem } from '../features/settings/contracts'
import { operationalReason, present, when } from '../features/settings/format'
import { collectionImpact, monitorEvidence, monitorLanes, type MonitorProblem } from '../features/settings/problem-first'
import { todayProblems } from '../features/settings/today'

const healthPath = '/api/v1/system/health/'
const settingsPath = '/api/v1/system/settings/'
const display = useDisplaySnapshotReader(api)
const readOptions = { retainErrorWhileRefreshing: true }
const health = useResource(() => display.read(healthPath, raw => readSystem(raw, adminHealthData)), undefined, readOptions)
const settings = useResource(() => display.read(settingsPath, raw => readSystem(raw, adminSettingsData)), undefined, readOptions)
const healthData = health.value
const settingsData = settings.value
const currentHealth = computed(() => !health.error.value && display.current(healthPath) ? healthData.value : null)
const settingsCurrent = computed(() => !settings.error.value && display.current(settingsPath))
const historical = computed(() => (!!healthData.value && !currentHealth.value) || (!!settingsData.value && !settingsCurrent.value))
const busy = computed(() => health.busy.value || settings.busy.value)
const taskLanes = computed(() => monitorLanes(healthData.value?.collectors))
const inspectedAt = computed(() => healthData.value?.scheduler.observed_at ?? health.receivedAt.value)
const inspectionDay = computed(() => inspectedAt.value ? when(inspectedAt.value).slice(0, 10) : null)
const jobVersions = computed(() => new Map(settingsData.value?.data_versions.job_config_versions.map(row => [row.job_key, row.version])))
const jobName = (key: string) => key === 'formal-account-refresh' ? '账号估值与展示更新' : key

const schedulerState = computed(() => {
  const scheduler = currentHealth.value?.scheduler
  if (!scheduler || scheduler.status !== 'HEALTHY') return scheduler?.status ?? 'UNKNOWN'
  const observed = Date.parse(scheduler.observed_at ?? '')
  const expires = Date.parse(scheduler.lease_expires_at ?? '')
  const now = display.now.value
  return observed <= now && now < Math.min(expires, observed + scheduler.heartbeat_deadline_seconds * 1000)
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
      checkedAt: null, businessDate: null, lastSuccess: null, nextCheck: null, technical: [], ...details })
  }
  if (health.error.value) add('read:health', '无法判断', '运行状态读取失败', '调度、数据库和任务状态暂待核对。')
  if (settings.error.value) add('read:settings', '无法判断', '运行配置读取失败', '数据代次和版本记录暂待核对。')
  const data = currentHealth.value
  if (!data) return rows

  const { database, scheduler, collectors } = data
  if (database.status !== 'HEALTHY' || database.schema.status !== 'HEALTHY')
    add('database', '运行异常', '数据库需核对', '数据库读取或结构状态尚未通过核验。', {
      reason: database.reason ?? database.schema.reason, checkedAt: health.receivedAt.value,
    })
  if (schedulerState.value !== 'HEALTHY')
    add('scheduler', schedulerState.value === 'DEGRADED' ? '运行异常' : '无法判断', '调度与租约需核对',
      '当前调度心跳或租约尚未通过核验。', { reason: scheduler.reason, checkedAt: scheduler.observed_at })
  for (const job of collectors.jobs) {
    if (!job.enabled || job.status !== 'FAILED') continue
    add('job:' + job.job_id, '运行异常', jobName(job.job_key) + '运行失败', '该任务暂未完成本轮运行。', {
      reason: job.error_category ?? job.reason, checkedAt: job.last_attempt_at,
      lastSuccess: job.last_success_at, technical: [job.job_key],
    })
  }
  for (const { root, evidence } of monitorEvidence(collectors)) {
    if (evidence.status !== 'FAILED') continue
    add('lane:' + evidence.lane, '采集异常', evidence.name + '检查失败', collectionImpact(root), {
      root, source: evidence.name, reason: evidence.reason, checkedAt: evidence.checked_at,
      businessDate: evidence.business_date, nextCheck: evidence.today?.next_start ?? evidence.next_slot,
      component: evidence.source_checks ? evidence.lane : undefined, today: evidence.today ?? undefined,
      technical: [evidence.lane],
    })
  }
  return todayProblems(rows, data)
})

const unavailable = computed(() => !currentHealth.value || !settingsCurrent.value)
const summary = computed(() => unavailable.value ? '当前运行资料待核验'
  : problems.value.length ? problems.value.length + ' 项需要关注' : '已读取的运行状态未发现异常')

async function refresh() {
  await Promise.all([health.refresh(), settings.refresh()])
}
useAutoRefresh(health.refresh, () => health.busy.value, 10_000)
useAutoRefresh(settings.refresh, () => settings.busy.value, 45_000)
</script>

<template>
  <div class="read-page admin-monitor">
    <MonitorOverview :inspection-day="inspectionDay" :inspected-at="inspectedAt" :scheduler-label="schedulerLabel"
      :database-label="databaseLabel" :problems="problems" :unavailable="unavailable" :busy="busy" :summary="summary"
      :stale-message="historical ? '部分状态待更新 · 上次记录仅供参考' : undefined"
      :problem-note="currentHealth ? '正式环境 · 最近读取 ' + when(health.receivedAt.value) : '当前运行状态待重新读取'"
      formal refresh-button @recheck="refresh">
      <ResourceFeedback :busy="health.busy.value" :error="health.error.value" :has-value="!!healthData"
        :received-at="health.receivedAt.value" @retry="health.refresh" />
    </MonitorOverview>

    <CollectionTasks formal :lanes="taskLanes" :collectors="healthData?.collectors" :historical="!currentHealth"
      :empty-label="currentHealth ? '正式环境尚无采集排期回执。' : '采集排期待核验。'" />
    <p v-if="currentHealth?.market_refresh?.last_success_data_date" class="read-note">
      最近已接纳行情数据日期 {{ currentHealth.market_refresh.last_success_data_date }}
    </p>

    <section class="system-section" aria-labelledby="admin-jobs-title">
      <h2 id="admin-jobs-title">后台任务</h2>
      <p v-if="!healthData?.collectors.jobs.length" class="read-note">
        {{ currentHealth ? '当前没有已登记的后台任务。' : '后台任务待核验。' }}
      </p>
      <div v-else class="table-scroll" tabindex="0" aria-label="后台任务列表">
        <table>
          <thead><tr>
            <th scope="col">任务</th><th scope="col">{{ currentHealth ? '最近状态' : '上次状态' }}</th>
            <th scope="col">最近尝试（北京）</th><th scope="col">最近成功（北京）</th><th scope="col">配置版本</th>
          </tr></thead>
          <tbody>
            <tr v-for="job in healthData.collectors.jobs" :key="job.job_id">
              <th scope="row">{{ jobName(job.job_key) }}</th>
              <td>{{ job.enabled ? label(job.status) : '已停用' }}
                <small v-if="job.enabled && (job.error_category || job.reason)">{{ operationalReason(job.error_category ?? job.reason) }}</small>
              </td>
              <td>{{ job.last_attempt_at ? when(job.last_attempt_at).slice(0, 19) : '—' }}</td>
              <td>{{ job.last_success_at ? when(job.last_success_at).slice(0, 19) : '—' }}</td>
              <td>{{ present(jobVersions.get(job.job_key)) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <BackupStatus formal />

    <section class="system-section" aria-labelledby="admin-settings-title">
      <h2 id="admin-settings-title">运行配置</h2>
      <ResourceFeedback :busy="settings.busy.value" :error="settings.error.value" :has-value="!!settingsData"
        :received-at="settings.receivedAt.value" @retry="settings.refresh" />
      <dl v-if="settingsData || healthData" class="system-facts">
        <div v-if="settingsData"><dt>系统数据代次</dt><dd>{{ present(settingsData.data_versions.system_data_generation) }}</dd></div>
        <div v-if="settingsData"><dt>行情数据代次</dt><dd>{{ present(settingsData.data_versions.market_data_generation) }}</dd></div>
        <div v-if="settingsData">
          <dt>最近发布</dt><dd>{{ settingsData.software_release.release_ref ?? '未登记' }}</dd>
          <dd v-if="settingsData.software_release.occurred_at">{{ when(settingsData.software_release.occurred_at) }}</dd>
        </div>
        <div v-if="healthData"><dt>数据库结构</dt><dd>{{ label(healthData.database.schema.status) }}</dd></div>
        <div v-if="healthData"><dt>调度代次</dt><dd>{{ present(healthData.scheduler.generation) }}</dd></div>
        <div v-if="healthData"><dt>租约到期</dt><dd>{{ when(healthData.scheduler.lease_expires_at) }}</dd></div>
      </dl>
    </section>
  </div>
</template>

<style scoped>
.admin-monitor { display:block; width:100%; min-width:0; }
.system-section { margin-top:18px; padding:18px 0 8px; border-top:1px solid var(--pam-border); min-width:0; }
.system-section h2 { margin:0 0 14px; font-size:16px; font-weight:650; }
.system-facts { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%, 160px),1fr)); gap:12px; margin:0; }
.system-facts div { padding:0 12px; border-left:1px solid var(--pam-border); min-width:0; }
.system-facts dt, td small { color:var(--pam-muted); font-size:12px; }
.system-facts dd { margin:4px 0 0; overflow-wrap:anywhere; }
table { margin:0; min-width:510px; }
td small { display:block; margin-top:3px; }
</style>
