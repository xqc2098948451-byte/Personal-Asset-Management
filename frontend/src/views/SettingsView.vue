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
import { amount } from '../features/read/format'
import { healthData, settingsData, readSystem } from '../features/settings/contracts'
import { fundChecksData } from '../features/settings/fund-checks'
import { monitorProblems, problemGroups } from '../features/settings/problem-first'
import { todayProblems } from '../features/settings/today'
import type { MonitorProblem as Problem } from '../features/settings/problem-first'
import MonitorProblem from '../features/settings/MonitorProblem.vue'
import CollectionTasks from '../features/settings/CollectionTasks.vue'
import MonitorDiagnostics from '../features/settings/MonitorDiagnostics.vue'
import PendingChecks from '../features/settings/PendingChecks.vue'
import CalendarStatus from '../features/settings/CalendarStatus.vue'
import type { CalendarMonitorState } from '../features/settings/calendar'
import { calendarReason } from '../features/settings/calendar'
import { when, present, operationalReason } from '../features/settings/format'
const props = defineProps<{ transport?: ReadTransport }>()
const client = props.transport ?? api
const display = useDisplaySnapshotReader(client)
const health = useResource(() => display.read('/api/v1/system/health/', raw => readSystem(raw, healthData)), { key: 'monitor:health', transport: client, freshForMs: 0 })
const settings = useResource(() => display.read('/api/v1/system/settings/', raw => readSystem(raw, settingsData)), { key: 'monitor:settings', transport: client, freshForMs: 0 })
const risk = useResource(() => display.read('/api/v1/risk/', raw => readEnvelope(raw, 'risk-goal-read-v1', currentData)), { key: 'monitor:risk', transport: client, freshForMs: 0 })
const checks = useResource(() => display.read('/api/v1/system/fund-checks/', raw => readSystem(raw, fundChecksData)), { key: 'monitor:fund-checks', transport: client, freshForMs: 0 })
const stale = computed(() => ['/api/v1/system/health/', '/api/v1/system/settings/', '/api/v1/risk/', '/api/v1/system/fund-checks/'].some(path => display.metadata.has(path) && !display.current(path)))
const h = computed(() => health.value.value), s = computed(() => settings.value.value)
const healthCurrent = computed(() => !health.error.value && display.current('/api/v1/system/health/'))
const currentHealth = computed(() => healthCurrent.value ? h.value : null)
const calendarStatus = ref<InstanceType<typeof CalendarStatus> | null>(null)
const calendarState = ref<CalendarMonitorState>({ status: 'UNKNOWN', reason: 'CALENDAR_STATUS_UNAVAILABLE', checkedAt: null })
const current = computed(() => monitorProblems({ health: health.error.value || !display.current('/api/v1/system/health/') ? null : h.value,
  settings: settings.error.value || !display.current('/api/v1/system/settings/') ? null : s.value,
  risk: risk.error.value || !display.current('/api/v1/risk/') ? null : risk.value.value?.data,
  receivedAt: health.receivedAt.value, riskCheckedAt: risk.value.value?.calculated_at ?? null,
  checks: checks.error.value || !display.current('/api/v1/system/fund-checks/') ? null : checks.value.value }))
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
  { key: 'settings', title: '允许设置读取失败', resource: settings }, { key: 'risk', title: '估值与规则依据读取失败', resource: risk },
  { key: 'checks', title: '基金核验资料读取失败', resource: checks }]).filter(row => row.resource.error.value).map(row => ({
    id: `read:${row.key}`, root: `read:${row.key}`, kind: '无法判断' as const, title: row.title,
    source: '监控读取', impact: '本次读取未成功，上次记录仅作历史依据，不能代表当前正常。', reason: null,
    checkedAt: null, businessDate: null, nextCheck: null, lastSuccess: row.resource.receivedAt.value, technical: [row.key],
  })))
const stopProblem = computed<Problem | null>(() => !healthCurrent.value && (h.value?.runtime_observation?.stop_requested === true || h.value?.runtime_observation?.status === 'STOP_REQUIRED') ? {
  id: 'display-stop', root: 'display-stop', kind: '运行异常', title: '已发现保护性停止，需核实恢复情况',
  source: '独立巡检', impact: '网页或采集任务可能受保护机制限制；后台展示更新不会撤销停止标记。',
  reason: 'STOP_REQUESTED', checkedAt: display.metadata.get('/api/v1/system/health/')?.safety_checked_at ?? health.receivedAt.value,
  businessDate: null, nextCheck: null, lastSuccess: null, technical: ['STOP_REQUESTED'],
} : null)
const problems = computed(() => todayProblems([...current.value.problems.filter(row => !(health.error.value && row.id === 'runtime-observation')),
  ...(stopProblem.value ? [stopProblem.value] : []), ...(calendarProblem.value ? [calendarProblem.value] : []), ...readFailures.value], currentHealth.value))
// Recorded task identities and inspection times survive expiry. Current conclusions stay gated.
const taskLanes = computed(() => h.value?.collectors.lanes ?? [])
const recordedDay = computed(() => taskLanes.value.find(lane => lane.today)?.today)
const dayObservation = computed(() => healthCurrent.value ? recordedDay.value : null)
const groups = computed(() => problemGroups(problems.value))
const pendingFundChecks = computed(() => problems.value.filter(row => row.check).length)
const pending = computed(() => current.value.pending.filter(row => row.section === 'pending'))
const disabledChecks = computed(() => current.value.pending.filter(row => row.section === 'disabled'))
const pendingComplete = computed(() => !!currentHealth.value && !!currentSettings.value && !!risk.value.value
  && !risk.error.value && display.current('/api/v1/risk/'))
const checksCurrent = computed(() => !!checks.value.value && !checks.error.value && display.current('/api/v1/system/fund-checks/'))
const busy = computed(() => health.busy.value || settings.busy.value || risk.busy.value || checks.busy.value)
const unavailable = computed(() => stale.value || !!readFailures.value.length || !h.value || !checks.value.value || !risk.value.value ||
  !h.value.collectors.lanes?.length || h.value.collectors.lanes.some(lane => !lane.today || lane.today.phase === 'UNKNOWN'))
const summaryTitle = computed(() => health.busy.value && !display.metadata.has('/api/v1/system/health/') ? '正在核对当前运行状态' : unavailable.value ? '当前运行状态无法判断' : problems.value.length ? `有 ${problems.value.length} 项需要关注` : '当前已核实的项目运行正常')
const observation = computed(() => currentHealth.value?.runtime_observation)
const observed = computed(() => !!observation.value && !observation.value.reason)
const currentSettings = computed(() => settings.error.value || !display.current('/api/v1/system/settings/') ? null : s.value)
const web = computed(() => observed.value && observation.value?.units.find(row => row.unit === 'pam-web.service'))
const webStatus = computed(() => {
  const unit = web.value
  if (!unit) return '无法判断'
  if (unit.failed === true || unit.active === false) return '需要核对'
  return unit.active === true && unit.failed === false ? '服务可用' : '无法判断'
})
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
const bytes = (value: number | null | undefined) => value == null ? '未提供' : value >= 1024 ** 3 ? `${(value / 1024 ** 3).toFixed(2)} GB` : `${(value / 1024 ** 2).toFixed(2)} MB`
const unitName = (name: string) => ({ 'pam-web.service': '网页服务', 'pam-caddy.service': 'HTTPS 入口', 'pam-scheduler.service': '调度服务',
  'pam-storage-guard.timer': '存储保护', 'pam-trial-monitor.timer': '独立巡检', 'pam-test-expiry.timer': '到期保护',
  'pam-trial-backup-check.timer': '备份检查计划', 'pam-intraday-reference.timer': '盘中行情计划' } as Record<string, string>)[name] ?? name
const issueDrawer = ref<HTMLDialogElement | null>(null)
function dismissIssueBackdrop(event: MouseEvent) {
  const drawer = issueDrawer.value
  if (drawer && event.clientX < drawer.getBoundingClientRect().left) drawer.close()
}
const diagnosticTabs = [
  { key: 'runtime', title: '系统运行' }, { key: 'sources', title: '基金与行情' },
  { key: 'backup', title: '备份与恢复' }, { key: 'accounts', title: '待核对事项' },
] as const
const diagnostic = ref<typeof diagnosticTabs[number]['key']>('runtime')
function navigateDiagnostics(event: KeyboardEvent) {
  const index = diagnosticTabs.findIndex(tab => tab.key === diagnostic.value)
  const last = diagnosticTabs.length - 1
  const destinations: Partial<Record<string, number>> = {
    ArrowLeft: (index + last) % diagnosticTabs.length, ArrowRight: (index + 1) % diagnosticTabs.length,
    Home: 0, End: last,
  }
  const next = destinations[event.key]
  if (next === undefined) return
  event.preventDefault()
  diagnostic.value = diagnosticTabs[next]!.key
  const tablist = event.currentTarget as HTMLElement
  tablist.querySelector<HTMLElement>(`#diagnosis-tab-${diagnostic.value}`)?.focus()
}
async function refresh() { await Promise.allSettled([health.refresh(), settings.refresh(), risk.refresh(), checks.refresh()]) }
async function recheck() { await Promise.allSettled([refresh(), calendarStatus.value?.refresh()]) }
useAutoRefresh(health.refresh, () => health.busy.value, 10_000)
useAutoRefresh(async () => { await Promise.allSettled([settings.refresh(), risk.refresh(), checks.refresh()]) },
  () => settings.busy.value || risk.busy.value || checks.busy.value, 45_000)
</script>
<template>
  <div class="read-page settings-page monitor-page">
    <h1 class="monitor-sr">系统监控</h1>
    <div class="monitor-dateline"><span>检查日 <time>{{ inspectionDay ?? '—' }}</time></span>
      <small v-if="stale" role="status" data-snapshot-stale :title="!healthCurrent ? '健康快照上次生成 ' + when(display.metadata.get('/api/v1/system/health/')?.generated_at) : undefined">部分快照待更新 · 上次记录仅供参考</small>
    </div>
    <section class="monitor-summary" data-monitor-summary aria-label="运行概况">
      <div class="monitor-stats">
        <div><span>调度与租约</span><strong>{{ schedulerLabel }}</strong></div>
        <div><span>数据库</span><strong>{{ dbLabel }}</strong></div>
        <div><span id="issue-count-label">待处理异常</span><button class="issue-count" type="button" data-open-problems aria-haspopup="dialog" aria-controls="monitor-problems" aria-labelledby="issue-count-label issue-count-value" @click="issueDrawer?.showModal()"><strong id="issue-count-value">{{ unavailable ? (problems.length ? `已知 ${problems.length} 项` : '待核验') : `${problems.length} 项` }}</strong></button></div>
        <div><span>最近检查（北京）</span><strong>{{ inspectedAt ? when(inspectedAt).slice(11,19) : '—' }}</strong></div>
      </div>
      <span class="monitor-sr">{{ summaryTitle }}</span>
      <p v-if="h?.runtime_observation?.stop_requested || h?.runtime_observation?.status === 'STOP_REQUIRED'" class="stop-notice" role="alert">已发现保护性停止，需核实恢复情况。</p>
      <div class="monitor-feedback" aria-label="系统健康读取反馈"><ResourceFeedback :busy="health.busy.value" :error="health.error.value" :has-value="!!h" :received-at="health.receivedAt.value" @retry="health.refresh" /></div>
      <div aria-label="允许设置读取反馈"><ResourceFeedback :busy="settings.busy.value" :error="settings.error.value" :has-value="!!s" :received-at="settings.receivedAt.value" @retry="settings.refresh" /></div>
      <ResourceFeedback :busy="risk.busy.value" :error="risk.error.value" :has-value="!!risk.value.value" :received-at="risk.receivedAt.value" @retry="risk.refresh" />
      <ResourceFeedback :busy="checks.busy.value" :error="checks.error.value" :has-value="!!checks.value.value" :received-at="checks.receivedAt.value" @retry="checks.refresh" />
    </section>
    <dialog ref="issueDrawer" class="monitor-issues" id="monitor-problems" data-current-problems aria-label="当前运行问题" @click.self="dismissIssueBackdrop">
      <header class="issue-heading"><h2>待处理异常</h2>
        <button class="drawer-close" type="button" aria-label="关闭异常详情" autofocus @click="issueDrawer?.close()">×</button></header>
      <p class="read-note" data-monitor-day>{{ dayObservation ? `${dayObservation.date}（北京时间） · 评估 ${when(dayObservation.evaluated_at)}` : '当天窗口依据尚未取得' }}</p>
      <p v-if="!problems.length" class="read-empty">{{ busy ? '正在读取监控资料…' : unavailable ? '尚未取得完整监控资料，请重新读取。' : '当前没有需要关注的问题。' }}</p>
      <div v-for="category in groups" :key="category.kind" class="monitor-category"><h3>{{ category.kind }} <span>{{ category.count }} 项</span></h3>
        <MonitorProblem v-for="problem in category.rows" :key="problem.id" :problem="problem" />
      </div>
      <button v-if="unavailable || problems.length" type="button" data-monitor-refresh :disabled="busy" @click="recheck">{{ busy ? '正在读取' : '重新读取' }}</button>
    </dialog>
    <CollectionTasks :lanes="taskLanes" :collectors="h?.collectors" :historical="!healthCurrent && !!taskLanes.length" />
    <section class="monitor-diagnostics" data-monitor-diagnostics aria-labelledby="diagnostics-title">
      <header class="diagnostics-header">
        <h2 id="diagnostics-title">运行诊断</h2>
        <div class="diagnostic-tabs" role="tablist" aria-label="运行诊断" @keydown="navigateDiagnostics">
          <button v-for="tab in diagnosticTabs" :id="`diagnosis-tab-${tab.key}`" :key="tab.key" type="button" role="tab"
            :aria-selected="diagnostic === tab.key" :aria-controls="`diagnosis-${tab.key}`" :tabindex="diagnostic === tab.key ? 0 : -1"
            @click="diagnostic = tab.key">{{ tab.title }}</button>
        </div>
      </header>
      <div id="diagnosis-runtime" class="support-body" role="tabpanel" aria-labelledby="diagnosis-tab-runtime"
        :hidden="diagnostic !== 'runtime'" tabindex="0">
        <h3 class="topic-title">服务状态</h3>
        <p v-if="!observed" class="status-note">最近一次巡检尚未核实，部分服务状态待确认。</p>
        <dl class="runtime-grid">
          <div><dt>网站访问</dt><dd>{{ webStatus }}</dd><dd class="fact-note">HTTPS 加密连接{{ observed && observation?.tls_alive === 'ALIVE' ? '可用' : '待核实' }}</dd></div>
          <div><dt>后台任务与数据</dt><dd>调度器：{{ schedulerState === 'HEALTHY' ? '正常' : schedulerLabel }} · 数据库：{{ currentHealth ? dbLabel : '待核验' }}</dd><dd class="fact-note">后台最近响应 {{ when(h?.scheduler.observed_at) }}</dd></div>
          <div><dt>运行保护</dt><dd>{{ observation?.stop_requested === true ? '保护性停止已触发' : observation?.status === 'STOP_REQUIRED' ? '已达到保护性停止条件，等待确认' : observed && observation?.stop_requested === false ? '未发现停止标记' : '停止状态未知' }}</dd><dd class="fact-note">最近巡检 {{ when(observation?.sampled_at) }}</dd></div>
        </dl>
        <details class="monitor-inline"><summary>查看服务与资源明细</summary>
          <dl class="fact-list"><dt>应用内存 / 限额</dt><dd>{{ bytes(observed ? observation?.memory_bytes : null) }} / {{ bytes(observed ? observation?.memory_limit_bytes : null) }}</dd>
            <dt>磁盘可用空间</dt><dd>{{ bytes(observed ? observation?.free_disk_bytes : null) }}</dd>
            <dt>网站证书到期时间</dt><dd>{{ when(observed ? observation?.tls_not_after : null) }}</dd>
            <dt>数据库完整性检查</dt><dd>{{ observed && observation ? { PASSED: '通过', FAILED: '失败', INCOMPLETE: '未完成', UNKNOWN: '待核实' }[observation.database_integrity] : '待核实' }}</dd>
            <dt>资源限额</dt><dd>{{ observed && observation?.quota_verified === true ? '已核实' : '待核实' }}</dd></dl>
          <div v-if="observed && observation?.units.length" class="table-scroll" tabindex="0"><table><thead><tr><th>服务</th><th>运行状态</th><th>故障记录</th><th>重启次数</th></tr></thead><tbody><tr v-for="unit in observation.units" :key="unit.unit"><th scope="row">{{ unitName(unit.unit) }}</th><td>{{ unit.active === null ? '未知' : unit.active ? '运行中' : '未运行' }}</td><td>{{ unit.failed === null ? '未知' : unit.failed ? '有' : '无' }}</td><td>{{ present(unit.restarts) }}</td></tr></tbody></table></div>
        </details>
        <MonitorDiagnostics :h="currentHealth" :s="currentSettings" :health-busy="health.busy.value" :scheduler-state="schedulerState" section="runtime" />
      </div>
      <div id="diagnosis-sources" class="support-body" role="tabpanel" aria-labelledby="diagnosis-tab-sources"
        :hidden="diagnostic !== 'sources'" tabindex="0">
        <h3 class="topic-title">定投申请安排</h3>
        <div v-if="checks.value.value">
          <p v-if="!checksCurrent" class="status-note">以下是上次记录，当前申请日期待核实。</p>
          <div v-if="checks.value.value.upcoming.length" class="table-scroll" tabindex="0" aria-label="预计定投安排"><table><thead><tr><th>基金</th><th class="numeric">计划金额</th><th>预计申请日</th><th>预计确认日</th><th>申购费</th></tr></thead><tbody>
            <tr v-for="plan in checks.value.value.upcoming" :key="plan.plan_id"><th scope="row">{{ plan.fund_code }}</th><td class="numeric">{{ amount(plan.amount, 'CNY', 2) }}</td><td>{{ plan.confirmation?.application_date ?? '待核实' }}</td><td>{{ plan.confirmation?.expected_confirmation_date ?? '待核实' }}</td><td>{{ plan.fee_status === 'FEE_CONFIRMED' ? '已确认' : '待核实' }}</td></tr>
          </tbody></table></div><p v-else class="read-note">{{ checksCurrent ? '当前没有预计申请记录。' : '上次未记录预计申请。' }}</p>
          <p v-if="checks.value.value.upcoming.length" class="fact-note">日期按基金开放日推算，实际申请和到账以确认记录为准。</p>
          <h3 class="topic-title secondary-title">持仓核对</h3>
          <p class="read-note">已保存 {{ checks.value.value.rows.length }} 条月度核验记录。</p>
          <button v-if="pendingFundChecks" type="button" aria-haspopup="dialog" aria-controls="monitor-problems"
            @click="issueDrawer?.showModal()">查看待处理异常（持仓核对 {{ pendingFundChecks }} 项）</button>
        </div>
        <p v-else class="status-note">基金核验资料尚未取得，暂时无法查看申请安排。</p>
        <MonitorDiagnostics :h="currentHealth" :s="currentSettings" :health-busy="health.busy.value" section="sources" />
      </div>
      <div id="diagnosis-backup" class="support-body" role="tabpanel" aria-labelledby="diagnosis-tab-backup"
        :hidden="diagnostic !== 'backup'" tabindex="0">
        <h3 class="topic-title">数据备份情况</h3>
        <dl class="runtime-grid">
          <div><dt>本机备份</dt><dd>{{ !observed ? '状态未知' : observation?.backup?.daily_status === 'CURRENT' ? '本轮已备份' : observation?.backup?.daily_status === 'FAILED' ? '本轮备份失败' : '本轮备份待核实' }}</dd><dd class="fact-note">最近账户备份记录 {{ when(currentHealth?.backup_restore.last_backup?.finished_at) }}</dd></div>
          <div><dt>能否从备份恢复</dt><dd>{{ !observed ? '状态未知' : observation?.backup?.restore_status === 'VERIFIED' ? '已验证本机恢复' : observation?.backup?.restore_status === 'FAILED' ? '恢复测试失败' : '恢复测试待核实' }}</dd><dd class="fact-note">最近加密恢复验证 {{ when(observed ? observation?.backup?.last_encrypted_restore_at : null) }}</dd></div>
          <div><dt>独立副本</dt><dd>尚未取得交付证明</dd><dd class="fact-note">用于本机不可用时恢复数据</dd></div>
        </dl>
        <MonitorDiagnostics :h="currentHealth" :s="currentSettings" :health-busy="health.busy.value" section="backup" />
      </div>
      <div id="diagnosis-accounts" class="support-body" role="tabpanel" aria-labelledby="diagnosis-tab-accounts"
        :hidden="diagnostic !== 'accounts'" tabindex="0">
        <PendingChecks :rows="pending" :complete="pendingComplete" />
        <h3 class="topic-title secondary-title">日历与账户记录</h3>
        <p v-if="calendarState.status === 'PARTIAL' && !calendarState.currentUnknown?.length" class="read-note">未来交易日历待补齐。{{ calendarState.futureYears?.length ? `待核验年份 ${[...new Set(calendarState.futureYears)].join('、')}` : '' }}</p>
        <p v-if="calendarState.status === 'DISABLED'" class="read-note">交易日历 · {{ calendarReason(calendarState.reason) }}</p>
        <CalendarStatus ref="calendarStatus" :transport="client" @status-change="calendarState = $event" />
        <MonitorDiagnostics :h="currentHealth" :s="currentSettings" :health-busy="health.busy.value" section="accounts" />
        <details class="monitor-inline" data-disabled-checks><summary>已停用的项目</summary>
          <p v-if="!disabledChecks.some(row => row.id === 'confirmed:SOURCE03')" class="read-note">官方直销资格采集已关闭。</p>
          <p v-for="row in disabledChecks" :key="row.id" class="read-note">{{ row.id === 'confirmed:SOURCE03' ? '官方直销资格采集已关闭' : row.source }} · {{ operationalReason(row.detail) }}</p>
        </details>
      </div>
      <details v-if="!healthCurrent && h" :key="diagnostic" class="monitor-inline" data-old-snapshot>
        <summary>上次展示快照 · 仅供参考</summary>
        <p class="read-note">上次生成 {{ when(display.metadata.get('/api/v1/system/health/')?.generated_at) }}，以下记录仅供核对。</p>
        <MonitorDiagnostics :h="h" :s="s" :health-busy="false" :section="diagnostic" />
      </details>
    </section>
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
.issue-heading, .diagnostics-header { display:flex; align-items:center; justify-content:space-between; gap:12px 24px; }
.issue-heading h2 { margin:0; font-size:20px; }
.issue-heading .drawer-close { flex-shrink:0; width:34px; height:34px; padding:0; font:24px/1 "Segoe UI", sans-serif; }
.monitor-category { margin:16px 0; }
.monitor-category > h3 { margin:0; padding:6px 8px; background:var(--pam-paper); font-size:13px; }
.monitor-category > h3 span { font-size:12px; color:var(--pam-muted); font-weight:400; margin-left:8px; }
.monitor-diagnostics { margin-top:22px; border-top:1px solid var(--pam-border); }
.diagnostics-header { display:block; padding:18px 0 0; }
.diagnostics-header h2 { margin:0 0 12px; font-size:17px; }
.diagnostic-tabs { display:flex; flex-wrap:wrap; gap:3px; width:fit-content; max-width:100%; padding:3px; border-radius:6px; background:var(--pam-paper); }
.diagnostic-tabs button { min-height:32px; padding:4px 13px; border:1px solid transparent; border-radius:4px; background:transparent; color:var(--pam-muted); font:inherit; font-size:13px; }
.diagnostic-tabs button[aria-selected=true] { color:var(--pam-ink); font-weight:650; border-color:var(--pam-border); background:var(--pam-surface); }
.support-body { min-width:0; padding:18px 0 8px; font-size:13px; overflow-wrap:anywhere; }
.support-body :deep(.common-card) { background:transparent; box-shadow:none; border:0; padding:0; border-radius:0; }
.support-body :deep(.collapsible-section), .monitor-inline { margin:0; border-top:1px solid var(--pam-border); }
.support-body :deep(.collapsible-section > summary), .monitor-inline > summary { padding:10px 0; font-size:13px; cursor:pointer; }
.support-body :deep(.collapsible-section > summary h2) { font-size:13px; }
.topic-title { margin:0 0 10px; font-size:15px; font-weight:650; }.secondary-title { margin-top:22px; }
.status-note { margin:8px 0 12px; padding:7px 12px; border-left:2px solid #9a8158; background:var(--pam-paper); line-height:1.6; }
.runtime-grid { margin:0 0 16px; }
.runtime-grid > div { display:grid; grid-template-columns:minmax(7rem,.7fr) minmax(9rem,1fr) minmax(12rem,1.35fr); gap:4px 12px; align-items:baseline; border-bottom:1px solid var(--pam-border); padding:10px 0; }
.runtime-grid dt { font-weight:550; }.runtime-grid dd { margin:0; }
.fact-note { color:var(--pam-muted); font-size:12px; line-height:1.6; }
.support-body table { min-width: 650px; }.support-body small { display: block; }
@media(max-width: 650px) {
  .monitor-stats { grid-template-columns: 1fr 1fr; gap: 12px; padding:3px 0 12px; }
  .monitor-stats > div { padding:0 0 0 8px; }
  .monitor-stats > div:nth-child(3) { border:0; padding-left:0; }
  .monitor-dateline { margin-bottom:12px; }
  .diagnostic-tabs { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); width:100%; box-sizing:border-box; }
  .runtime-grid > div { grid-template-columns:minmax(6rem,.7fr) minmax(0,1.3fr); gap:2px 10px; }
  .runtime-grid .fact-note { grid-column:2; }
  .monitor-issues { padding:16px; }
}
</style>
