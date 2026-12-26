<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { monitorJobs, type Timeline, type Health } from './contracts'
import { bucketLabel } from './monitor-series'
import { collectionJobLane, scheduleRoot } from './problem-first'
import { buildTopology, portfolioSummary, verdictLabels, type Diagnosis, type LineageTopology } from './monitor-topology'
import RunTracePanel from './RunTracePanel.vue'
import { marketDataRetention } from './formal-task-catalog'
import type { MonitorTaskRow } from './formal-task-catalog'
import { formalGroups, formalTaskSchedule, type FormalGroup } from './formal-task-schedule'
import { errorSummary, operationalLabel, operationalReason, retryHint, serviceAdvice, serviceCause, serviceStatus, troubleshooting, when } from './format'
import { bondCollectionSchedule, bondQuoteSources } from './bond-collection'
import CurveEvidence from './CurveEvidence.vue'
import PurchaseNoticeReview from './PurchaseNoticeReview.vue'
import { laneWindow } from './today'

type Lane = MonitorTaskRow
type Check = NonNullable<Lane['source_checks']>[number] & Pick<Lane, 'job' | 'service'>
const props = defineProps<{
  lanes: Lane[]
  laneFilter?: string | null
  locateSequence?: number
  openTask?: { lane: string; trace?: boolean; jobKey?: string; runId?: string } | null
  topology?: boolean
  graph?: LineageTopology
  timeline?: Timeline
  cursorAt?: string | null
  historical?: boolean
  collectors?: Pick<Health['collectors'], 'confirmed_collection' | 'weighted_yield'> & Partial<Pick<Health['collectors'], 'jobs'>>
  formal?: boolean
  unconnected?: ReadonlySet<string>
  jobVersions?: ReadonlyMap<string, number>
  formalHistory?: Check[] | null
  reviewPurchaseNotices?: boolean
}>()
const emit = defineEmits<{ requestHistory: []; inspectCell: [at: string, id: string]; purchaseReviewCommitted: []; selectLane: [lane: string, reveal: boolean, options?: { fullChain?: boolean; nodeId?: string; branch?: string }]; clearLane: [] }>()
const reviewPools = { 'dividend-announcements': 'DIVIDEND', 'gold-announcements': 'GOLD' } as const
function reviewPool(check: Check) {
  if (!props.reviewPurchaseNotices || props.historical || props.unconnected?.has(check.lane)
      || !['FAILED', 'PARTIAL', 'PENDING'].includes(check.status)) return undefined
  return reviewPools[check.lane as keyof typeof reviewPools]
}
const groups = { SP500: '标普 500 基金', NASDAQ100: '纳斯达克 100 基金', DIVIDEND: 'A股红利基金', GOLD: '黄金基金' }
const cadences = {
  REFERENCE: ['交易时段 · 每 30 分钟', '按各市场交易时段'],
  HOURLY: ['交易日 · 每小时', bondCollectionSchedule],
  DAILY: ['每日检查', '工作日晚间净值安排为黄金 18:00、22:00，红利 19:00、20:00、21:00，美股基金 19:15、20:15、21:15、22:15。工作日 09:05、23:30 补缺，周末 19:00、21:00 补缺。公告按各任务窗口检查。曲线开市日 18:00、18:30 条件重试'],
  WEEKLY: ['每周 · 基金资料', '周六 09:00 美股基金、11:00 红利基金、15:00 黄金基金'],
  MONTHLY: ['每月 · 费率复核', '美股基金周六、周日 18:00。红利基金周六 14:00，黄金基金周六 16:00，两类均在周日 15:00 补缺'],
  REPORT: ['每周及集中披露期间 · 收益报告', '周日 09:00 美股基金、10:00 黄金、11:00 和 14:00 红利，16:00 补缺。集中披露工作日 10:10 美股基金、14:10 黄金、16:10 红利'],
  CALENDAR: ['按来源周期 · 交易日历', '每天 08:15、13:15、20:15 检查到期来源'],
  INTRADAY: ['日内多次', '按各任务计划窗口'],
  UNKNOWN: ['频率待核验', ''],
} as const
const cadenceDescriptions = Object.entries(cadences).map(([key, [label, rule]]) => ({ key, label, rule }))
const formalDescriptions = Object.entries(formalGroups).map(([key, label]) => ({ key, label, rule: '' }))
const frequencyOptions = computed(() => props.formal ? formalDescriptions : cadenceDescriptions)
const sourceNames: Record<string, string> = {
  SP500: '新浪财经', NASDAQ100: '新浪财经', SGE_AU9999: '上海黄金交易所', XAU_CFD: '新浪财经',
  'fx-rate': '中国货币网（CFETS）',
  [marketDataRetention]: '正式数据库与归档目录',
  'abc-bond': '中国债券信息网', 'yield-curve': '中国货币网', calendar: '中国货币网、上交所、上金所、NYSE、Nasdaq',
  valuation: '持仓与估值输入', 'fund-nav': '基金管理人 · 证监会基金披露',
  'fund-portfolio': '证监会基金披露 · 天天基金（仅识别下属份额全称）',
  'fund-returns': '证监会基金披露 · Vanguard · Invesco · 外汇局',
  'fund-returns-SP500': '证监会基金披露 · Vanguard（VOO） · 国家外汇管理局',
  'fund-returns-NASDAQ100': '证监会基金披露 · Invesco（QQQM） · 国家外汇管理局',
  'dividend-returns': '证监会基金披露同表对比', 'gold-returns': '证监会基金披露 · 上海黄金交易所',
}
const fundDisclosure = /^(fund|dividend|gold)-(metadata|nav|fees|announcements)(-|$)/
function sourceLabel(lane: Lane) {
  const nav = lane.lane.startsWith('fund-nav-') || (props.formal || lane.source_checks) && (lane.lane === 'dividend-nav' || lane.lane === 'gold-nav')
  const source = lane.source_label ? operationalLabel(lane.source_label) : (nav ? sourceNames['fund-nav'] : sourceNames[lane.lane] ?? (fundDisclosure.test(lane.lane) ? '证监会基金披露' : ''))
  return props.formal && source && props.unconnected?.has(lane.lane) ? '原来源 · ' + source : source
}
function cadence(lane: Lane): keyof typeof cadences {
  if (lane.lane === 'fund-portfolio') return 'REPORT'
  if (lane.frequency === 'INTRADAY') {
    if (['SP500', 'NASDAQ100', 'SGE_AU9999', 'XAU_CFD'].includes(lane.lane)) return 'REFERENCE'
    if (lane.lane === 'abc-bond') return 'HOURLY'
    if (lane.lane === 'calendar') return 'CALENDAR'
  }
  return lane.frequency ?? 'UNKNOWN'
}
const formalFallback: Record<NonNullable<Lane['frequency']>, FormalGroup> = {
  INTRADAY: 'INTRADAY_CONTINUOUS', DAILY: 'WEEKDAY_DAILY', WEEKLY: 'WEEKEND_ROUTINE', MONTHLY: 'WEEKEND_ROUTINE', REPORT: 'REPORT_WINDOW',
}
function frequencyGroup(lane: Lane) {
  if (!props.formal) return cadence(lane)
  return formalTaskSchedule.get(lane.lane)?.group ?? (lane.frequency ? formalFallback[lane.frequency] : 'UNKNOWN')
}
function scheduleLabel(lane: Lane) {
  if (lane.lane === 'fund-portfolio') return formalTaskSchedule.get(lane.lane)!.label
  if (lane.lane === 'abc-bond') return bondCollectionSchedule
  return (props.formal ? formalTaskSchedule.get(lane.lane)?.label : undefined) ?? cadences[cadence(lane)][0]
}
const scheduleOrder = (lane: Lane) => formalTaskSchedule.get(lane.lane)?.order ?? Infinity
const group = ref(''), frequency = ref(''), term = ref(''), status = ref('')
const onlyAbnormal = ref(false)
const hasLaneFilters = computed(() => Boolean(group.value || frequency.value || term.value || status.value))
const hasFilters = computed(() => hasLaneFilters.value || onlyAbnormal.value)
function resetFilters() {
  onlyAbnormal.value = false
  group.value = frequency.value = term.value = status.value = ''
}
function laneStatus(lane: Check) {
  if (lane.service) {
    const state = serviceStatus(lane.service)
    if (state === 'DISABLED') return '已停用'
    if (['FAILED', 'DEGRADED', 'STALE', 'PARTIAL'].includes(state)) return '异常'
    return ['HEALTHY', 'SUCCEEDED'].includes(state) ? '成功' : state === 'NEVER_RUN' ? '尚未运行' : '待核验'
  }
  if (props.unconnected?.has(lane.lane)) return '待接入'
  const job = lane.job
  if (job) {
    if (!job.enabled) return '已停用'
    return ({ FAILED: '异常', SUCCEEDED: '成功', RUNNING: '运行中', SKIPPED: '已跳过', QUEUED: '等待运行' } as Record<string, string>)[job.status] ?? '待核验'
  }
  if (lane.today?.status === 'DISABLED' || lane.today?.phase === 'DISABLED') return '已停用'
  if (lane.status === 'PARTIAL') return '部分成功'
  if (lane.status === 'FAILED' || lane.today?.status === 'FAILED' || lane.today?.status === 'OVERDUE')
    return lane.succeeded_count != null ? '失败' : '异常'
  if (lane.today?.unresolved?.recovery_status === 'UNKNOWN') return '待核验'
  if (lane.today?.unresolved) return '异常'
  if (lane.today?.reason === 'FEE_MONTH_VERIFIED') return '月度完成'
  if (lane.today?.status === 'RUNNING') return '采集中'
  if (lane.today?.reason === 'NAV_CATCHUP_ALREADY_COVERED' || lane.today?.reason === 'PURCHASE_MONITOR_ALREADY_COMPLETE') return '正常跳过'
  if (lane.succeeded_count != null && (lane.status === 'CHANGED' || lane.status === 'UNCHANGED')) return '全部成功'
  if (lane.status === 'PENDING' && lane.today?.reason === 'PURCHASE_MONITOR_IN_PROGRESS') return '进行中'
  if (lane.today?.status === 'WAITING' || lane.today?.status === 'NOT_DUE') return '未到期'
  if (lane.today?.status === 'UNKNOWN') return '待核验'
  return { PENDING: '待核验', RUNNING: '采集中', CHANGED: '已发布', UNCHANGED: '未变化', UNKNOWN: '待核验' }[lane.status]
}
const diagnostics = computed(() => {
  const result = new Map<string, Diagnosis[]>()
  if (!props.topology) return result
  const graph = props.graph ?? buildTopology(props.lanes, null, props.jobVersions ?? new Map())
  for (const [id, d] of graph.diagnoses?.entries() ?? []) {
    if (!d.lane || id.startsWith('source:')) continue
    const branches = result.get(d.lane) ?? []
    branches.push(d)
    result.set(d.lane, branches)
  }
  return result
})
function abnormal(lane: Lane) {
  return props.topology && ['异常', '失败', '部分成功'].includes(laneStatus(lane))
}
function jump(lane: string, branch?: Diagnosis, id?: string) {
  const branches = diagnostics.value.get(lane) ?? []
  const diagnosis = branch ?? branches.find(d => d.primaryFaultStage && d.primaryFaultStage !== 'source') ??
    branches.find(d => d.primaryFaultStage) ?? branches[0]
  const fault = diagnosis?.stages.find(s => s.type === diagnosis.primaryFaultStage)
  emit('selectLane', lane, true, { fullChain: true, nodeId: id ?? fault?.nodeId, branch: diagnosis?.component })
}
const statuses = computed(() => [...new Set(props.lanes.map(laneStatus))])
const scoped = computed(() => props.lanes.filter(lane =>
  (!props.laneFilter || lane.lane === props.laneFilter) &&
  (!group.value || (group.value === 'OTHER' ? !lane.groups?.length : lane.groups?.includes(group.value))) &&
  (!frequency.value || frequencyGroup(lane) === frequency.value)))
const searchResults = computed(() => scoped.value.filter(lane => {
  const names = lane.groups?.map(key => groups[key as keyof typeof groups])
  return [lane.name, sourceLabel(lane), ...(names ?? [])].join(' ').toLowerCase().includes(term.value.trim().toLowerCase())
}))
const statusDistribution = computed(() => {
  const counts = new Map(statuses.value.map(label => [label, 0]))
  for (const lane of searchResults.value) {
    const label = laneStatus(lane)
    counts.set(label, (counts.get(label) ?? 0) + 1)
  }
  return [...counts].filter(([, count]) => count > 0)
})
const matrix = ref(false)
const abnormalFirst = ref(true)
const enhanced = computed(() => props.formal && props.topology)
function showMatrix() {
  matrix.value = true
  if (!props.timeline) emit('requestHistory')
}
const filtered = computed(() => searchResults.value.filter(lane =>
  (!status.value || status.value === laneStatus(lane)) && (matrix.value || !onlyAbnormal.value || abnormal(lane))))
const ticks = computed(() => props.timeline?.buckets.map(({ at }, index) =>
  ({ at, index, label: bucketLabel(at) })).reverse() ?? [])
const states = ['无采样', '正常', '曾失败后恢复', '失败', '跳过', '连续时段失败'] as const
type CellState = typeof states[number]
const matrixRows = computed(() => {
  if (!matrix.value || !props.timeline) return []
  const samples = new Map<string, CellState>()
  const measurements = new Map<string, string>()
  for (const s of props.timeline.segments) {
    if (!s.entity.startsWith('job:')) continue
    const key = s.index + ':' + s.entity
    const { succeeded_count: ok, failed_count: failed, skipped_count: skipped } = s
    if (ok !== null && failed !== null && skipped !== null) {
      const total = ok + failed + skipped
      if (total > 0) {
        const rate = Number((100 * failed / total).toFixed(2))
        measurements.set(key, ` · 执行 ${total} 次 · 成功 ${ok} · 失败 ${failed} · 跳过 ${skipped} · 失败率 ${rate}%`)
      }
    }
    samples.set(key, s.recovered_in_bucket ? '曾失败后恢复' : s.had_failure ? '失败' : s.latest_status === 'SKIPPED' ? '跳过' : '正常')
  }
  const lanes = new Set(filtered.value.map(row => row.lane))
  const graph = props.graph ?? buildTopology(props.lanes, null, props.jobVersions ?? new Map())
  const jobs = new Map(graph.nodes.filter(n => n.type === 'job' && !n.faultOnly &&
    (n.lanes.some(l => lanes.has(l)) || (!n.lanes.length && !hasLaneFilters.value && !props.laneFilter)))
    .map(n => [n.id, n.label]))
  if (!hasLaneFilters.value && !props.laneFilter) for (const { entity } of props.timeline.segments) {
    if (entity.startsWith('job:') && !jobs.has(entity)) jobs.set(entity, entity.slice(4))
  }
  const rows = [...jobs].map(([id, label]) => {
    const history = ticks.value.map(tick => samples.get(tick.index + ':' + id) ?? '无采样')
    const cells = history.map((value, i) => value === '失败' && (history[i - 1] === '失败' || history[i + 1] === '失败')
      ? '连续时段失败' : value)
    const severity = cells.includes('连续时段失败') ? 3 : cells.includes('失败') ? 2 : cells.includes('曾失败后恢复') ? 1 : 0
    const titles = cells.map((state, i) => ticks.value[i].label + ' · ' + state +
      (measurements.get(ticks.value[i].index + ':' + id) ?? ''))
    return { id, label, severity, cells, titles }
  }).filter(row => !onlyAbnormal.value || row.severity)
  return abnormalFirst.value ? rows.sort((a, b) => b.severity - a.severity) : rows
})
const sections = computed(() => frequencyOptions.value.map(section => {
  const rows = filtered.value.filter(lane => frequencyGroup(lane) === section.key)
  if (props.formal) rows.sort((a, b) =>
    (abnormalFirst.value && enhanced.value ? Number(abnormal(b)) - Number(abnormal(a)) : 0) || scheduleOrder(a) - scheduleOrder(b))
  return { ...section, rows, abnormalCount: rows.filter(abnormal).length }
}).filter(section => section.rows.length))
watch(() => props.formal, () => { frequency.value = '' })
const modes = { PENDING: '尚未取得回执', RUNNING: '采集中', CHANGED: '数据已更新', UNCHANGED: '已检查，未变化', PARTIAL: '部分成功', FAILED: '检查失败', UNKNOWN: '状态待核验' }
const sourceIds: Record<string, string> = { 'fund-nav': 'SOURCE01', 'fund-metadata': 'SOURCE02', 'fund-announcements': 'SOURCE04' }
const bondReceipts = computed(() => {
  const reports = props.collectors?.confirmed_collection?.sources ?? []
  return bondQuoteSources.flatMap(id => reports.filter(report => report.source_id === id && report.enabled !== false && report.last_outcome))
})
function receipt(lane: Check) {
  // Source-wide totals cannot be attributed to a subgroup or a different check.
  if (!lane.checked_at) return
  const checkedAt = Date.parse(lane.checked_at)
  return props.collectors?.confirmed_collection?.sources.find(source =>
    source.source_id === sourceIds[lane.lane] && source.enabled !== false && source.checked_at &&
    checkedAt === Date.parse(source.checked_at) && (!lane.evidence_run_id || lane.evidence_run_id === source.evidence_run_id))
}
function output(lane: Check, compact = true) {
  if (lane.service) return [
    lane.service.terminal_failures ? '投递最终失败 ' + lane.service.terminal_failures + ' 条' : '',
    lane.service.pending_count ? '待投递 ' + lane.service.pending_count + ' 条' : '',
    serviceCause(lane.service),
    compact && (laneStatus(lane) !== '成功' || lane.service.next_retry_at) ? retryHint(lane.service) : '',
    lane.checked_at ? when(lane.checked_at) : '尚无回执'].filter(Boolean).join(' · ')
  if (lane.lane === 'abc-bond' && bondReceipts.value.length)
    return `最近回执 ${bondReceipts.value.length} / ${bondQuoteSources.length} 家银行`
  if (props.unconnected?.has(lane.lane)) return '尚无正式回执'
  const job = lane.job
  if (job?.status === 'FAILED') return job.error_category ? operationalReason(job.error_category) : errorSummary(job.error_summary) || '运行失败'
  if (job) return job.last_success_at ? '最近成功 ' + when(job.last_success_at).slice(11, 19) : '尚无成功回执'
  if (lane.reason === 'PURCHASE_MONITOR_ALREADY_COMPLETE') return '当日已完成 · 本轮请求 0 次'
  if (lane.parents_expected != null) return `当日已查 ${lane.parents_checked ?? '—'} / ${lane.parents_expected} 只母基金 · 已核验 ${lane.succeeded_count ?? '—'} / ${lane.round_expected ?? '—'} 份额`
  if (lane.succeeded_count != null) return `当日成功 ${lane.succeeded_count} / ${lane.round_expected ?? '—'} · 失败 ${lane.failed_count ?? '—'}`
  if (lane.reason === 'FUND_GROUP_NO_FEE_ATTEMPT') return '本轮未安排份额复核'
  if (lane.reason === 'NAV_CATCHUP_ALREADY_COVERED') return '净值已入库，本轮无需补采'
  if (lane.reason === 'NO_ACTIVE_NAV_TARGETS' || lane.reason === 'NAV_MARKET_CLOSED') return '本轮无需采集'
  if (lane.reason === 'SOURCE_BUDGET_UNAVAILABLE') return '本轮按限额跳过'
  if (lane.round_expected != null) return `本轮已检查 ${lane.round_checked ?? '—'} / ${lane.round_expected} 份额`
  const report = receipt(lane)
  if (report && report.counts) return `发布 ${report.counts.published} · 失败 ${report.counts.failed}`
  const capture = props.collectors?.weighted_yield?.latest_capture
  if (lane.lane === 'yield-curve' && capture) return `最近留存 ${capture.retained_count} / ${capture.expected_count} 点`
  return modes[lane.status]
}
function slot(lane: Lane) {
  const timestamp = lane.today?.window_start ?? lane.today?.next_start ?? lane.next_slot ?? lane.scheduled_slot
  if (!timestamp) return '—'
  const local = when(timestamp)
  return lane.today?.date && !local.startsWith(lane.today.date) ? local.slice(5, 16) : local.slice(11, 16)
}
const selectedId = ref<string | null>(null)
const selected = computed(() => props.lanes.find(lane => lane.lane === selectedId.value))
const initialTrace = ref(false)
const targetRun = ref<string>()
const preferredJob = ref<string>()
const traceJobs = computed(() => {
  const row = selected.value
  if (!props.formal || !row) return []
  const lanes = [row.lane, ...(row.source_checks ?? []).map(check => check.lane)]
  const available = (props.collectors?.jobs ?? []).map(job => job.job_key)
  if (row.job) available.push(row.job.job_key)
  const keys = monitorJobs.filter(key => available.includes(key) && (key === row.job?.job_key ||
    lanes.some(lane => lane === collectionJobLane(key) || scheduleRoot(lane) === collectionJobLane(key))))
  const first = preferredJob.value
  return first && monitorJobs.includes(first) ? [first, ...keys.filter(key => key !== first)] : keys
})
const selectedChecks = computed<Check[]>(() => selected.value ? selected.value.source_checks ?? [selected.value] : [])
const selectedReceipt = computed(() => selected.value && receipt(selected.value))
const selectedHistory = computed(() => props.formalHistory?.find(row => row.lane === selectedId.value))
const drawerReasons = computed(() => new Map(selectedChecks.value.map(check => {
  const reasons = [check.job?.job_key, check.job?.run_id, check.service?.identifier, check.service?.failure_stage, check.service?.error_category,
    check.reason, check.today?.reason, check.today?.unresolved?.reason, ...(check.failed_items?.map(item => item.reason) ?? [])]
  return [check.lane, [...new Set(reasons.filter((code): code is string => Boolean(code)))]]
})))
const drawerTime = (value?: string | null) => when(value, false)
const dialog = ref<HTMLDialogElement | null>(null)
async function showDetails(lane: Lane, external = false) {
  initialTrace.value = external && !!props.openTask?.trace
  const fault = lane.today?.unresolved
  const active = fault && fault.recovery_status !== 'UNKNOWN' && lane.today?.phase !== 'DISABLED' ? fault : undefined
  targetRun.value = external && props.openTask?.jobKey ? props.openTask.runId : active?.run_id ?? undefined
  preferredJob.value = external && props.openTask?.jobKey ? props.openTask.jobKey : active?.job_key ?? undefined
  selectedId.value = lane.lane
  if (!external) emit('selectLane', lane.lane, false)
  await nextTick()
  if (selected.value && !dialog.value?.open) dialog.value?.showModal()
}
const resetLane = ref<HTMLButtonElement>()
watch([() => props.laneFilter, () => props.locateSequence], async ([lane]) => {
  if (!lane) return
  resetFilters()
  await nextTick()
  resetLane.value?.focus()
})
watch(() => props.openTask, request => {
  const lane = props.lanes.find(item => item.lane === request?.lane)
  if (!lane) return
  resetFilters()
  showDetails(lane, true)
})
function locate(lane: string) {
  dialog.value?.close()
  emit('selectLane', lane, true)
}
function dismissBackdrop(event: MouseEvent) {
  const el = dialog.value
  if (el && event.clientX < el.getBoundingClientRect().left) el.close()
}
watch(selected, lane => { if (!lane && dialog.value?.open) dialog.value.close() })
</script>
<template>
  <section class="collection-tasks bento-card" :class="{ 'common-card collection-card': formal }" aria-label="采集任务">
    <header class="task-heading"><h2>采集任务</h2><small>北京时间</small></header>
    <button v-if="laneFilter" ref="resetLane" type="button" @click="emit('clearLane')">清除拓扑筛选 · 全部 {{ lanes.length }} 项任务</button>
    <p v-if="formal" class="task-count">按原任务目录展示，轮次及产出取自正式环境。</p>
    <div v-if="enhanced" class="pam-chips view-controls">
      <button class="pam-chip" type="button" :aria-pressed="!matrix" @click="matrix = false">表格视图</button>
      <button class="pam-chip" type="button" :aria-pressed="matrix" @click="showMatrix">历史矩阵</button>
      <button class="pam-chip" type="button" :aria-pressed="onlyAbnormal" @click="onlyAbnormal = !onlyAbnormal">仅看异常</button>
      <button class="pam-chip" type="button" :aria-pressed="abnormalFirst" @click="abnormalFirst = !abnormalFirst">异常优先</button>
    </div>
    <div class="task-filters">
      <div class="filter-row">
        <div class="task-status pam-chips" role="group" aria-label="按状态筛选任务"><button class="pam-chip" v-for="choice in ['', ...statuses]" :key="choice" type="button" :aria-pressed="choice === status" @click="status=choice">{{ choice || '全部' }}</button></div>
        <input v-model="term" type="search" aria-label="搜索任务或来源" placeholder="搜索任务或来源" />
      </div>
      <div class="filter-row">
        <div class="task-selects">
          <select v-model="group" aria-label="基金组"><option value="">全部采集</option><option v-for="(name,key) in groups" :key="key" :value="key">{{ name }}</option><option value="OTHER">非基金任务</option></select>
          <select v-model="frequency" aria-label="频率"><option value="">全部频率</option><option v-for="{ key, label } in frequencyOptions" :key="key" :value="key">{{ label }}</option></select>
          <button v-if="hasFilters" type="button" @click="resetFilters">重置筛选</button>
        </div>
        <ul v-if="statusDistribution.length" class="status-distribution" aria-label="状态分布">
          <li v-for="[label, count] in statusDistribution" :key="label" class="outcome" :data-outcome="label">{{ label }} <strong class="number">{{ count }}</strong></li>
        </ul>
      </div>
    </div>
    <template v-if="matrix">
      <p v-if="!timeline" role="status">等待时间线数据，可点击历史矩阵重试。</p>
      <template v-else>
        <p class="task-count">观测时段切片（非计划应执行次数） · {{ timeline.window === '24h' ? '24 小时' : '7 天' }} · 每格 {{ timeline.bucket_seconds / 60 }} 分钟，最新在左。上方状态按任务快照筛选。</p>
        <small v-if="timeline.truncated">已达读取上限，仅显示部分记录。</small>
        <div class="matrix-key">
          <strong>异常 {{ matrixRows.filter(r => r.severity).length }} 项</strong>
          <span v-for="name in states" :key="name"><i :data-cell="name" />{{ name }}</span>
        </div>
        <div v-if="matrixRows.length" class="matrix" tabindex="0">
          <table aria-label="任务历史矩阵">
            <thead><tr><th scope="col">任务 · 北京时间</th>
              <th v-for="tick in ticks" :key="tick.at" scope="col">{{ tick.label }}</th>
            </tr></thead>
            <tbody><tr v-for="row in matrixRows" :key="row.id">
              <th scope="row" :title="row.id">{{ row.label }}</th>
              <td v-for="(state, i) in row.cells" :key="ticks[i].at">
                <button type="button" :data-cell="state" :aria-pressed="cursorAt === ticks[i].at"
                  :title="row.titles[i]"
                  :aria-label="row.label + ' · ' + row.titles[i]"
                  @click="emit('inspectCell', ticks[i].at, row.id)" />
              </td>
            </tr></tbody>
          </table>
        </div>
        <p v-else role="status">没有符合筛选条件的任务。</p>
      </template>
    </template>
    <div v-else class="table-scroll" tabindex="0" aria-label="独立采集计划"><table role="table">
      <colgroup><col class="name-col" /><col class="cycle-col" /><col class="state-col" /><col class="output-col" /><col class="date-col" /><col class="action-col" /></colgroup>
      <thead role="rowgroup"><tr role="row"><th scope="col" role="columnheader">任务 / 来源</th><th scope="col" role="columnheader">计划轮次</th><th scope="col" role="columnheader">{{ historical ? '上次状态' : '状态' }}</th><th scope="col" role="columnheader">{{ historical ? '上次产出' : '实际产出' }}</th><th scope="col" role="columnheader">数据日期</th><th scope="col" role="columnheader">操作</th></tr></thead>
      <tbody v-for="section in sections" :key="section.key" role="rowgroup">
        <tr class="frequency" role="row"><th scope="rowgroup" role="rowheader" colspan="6">{{ section.label }}<span>{{ section.rows.length }} 项</span><span v-if="enhanced" class="outcome" :data-outcome="section.abnormalCount ? '异常' : ''">异常 {{ section.abnormalCount }} 项</span><span v-if="section.rule && !historical" class="frequency-rule">{{ section.rule }}</span></th></tr>
        <tr v-for="lane in section.rows" :key="lane.lane" class="task-row" role="row" :data-status="laneStatus(lane)">
          <th class="task-identity" scope="row" role="rowheader"><span class="task-name">{{ lane.name }}</span><small v-if="sourceLabel(lane)">{{ sourceLabel(lane) }}</small><small v-if="formal" class="task-schedule">{{ scheduleLabel(lane) }}</small>
            <small v-if="lane.held_equity_count != null">{{ portfolioSummary(lane) }}</small>
            <template v-if="abnormal(lane)">
              <div v-for="diagnosis in diagnostics.get(lane.lane)" :key="diagnosis.component ?? diagnosis.jobKey"
                class="micro" role="group" :aria-label="lane.name + '故障血缘'">
                <span v-if="(diagnostics.get(lane.lane)?.length ?? 0) > 1">
                  {{ lane.source_checks?.find(check => check.lane === diagnosis.component)?.name ?? diagnosis.component }}
                </span>
                <button v-for="step in diagnosis.stages" :key="step.type" type="button"
                  :disabled="!step.nodeId" :class="{ fault: step.type === diagnosis.primaryFaultStage }"
                  :aria-label="step.label + ' · ' + verdictLabels[step.status]" @click="jump(lane.lane, diagnosis, step.nodeId)">
                  {{ step.type === diagnosis.primaryFaultStage ? '!' : '' }}{{ step.label }}
                </button>
                <span>{{ diagnosis.codes.slice(0, 3).join(' · ') }}</span>
              </div>
            </template>
          </th>
          <td class="task-reading" role="cell"><span class="mobile-label" aria-hidden="true">计划轮次</span><span class="number">{{ slot(lane) }}</span></td>
          <td class="task-state" role="cell"><span class="outcome" :data-outcome="laneStatus(lane)">{{ laneStatus(lane) }}</span></td>
          <td class="task-reading task-output" role="cell"><span class="mobile-label" aria-hidden="true">{{ historical ? '上次产出' : '实际产出' }}</span><span>{{ output(lane) }}</span></td>
          <td class="task-reading" role="cell"><span class="mobile-label" aria-hidden="true">数据日期</span><span class="number">{{ lane.business_date ?? '—' }}</span></td>
          <td class="task-action" role="cell"><button class="detail" type="button" :aria-label="`查看${lane.name}详情`" aria-haspopup="dialog" @click="showDetails(lane)">查看详情</button>
            <button v-if="abnormal(lane)" class="detail locate" type="button" @click="jump(lane.lane)">定位血缘</button>
          </td>
        </tr>
      </tbody></table></div>
    <p v-if="!matrix" class="task-count" role="status">{{ filtered.length ? `显示 ${filtered.length} / ${scoped.length} 项任务` : lanes.length ? '没有符合筛选条件的任务。' : '尚无可用的采集任务记录。' }}</p>
    <dialog ref="dialog" aria-labelledby="task-title" @close="selectedId=null" @click.self="dismissBackdrop">
      <header v-if="selected" class="drawer-heading"><div><span class="outcome" :data-outcome="laneStatus(selected)">{{ historical && !unconnected?.has(selected.lane) ? '上次状态 · ' : '' }}{{ laneStatus(selected) }}</span>
          <h2 id="task-title">{{ selected.name }}</h2><p v-if="sourceLabel(selected)">{{ sourceLabel(selected) }}</p></div>
          <button class="close" type="button" aria-label="关闭任务详情" autofocus @click="dialog?.close()">关闭</button></header>
      <div class="task-body">
        <RunTracePanel v-if="selected || !formal" :key="formal ? selected?.lane : 'local'" :jobs="traceJobs"
          :enabled="!!formal" :trace="initialTrace" :run-id="targetRun">
        <template v-if="selected">
          <button v-if="topology" type="button" @click="locate(selected.lane)">在拓扑中查看</button>
          <p class="schedule">{{ scheduleLabel(selected) }} · 北京时间</p>
          <p v-if="historical && !unconnected?.has(selected.lane)" class="snapshot-note">上次展示快照，仅供参考。以下记录反映快照生成时的状态。</p>
          <section v-for="check in selectedChecks" :key="check.lane" :class="{ 'source-check': selected.source_checks }">
            <p v-if="check.held_equity_count != null" class="result-hint" :data-failed="!!check.pending_count">{{ portfolioSummary(check) }}</p>
            <div v-if="selected.source_checks" class="check-heading">
              <h3>{{ check.name }}</h3>
              <span class="outcome" :data-outcome="laneStatus(check)">{{ laneStatus(check) }}</span>
            </div>
            <p class="result-hint" :data-failed="['异常', '失败'].includes(laneStatus(check))">{{ output(check, false) }}<template v-if="check.reason && check.job?.error_category !== check.reason"> · {{ operationalReason(check.reason) }}</template></p>
            <p v-if="check.job?.error_summary || check.error_summary">{{ errorSummary(check.job?.error_summary ?? check.error_summary) }}</p>
            <p v-if="check.service && (laneStatus(check) !== '成功' || check.service.next_retry_at)">{{ serviceAdvice(check.service) }}</p>
            <p v-if="check.job?.status === 'FAILED'">{{ troubleshooting(check.job.error_category) }}</p>
            <dl class="task-facts">
              <dt>计划窗口</dt><dd>{{ laneWindow(check) }}
                <small v-if="check.today?.window_start">{{ drawerTime(check.today.window_start) }}<template v-if="check.today.window_end"> 至 {{ drawerTime(check.today.window_end) }}</template></small>
                <small v-if="check.today?.reason && check.today.reason !== check.reason">{{ operationalReason(check.today.reason) }}</small>
              </dd>
              <dt>最近实际检查</dt><dd>{{ drawerTime(check.checked_at) }}</dd>
              <template v-if="check.succeeded_count != null && check.scheduled_slot">
                <dt>最近实际轮次</dt><dd>{{ drawerTime(check.scheduled_slot) }}<small>本轮已检查 {{ check.round_checked ?? '—' }} / {{ check.round_expected ?? '—' }} 份额</small></dd>
              </template>
              <template v-else-if="check.scheduled_slot && !check.today?.window_start">
                <dt>最近计划轮次</dt><dd>{{ drawerTime(check.scheduled_slot) }}</dd>
              </template>
              <template v-if="check.job">
                <dt>最近成功</dt><dd>{{ drawerTime(check.job.last_success_at) }}</dd>
                <template v-if="jobVersions?.has(check.job.job_key)"><dt>配置版本</dt><dd>v{{ jobVersions.get(check.job.job_key) }}</dd></template>
              </template>
              <template v-if="selectedReceipt && selectedReceipt.counts"><dt>请求 / 收到</dt><dd>{{ selectedReceipt.counts.requested }} / {{ selectedReceipt.counts.received }}</dd></template>
              <template v-if="check.round_requests != null"><dt>本轮外部请求</dt><dd>{{ check.round_requests }} 次</dd></template>
              <dt>数据日期</dt><dd>{{ check.business_date ?? '未提供' }}</dd>
              <template v-if="check.lane === 'yield-curve' && !unconnected?.has(check.lane) && collectors?.weighted_yield?.latest_capture"><dt>最近留存曲线日期</dt><dd>{{ collectors.weighted_yield.latest_capture.business_date }}</dd></template>
              <template v-if="check.earliest_retry_at">
                <dt>最近失败重试</dt><dd>{{ drawerTime(check.earliest_retry_at) }}</dd>
              </template>
              <dt>下一计划</dt><dd>{{ drawerTime(check.today?.next_start ?? check.next_slot) }}</dd>
              <template v-if="check.today?.unresolved"><dt>未恢复记录</dt><dd>{{ drawerTime(check.today.unresolved.checked_at ?? check.today.unresolved.scheduled_slot) }}<small>{{ operationalReason(check.today.unresolved.reason) }}</small></dd></template>
            </dl>
            <section v-if="check.lane === 'abc-bond' && bondReceipts.length" class="failed-shares" aria-label="银行报价回执">
              <h3>各行最近回执</h3>
              <ul>
                <li v-for="report in bondReceipts" :key="report.source_id">
                  <strong>{{ operationalLabel(report.source_id) }}</strong> · {{ operationalLabel(report.last_outcome) }}
                  <small>{{ drawerTime(report.checked_at ?? report.captured_at) }}</small>
                  <small v-if="report.counts">请求 {{ report.counts.requested }} · 收到 {{ report.counts.received }} · 发布 {{ report.counts.published }} · 失败 {{ report.counts.failed }}</small>
                </li>
              </ul>
            </section>
            <section v-if="check.failed_items?.length" class="failed-shares" aria-label="失败份额">
              <h3>失败份额</h3>
              <ul>
                <li v-for="item in check.failed_items" :key="item.code">
                  <strong class="number">{{ item.code }}</strong> · {{ operationalReason(item.reason) }}
                  <small v-if="item.checked_at">{{ drawerTime(item.checked_at) }}</small>
                </li>
              </ul>
            </section>
            <PurchaseNoticeReview v-if="reviewPool(check)" :pool="reviewPool(check)!"
              @committed="emit('purchaseReviewCommitted')" />
            <details v-if="drawerReasons.get(check.lane)?.length" class="task-evidence">
              <summary>{{ formal ? '技术标识' : '技术依据' }}</summary>
              <ul><li v-for="code in drawerReasons.get(check.lane)" :key="code"><code>{{ code }}</code></li></ul>
            </details>
          </section>
          <p v-if="selectedHistory" class="snapshot-note">
            正式库历史回执<template v-if="selectedHistory.source_label"> · {{ operationalLabel(selectedHistory.source_label) }}</template> · {{ modes[selectedHistory.status] }} · {{ drawerTime(selectedHistory.checked_at ?? selectedHistory.scheduled_slot) }}
          </p>
          <CurveEvidence v-if="selected.lane === 'yield-curve' && !unconnected?.has(selected.lane) && (!formal || collectors?.weighted_yield)" :curve="collectors?.weighted_yield" />
        </template>
        <slot name="calendar-details" :active="selected?.lane === 'calendar'" />
        </RunTracePanel>
      </div>
    </dialog>
  </section>
</template>
<style scoped>
.collection-tasks { min-width: 0; padding: 16px clamp(12px, 2vw, 20px) 8px; border: 1px solid var(--pam-border-soft); }
.collection-tasks button { border-radius: var(--pam-pill-radius); }
.task-heading, .filter-row, .task-selects { display: flex; align-items: center; }
.task-heading { justify-content: space-between; }
.task-heading h2 { margin: 0; font-size: 16px; font-weight: 650; }
.task-heading small, .task-count { color: var(--pam-muted); font-size: 12px; }
.task-filters { display: grid; grid-template-columns: minmax(0,1fr); gap: 8px; margin: 12px 0; }
.filter-row { gap: 8px 12px; flex-wrap: wrap; }
.task-selects { flex-wrap: wrap; gap: 8px; max-width: 100%; }
.task-filters select, .task-filters input { min-height: 34px; border-radius: var(--pam-control-radius); }
.task-filters :is(select, input):is(:focus, :focus-visible) { border-color: var(--pam-focus); }
.task-filters select { padding: 5px 8px; width: 125px; min-width: 0; font-size: 12px; }
.task-filters select + select { width: 178px; }
.task-filters input { flex: 1 1 145px; min-width: 0; max-width: 230px; margin-left: auto; padding: 6px 10px; line-height: 1.55; }
.status-distribution { display: flex; flex: 1 1 220px; flex-wrap: wrap; justify-content: flex-end; gap: 4px; list-style: none; margin: 0; padding: 0; }
.collection-tasks table { min-width: 595px; width: 100%; border-collapse: collapse; table-layout: fixed; }
.cycle-col { width: 11%; }.state-col { width: 12.3%; }.output-col { width: 25%; }.date-col { width: 12.5%; }.action-col { width: 96px; }
.collection-tasks .task-action { white-space: normal; }
.task-action .detail { display: block; margin-left: auto; font-size: 12px; }
.collection-tasks th, .collection-tasks td { padding: 11px 8px; font-size: 12px; vertical-align: middle; text-align: left; }
.collection-tasks th:first-child { padding-left: 0; }
.collection-tasks :is(th,td):last-child { text-align: right; padding-right: 0; }
.collection-tasks tbody th { color: var(--pam-ink); }
.collection-tasks .frequency th { background: var(--pam-paper); padding: 8px; text-align: left; }
.frequency span { margin-left: 8px; font-weight: 400; color: var(--pam-muted); }.frequency span + span { margin-left: 12px; }
.task-name { display: block; font-size: 13px; font-weight: 650; }
.collection-tasks tbody th small { display: block; margin-top: 3px; color: var(--pam-muted); font-size: 11px; font-weight: 400; }
.task-schedule { overflow-wrap: anywhere; }
.number { font-family: var(--pam-numeric-font); font-variant-numeric: tabular-nums; }
.outcome { display: inline-flex; align-items: center; gap: 4px; padding: 3px 7px; border-radius: var(--pam-pill-radius); white-space: nowrap; font-size: 11px; font-weight: 600; line-height: 1.4; color: var(--pam-unknown); background: var(--pam-unknown-soft); }
.outcome::before { content: ''; width: 5px; height: 5px; border-radius: 50%; background: currentColor; }
.outcome:is([data-outcome='异常'], [data-outcome='失败']), :is([data-status='异常'], [data-status='失败']) .task-name { color: var(--pam-danger); }
.outcome:is([data-outcome='异常'], [data-outcome='失败']) { background: var(--pam-danger-soft); }
.outcome:is([data-outcome='未到期'], [data-outcome='采集中'], [data-outcome='运行中'], [data-outcome='部分成功']) { color: var(--pam-warning); background: var(--pam-warning-soft); }
.outcome:is([data-outcome='已发布'], [data-outcome='月度完成'], [data-outcome='成功'], [data-outcome='全部成功']) { color: var(--pam-success); background: var(--pam-success-soft); }
.micro { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; margin-top: 6px; font-size: 11px; overflow-wrap: anywhere; }
.micro button { font: inherit; color: var(--pam-link); border: 1px solid var(--pam-border-soft); background: var(--pam-surface); padding: 4px 6px; }
.micro button:disabled { color: var(--pam-muted); }
.micro .fault { color: var(--pam-danger); background: var(--pam-danger-soft); border-color: currentColor; font-weight: bold; }
.locate { margin-top: 4px; }
@media (max-width: 640px) { .micro button { min-height: 44px; } .locate { margin: 0 0 0 6px; } }
.task-output { color: var(--pam-muted); }
.mobile-label { display: none; }
.detail { color: var(--pam-link); border: 1px solid var(--pam-border-soft); background: var(--pam-surface); padding: 4px 8px; white-space: nowrap; font-weight: 650; }
.detail:hover { text-decoration: underline; }.task-count { margin: 0; padding: 10px 0 6px; }
dialog { position: fixed; inset: 0 0 0 auto; width: min(100%, 490px); max-width: none; height: 100dvh; max-height: none; margin: 0; padding: clamp(16px, 4vw, 26px); border: 0; border-left: 1px solid var(--pam-border); border-start-start-radius: var(--pam-radius); border-end-start-radius: var(--pam-radius); background: var(--pam-surface-solid, var(--pam-surface)); color: var(--pam-ink); box-shadow: var(--pam-dialog-shadow); overscroll-behavior: contain; }
.drawer-heading { display: flex; justify-content: space-between; align-items: start; gap: 15px; }
.drawer-heading h2 { font-size: 22px; margin: 5px 0 0; }.drawer-heading p { margin: 0; color: var(--pam-muted); }
.close { flex-shrink: 0; min-width: 52px; min-height: 36px; padding: 4px 8px; font-size: 13px; }
.schedule, .snapshot-note { margin: 11px 0 0; color: var(--pam-muted); font-size: 12px; }
.result-hint { margin: 15px 0 0; padding: 12px 13px; border-radius: var(--pam-control-radius); background: var(--pam-accent-soft); color: var(--pam-link); font-size: 13px; }
.result-hint[data-failed=true] { color: var(--pam-danger); background: var(--pam-danger-soft); }
.source-check { margin-top: 22px; }
.source-check h3 { margin: 0; font-size: 14px; }
.check-heading { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
.task-facts { display: grid; grid-template-columns: auto minmax(0, 1fr); margin: 22px 0 0; font-size: 13px; }
.task-facts dt, .task-facts dd { border-top: 1px solid var(--pam-border-soft); padding: 9px 0; }
.task-facts dt { font-weight: 600; padding-right: 14px; }.task-facts dd { margin: 0; text-align: right; font-variant-numeric: tabular-nums; }
.task-facts small { display: block; margin-top: 4px; color: var(--pam-muted); }
.failed-shares h3 { margin: 10px 0 6px; font-size: 14px; }
.failed-shares ul { margin: 0; padding: 0; list-style: none; font-size: 13px; }
.failed-shares li { padding: 8px 0; border-top: 1px solid var(--pam-border); }
.failed-shares small { display: block; margin-top: 3px; color: var(--pam-muted); overflow-wrap: anywhere; }
.task-evidence ul { margin: 6px 0 0; padding-inline-start: 20px; overflow-wrap: anywhere; }
@media(max-width:650px) {
  .collection-tasks { padding-top: 14px; }
  .task-filters { margin: 6px 0; gap: 5px; }
  .filter-row { min-width: 0; gap: 5px; }
  .task-filters input { flex-basis: 100%; max-width: none; margin-left: 0; }
  .task-status { gap: 4px; }
  .task-selects { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); width: 100%; }
  .task-selects select, .task-selects select + select { width: 100%; }
  .task-facts { grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr); }
  .task-facts dd { overflow-wrap: anywhere; }
  .status-distribution { justify-content: flex-start; }
  .collection-tasks .table-scroll { overflow: visible; }
  .collection-tasks .table-scroll table { display: block; min-width: 0; margin: 0; }
  .collection-tasks colgroup { display: none; }
  .collection-tasks .table-scroll thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  .collection-tasks .table-scroll tbody { display: grid; grid-template-columns: minmax(0,1fr); gap: 8px; }
  .collection-tasks tbody + tbody { margin-top: 16px; }
  .frequency, .collection-tasks .frequency th { display: block; min-width: 0; }
  .collection-tasks .frequency th { border: 0; border-radius: var(--pam-control-radius); white-space: normal; overflow-wrap: anywhere; }
  .frequency span.frequency-rule { display: block; margin: 3px 0 0; }
  .task-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: start;
    gap: 5px 8px;
    padding: 10px 12px;
    border: 1px solid var(--pam-border-soft);
    border-radius: var(--pam-control-radius);
    background: var(--pam-surface);
  }
  .collection-tasks .task-row > :is(th, td) { min-width: 0; padding: 0; border: 0; }
  .task-identity { overflow-wrap: anywhere; }
  .task-state { grid-area: 1 / 2; justify-self: end; }
  .task-reading { display: grid; grid-column: 1 / -1; grid-template-columns: 5em minmax(0, 1fr); gap: 6px; overflow-wrap: anywhere; }
  .task-row .task-identity + .task-reading { margin-top: 4px; }
  .mobile-label { display: inline; color: var(--pam-muted); }
  .task-action { grid-column: 1 / -1; display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
  .detail { min-height: 36px; padding: 4px 8px; }
}

dialog[open] {
  display: flex;
  flex-direction: column;
  height: var(--pam-vvh, 100dvh);
  padding: calc(var(--dialog-space, 24px) + var(--pam-safe-top)) calc(var(--dialog-space, 24px) + var(--pam-safe-right))
    calc(var(--dialog-space, 24px) + var(--pam-safe-bottom)) calc(var(--dialog-space, 24px) + var(--pam-safe-left));
  overflow: hidden;
}
.drawer-heading { position: sticky; top: 0; flex: none; background: var(--pam-surface); }
.task-body { min-height: 0; overflow-y: auto; overscroll-behavior: contain; }
@media (pointer: coarse) {
  .drawer-heading button, .task-action .detail { min-width: 44px; min-height: 44px; }
}

.collection-card .task-filters { background:var(--pam-glass-inset);border:1px solid var(--pam-border-soft);padding:8px 10px;border-radius:6px; }
@media(min-width:961px) {
  .collection-card .task-filters { display:flex; flex-wrap:wrap; gap:6px 16px; align-items:center; }
  .collection-card .filter-row { flex:1 1 auto; margin:0; }
  .collection-card .task-filters :is(button,input,select) {min-height:32px; padding-block:4px;}
}
.view-controls, .matrix-key { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 8px 0; font-size: 12px; }
.matrix { overflow: auto; max-height: 55vh; max-width: 100%; }
.matrix table { width: max-content; table-layout: auto; border-collapse: separate; border-spacing: 0; }
.matrix table :is(td, th) { padding: 2px; text-align: center; }
.matrix th { position: sticky; background: var(--pam-surface); z-index: 1; }
.matrix thead th { top: 0; writing-mode: vertical-rl; white-space: nowrap; font-variant-numeric: tabular-nums; }
.matrix tr th:first-child { left: 0; width: clamp(105px, 24vw, 190px); white-space: normal; overflow-wrap: anywhere; text-align: left; writing-mode: horizontal-tb; }
.matrix thead th:first-child { z-index: 2; }
[data-cell] { display: block; width: 26px; height: 28px; padding: 0; border: 0; border-radius: 4px; background: var(--pam-border-soft); }
[data-cell="正常"] { background: var(--pam-success); }
[data-cell="曾失败后恢复"] { background: var(--pam-warning); }
[data-cell="失败"] { background: var(--pam-danger); }
[data-cell="连续时段失败"] { background: var(--pam-danger); box-shadow: inset 0 0 0 3px var(--pam-ink); }
[data-cell="跳过"] { background: var(--pam-muted); }
.matrix-key i { display: inline-block; width: 11px; height: 11px; margin-right: 4px; }
.matrix button:is(:hover, :focus-visible, [aria-pressed=true]) { outline: 2px solid var(--pam-ink); outline-offset: 1px; }
@media(max-width:640px) { .matrix button { width: 36px; height: 40px; } }
</style>
