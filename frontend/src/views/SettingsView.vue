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
  receivedAt: health.receivedAt.value,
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
const pending = computed(() => current.value.pending)
const busy = computed(() => health.busy.value || settings.busy.value || risk.busy.value || checks.busy.value)
const unavailable = computed(() => stale.value || !!readFailures.value.length || !h.value || !checks.value.value || !risk.value.value ||
  !h.value.collectors.lanes?.length || h.value.collectors.lanes.some(lane => !lane.today || lane.today.phase === 'UNKNOWN'))
const summaryTitle = computed(() => health.busy.value && !display.metadata.has('/api/v1/system/health/') ? '正在核对当前运行状态' : unavailable.value ? '当前运行状态无法判断' : problems.value.length ? `有 ${problems.value.length} 项需要关注` : '当前已核实的项目运行正常')
const observation = computed(() => currentHealth.value?.runtime_observation)
const observed = computed(() => !!observation.value && !observation.value.reason)
const currentSettings = computed(() => settings.error.value || !display.current('/api/v1/system/settings/') ? null : s.value)
const web = computed(() => observed.value && observation.value?.units.find(row => row.unit === 'pam-web.service'))
const webStatus = computed(() => !web.value || web.value.active === null ? '无法判断' : web.value.active && !web.value.failed ? '服务可用' : '需要核对')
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
  { key: 'runtime', title: '系统运行' }, { key: 'sources', title: '基金与数据源' },
  { key: 'backup', title: '备份与恢复' }, { key: 'accounts', title: '配置与交付' },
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
        <p v-if="!observed" class="read-note">独立巡检未取得当前有效记录。下列未核实项保留未知。</p>
        <div class="runtime-grid"><article><h3>网页与 HTTPS</h3><p>{{ webStatus }} · HTTPS {{ observed && observation?.tls_alive === 'ALIVE' ? '可连接' : '无法判断' }}</p><small>证书到期：{{ when(observed ? observation?.tls_not_after : null) }}</small></article>
          <article><h3>调度与数据库</h3><p>调度器：{{ schedulerState === 'HEALTHY' ? '正常' : schedulerLabel }} · 数据库：{{ !currentHealth ? '无法判断' : h?.database.status === 'HEALTHY' ? '可读取' : '无法判断' }}</p><small>已观察心跳：{{ when(h?.scheduler.observed_at) }}</small></article>
          <article><h3>应用资源</h3><p>内存 {{ bytes(observed ? observation?.memory_bytes : null) }} / {{ bytes(observed ? observation?.memory_limit_bytes : null) }}</p><small>磁盘可用：{{ bytes(observed ? observation?.free_disk_bytes : null) }} · 内存上限为应用限额</small></article>
          <article><h3>运行保护</h3><p>{{ observation?.stop_requested === true ? '保护性停止已触发' : observation?.stop_requested === false ? '未发现停止标记' : '停止状态未知' }}</p><small>独立巡检时间：{{ when(observation?.sampled_at) }}</small></article></div>
        <details class="monitor-inline"><summary>服务与运行依据</summary><div class="table-scroll" tabindex="0"><table><thead><tr><th>服务</th><th>活动状态</th><th>失败状态</th><th>重启次数</th></tr></thead><tbody><tr v-for="unit in observation?.units ?? []" :key="unit.unit"><th scope="row">{{ unitName(unit.unit) }}</th><td>{{ unit.active === null ? '未知' : unit.active ? '活动' : '未活动' }}</td><td>{{ unit.failed === null ? '未知' : unit.failed ? '失败' : '未失败' }}</td><td>{{ present(unit.restarts) }}</td></tr></tbody></table></div><p class="read-note">完整性检查：{{ observation?.database_integrity ?? 'UNKNOWN' }}；资源限额已核实：{{ observation?.quota_verified === true ? '是' : '未核实' }}</p></details>
        <MonitorDiagnostics :h="currentHealth" :s="currentSettings" :health-busy="health.busy.value" :scheduler-state="schedulerState" section="runtime" />
      </div>
      <div id="diagnosis-sources" class="support-body" role="tabpanel" aria-labelledby="diagnosis-tab-sources"
        :hidden="diagnostic !== 'sources'" tabindex="0">
        <div v-if="checks.value.value">
          <p v-if="checks.error.value || !display.current('/api/v1/system/fund-checks/')" class="read-note">基金核验资料为上次记录，当前申请日期待核实。</p>
          <p class="read-note">已保留 {{ checks.value.value.rows.length }} 条月度核验记录；存在差异或无法核验的记录可在页首「待处理异常」中查看。月度一致不代表确认时效已逐笔验证。</p>
          <div v-if="checks.value.value.upcoming.length" class="table-scroll" tabindex="0"><table><thead><tr><th>基金</th><th class="numeric">计划金额</th><th>预计申请日期</th><th>预计确认日期</th><th>费用依据</th></tr></thead><tbody>
            <tr v-for="plan in checks.value.value.upcoming" :key="plan.plan_id"><th scope="row">{{ plan.fund_code }}</th><td class="numeric">{{ amount(plan.amount, 'CNY', 2) }}</td><td>{{ plan.confirmation?.application_date ?? '无法推算' }}</td><td>{{ plan.confirmation?.expected_confirmation_date ?? '无法推算' }}</td><td>{{ plan.fee_status === 'FEE_CONFIRMED' ? '已确认' : '未确认' }}</td></tr>
          </tbody></table></div><p class="read-note">日期按计划与开放日历推算，不代表申请已成功发起或份额已确认。</p></div>
        <p v-else class="read-note">当前基金核验与预计申请资料待核实。</p>
        <MonitorDiagnostics :h="currentHealth" :s="currentSettings" :health-busy="health.busy.value" section="sources" />
      </div>
      <div id="diagnosis-backup" class="support-body" role="tabpanel" aria-labelledby="diagnosis-tab-backup"
        :hidden="diagnostic !== 'backup'" tabindex="0">
        <div class="runtime-grid"><article><h3>每日备份</h3><p>{{ !observed ? '状态未知' : observation?.backup?.daily_status === 'CURRENT' ? '已有当前备份' : observation?.backup?.daily_status === 'FAILED' ? '本轮日备份失败' : '未取得当前备份通过依据' }}</p><small>最新账户备份完成：{{ when(currentHealth?.backup_restore.last_backup?.finished_at) }}</small></article>
          <article><h3>恢复验证</h3><p>{{ !observed ? '状态未知' : observation?.backup?.restore_status === 'VERIFIED' ? '已验证本地恢复' : observation?.backup?.restore_status === 'FAILED' ? '本轮恢复验证失败' : '未取得当前恢复通过依据' }}</p><small>最近加密恢复验证：{{ when(observed ? observation?.backup?.last_encrypted_restore_at : null) }}</small></article>
          <article><h3>独立副本</h3><p>尚未取得交付证明</p><small>本地备份与本地恢复通过不代表独立副本已经交付。</small></article></div>
        <MonitorDiagnostics :h="currentHealth" :s="currentSettings" :health-busy="health.busy.value" section="backup" />
      </div>
      <div id="diagnosis-accounts" class="support-body" role="tabpanel" aria-labelledby="diagnosis-tab-accounts"
        :hidden="diagnostic !== 'accounts'" tabindex="0">
        <section aria-label="待配置与待交付">
          <p class="read-note">官方直销资格采集已关闭；此项不作为当前故障，也不在本页重新启用。</p>
          <p v-if="calendarState.status === 'PARTIAL' && !calendarState.currentUnknown?.length" class="read-note">交易日历：未来覆盖或年度资料仍待补齐，当前未报告开放日缺口。{{ calendarState.futureYears?.length ? `待核验年份：${[...new Set(calendarState.futureYears)].join('、')}` : '' }}</p>
          <p v-if="calendarState.status === 'DISABLED'" class="read-note">交易日历：{{ calendarReason(calendarState.reason) }}</p>
          <div v-for="row in pending" :key="row.id" class="pending-row"><strong>{{ row.source }} <span>{{ row.status }}</span></strong><p>{{ operationalReason(row.detail) }}</p><small>检查：{{ when(row.checkedAt) }} · 业务日期：{{ present(row.businessDate) }}</small></div>
          <CalendarStatus ref="calendarStatus" :transport="client" @status-change="calendarState = $event" />
          <MonitorDiagnostics :h="currentHealth" :s="currentSettings" :health-busy="health.busy.value" section="accounts" />
        </section>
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
.monitor-diagnostics { margin-top:12px; border-top:1px solid var(--pam-border); }
.diagnostics-header { flex-wrap:wrap; padding:15px 0 10px; }
.diagnostics-header h2 { margin:0; font-size:16px; }
.diagnostic-tabs { display:flex; flex-wrap:wrap; gap:2px 12px; }
.diagnostic-tabs button { border:0; border-bottom:2px solid transparent; border-radius:0; background:transparent; color:var(--pam-muted); font-size:13px; min-height:34px; padding:4px 2px; font-weight:400; }
.diagnostic-tabs button[aria-selected=true] { color:var(--pam-ink); font-weight:650; border-color:var(--pam-accent); }
.support-body { min-width:0; padding:0 0 10px; font-size:13px; overflow-wrap:anywhere; }
.support-body :deep(.common-card) { background:transparent; box-shadow:none; border:0; padding:0; border-radius:0; }
.support-body :deep(.collapsible-section), .monitor-inline { margin:0; border-top:1px solid var(--pam-border); }
.support-body :deep(.collapsible-section > summary), .monitor-inline > summary { padding:10px 0; font-size:13px; cursor:pointer; }
.support-body :deep(.collapsible-section > summary h2) { font-size:13px; }
.runtime-grid { margin:0 0 12px; }
.runtime-grid article { display:grid; grid-template-columns:112px minmax(0, .9fr) minmax(0,1.1fr); align-items:baseline; gap:0 16px; padding:9px 0; border-top:1px solid var(--pam-border); line-height:1.65; }
.runtime-grid h3, .runtime-grid p { font-size:13px; margin:0; }.runtime-grid h3 { font-weight:600; }
.runtime-grid small { color:var(--pam-muted); font-size:12px; }
.pending-row { border-top: 1px solid var(--pam-border); padding: 16px 0; }.pending-row strong { font-size: 13px; font-weight: 600; }.pending-row strong span { color: var(--pam-muted); margin-left: 12px; font-size: 12px; font-weight: 400; }.pending-row p { margin: 9px 0; line-height: 1.6; }.pending-row small { color: var(--pam-muted); }
.support-body table { min-width: 650px; }.support-body small { display: block; }
@media(max-width: 650px) {
  .monitor-stats { grid-template-columns: 1fr 1fr; gap: 12px; padding:3px 0 12px; }
  .monitor-stats > div { padding:0 0 0 8px; }
  .monitor-stats > div:nth-child(3) { border:0; padding-left:0; }
  .monitor-dateline { margin-bottom:12px; }
  .diagnostics-header { display:block; }.diagnostic-tabs { margin-top:6px; }
  .runtime-grid article { grid-template-columns:80px minmax(0,1fr); gap:0 10px; }
  .runtime-grid article small { grid-column:2; }
  .monitor-issues { padding:16px; }
}
</style>
