<script setup lang="ts">
import { snapshotCurrent, useSnapshotClock } from '../features/read/display-snapshot'
import GoalMilestones from '../components/GoalMilestones.vue'
import { maskMoney } from '../features/theme/privacy'
import RiskTimeline from '../features/risk/RiskTimeline.vue'
import RealPerformance from '../features/overview/RealPerformance.vue'
import { RouterLink } from 'vue-router'
import { computed, defineAsyncComponent, ref, watch, nextTick, onDeactivated } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api, ApiError } from '../api/client'
import { assetTrend, performancePeriods, preLaunchMonths, trendEnd, trendPeriods, windowStart, type PerformancePeriod, type TrendPeriod } from '../features/overview/trend'
import { showMinor } from '../features/finance/contracts'
import ChartPanel from '../components/ChartPanel.vue'
import TrendChart from '../components/TrendChart.vue'
import AssetTrendControls from '../components/AssetTrendControls.vue'
import MetricDelta from '../components/MetricDelta.vue'
import GoalPathBadge from '../components/GoalPathBadge.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import { goalData, metric, overviewData, readEnvelope, sameRun } from '../features/read/contracts'
import type { Envelope, Finding } from '../features/read/contracts'
import { bool, invalid, record, shape } from '../features/read/decode'
import { repaymentCoverage, minorAmount, repaymentLink } from '../features/finance/coverage'
import { amount, explain, fixedDecimal, label, percent, reason } from '../features/read/format'
import { intervalPosition } from '../features/read/interval'
import { loadMonthly } from '../features/read/monthly'
import type { AssetCategory } from '../features/read/daily-assets'
import { problem, useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
const PortfolioHoldingsOverview = defineAsyncComponent(() => import('../features/overview/PortfolioHoldingsOverview.vue'))
const props = defineProps<{ transport?: ReadTransport }>()
const client = props.transport ?? api
const performanceVisible = ref(false)
const performanceLoaded = ref(false)
const performancePeriod = ref<PerformancePeriod>('ALL')
function showPerformance() {
  performanceLoaded.value = true
  performanceVisible.value = true
}
const timeline = ref<InstanceType<typeof RiskTimeline>>()
const panel = ref<'风险记录' | '全资产持仓'>()
const sheet = ref<HTMLDialogElement>()
let opener: HTMLElement | null = null
let backdrop: boolean | null = null

async function showPanel(name: NonNullable<typeof panel.value>, event: Event) {
  opener = event.currentTarget as HTMLElement
  panel.value = name
  await nextTick()
  const dialog = sheet.value
  if (!dialog || dialog.open || !panel.value) return
  if (dialog.showModal) dialog.showModal()
  else dialog.open = true
}
function closePanel() {
  if (!panel.value) return
  if (sheet.value?.close) sheet.value.close()
  else if (sheet.value) sheet.value.open = false
  panel.value = undefined
  opener?.focus({ preventScroll: true })
  opener = null
}
function closeOnBackdrop(event: MouseEvent) {
  const outside = backdrop ?? event.detail === 0
  backdrop = null
  const bounds = sheet.value?.getBoundingClientRect()
  if (outside && bounds && (event.clientX < bounds.left || event.clientX >= bounds.right ||
    event.clientY < bounds.top || event.clientY >= bounds.bottom)) closePanel()
}
onDeactivated(closePanel)
function reproductionFailed(raw:unknown) {
  const value=record(raw)
  return value.calculation_reproduced === false || value.baseline_parity_ok === false
}
async function summary() {
  const path = '/api/v1/overview/bootstrap/'
  try {
    const value = await client.request(path)
    if (value !== undefined) return { value, inline: true, cash: null }
  } catch (error) {
    if (!(error instanceof ApiError && error.status === 404)
      && !(error instanceof Error && error.message === 'No synthetic fixture for ' + path)) throw error
  }
  const [main, cash] = await Promise.allSettled([client.request('/api/v1/overview/'), client.request('/api/v1/cash/')])
  if (main.status === 'rejected') throw main.reason
  return { value: main.value, inline: false, cash }
}
async function loadOverview() {
  const { value, inline, cash: cashResult } = await summary()
  const overview = readEnvelope(value, 'asset-read-v1',
    raw => ({...overviewData(raw), unreproduced:reproductionFailed(raw)}))
  let denominator: boolean | null = null, denominatorProblem = ''
  const snapshots = [{ label: '总览估值与风险', snapshot: overview.snapshot }]
  const extra = inline ? record(record(value).data) : null
  const inlineReturns = extra ? returnSources.map(source =>
    returnRow(record(extra.asset_returns)[source.path], source)) : null
  if (extra) denominator = bool(extra.emergency_in_strategic_denominator)
  else if (cashResult) try { if (cashResult.status === 'rejected') throw cashResult.reason
    const cash = readEnvelope(cashResult.value, 'asset-read-v1', shape({ emergency_in_strategic_denominator: bool })); sameRun(overview, cash)
    snapshots.push({ label: '现金配置', snapshot: cash.snapshot })
    denominator = cash.data.emergency_in_strategic_denominator
  } catch (cause) { denominatorProblem = problem(cause) }
  return { snapshots, inlineReturns, overview, denominator, denominatorProblem }
}
const page = useResource(loadOverview, { key: 'overview:summary', transport: client })
const goals = useResource(async () => readEnvelope(await client.request('/api/v1/goals/'),
  'risk-goal-read-v1', goalData), { key: 'overview:goals', transport: client })
const coverage = useResource(async () => readEnvelope(await client.request('/api/v1/finance/coverage/'),
  'asset-read-v1', raw => {
    const decoded = repaymentCoverage(raw)
    if (reproductionFailed(raw) || reproductionFailed(record(raw).forecast)) return invalid()
    return decoded
  }), { key: 'overview:coverage', transport: client })
const history = useResource(() => loadMonthly(client, 'all'),
  { key: 'overview:full-monthly-trend', transport: client }, { immediate: false })
const data = computed(() => page.value.value?.overview.data)
const state = computed(() => {
  const main = page.value.value
  if (!main) return null
  const { overview } = main
  const snapshots = [...main.snapshots]
  function matching<T>(label: string, response: Envelope<T> | null, error: string) {
    if (!response || error) return null
    sameRun(overview, response)
    snapshots.push({ label, snapshot: response.snapshot ?? null })
    return response
  }
  let goalProblem = goals.error.value, goal = null, forecast = null
  try { goal = matching('长期目标', goals.value.value, goalProblem) }
  catch (cause) { goalProblem = problem(cause) }
  try { forecast = matching('偿债覆盖', coverage.value.value, coverage.error.value) }
  catch { /* A different run cannot establish repayment coverage. */ }
  return { ...main, snapshots, goal, goalProblem, coverage: forecast?.data,
    monthly: history.value.value ?? { points: [], partial: false } }
})
const returnSources = [
  { path: 'bonds', field: 'cost_xirr', key: 'bond_portfolio.cost_xirr', name: '债券成本年化' },
  { path: 'equity', field: 'unrealized_return', key: 'equity.unrealized_return', name: '股票浮动收益率' },
  { path: 'gold', field: 'unrealized_return', key: 'gold.unrealized_return', name: '黄金浮动收益率' },
]
function returnRow(raw: unknown, source: typeof returnSources[number]) {
  const value = raw === undefined ? null : metric(raw)
  if (value && (value.metric_key !== source.key || !['fraction', 'DECIMAL_RATE'].includes(value.unit))) return invalid()
  return { value: value?.state === 'EVALUATED' ? value.value : null,
    missing: value ? reason(value.not_evaluated_reason) : '本批次未提供', failed: false }
}
const returns = useResource(async () => {
  const overview = page.value.value?.overview
  if (!overview || page.value.value?.inlineReturns) return null
  return Promise.all(returnSources.map(async source => {
    try {
      const response = readEnvelope(await client.request(`/api/v1/${source.path}/`), 'asset-read-v1',
        data => returnRow(record(data)[source.field], source))
      sameRun(overview, response)
      return response.data
    } catch (cause) {
      return { value: null, missing: problem(cause), failed: true }
    }
  }))
}, { key: () => {
  const overview = page.value.value?.overview
  return overview && !page.value.value?.inlineReturns ? `overview:returns:${overview.run_id}:${overview.strategy_version_id}:${overview.data_generation}` : ''
}, transport: client })
const returnSummary = computed(() => {
  const rows = state.value?.inlineReturns ?? returns.value.value
  const combinedFunds = rows?.[1]?.value != null && rows?.[2]?.value != null
  return rows?.map((row, index) => {
    const name = index === 2 && combinedFunds ? '黄金' : returnSources[index]!.name
    if (row.value === null) return { name, value: null, suffix: '—（' + row.missing + '）。', tone: '' }
    const value = percent(row.value, 2)
    const tone = value === '0.00' ? 'neutral' : value.startsWith('-') ? 'negative' : 'positive'
    const sign = index > 0 && tone === 'positive' ? '+' : ''
    return { name, value: sign + value + '%', suffix: index === 1 && combinedFunds ? '，' : '。', tone: 'signed-' + tone }
  })
})
const allocations = computed(() => data.value ? [
  { key: 'equity' as const, name: '股票', path: '/equity', color: 'var(--pam-equity, #547edb)', marketValue: data.value.equity.value, weight: data.value.top_level_weights.equity },
  { key: 'bond' as const, name: '债券', path: '/bonds', color: 'var(--pam-bond, #2b9a83)', marketValue: data.value.bond.value, weight: data.value.top_level_weights.bond },
  { key: 'gold' as const, name: '黄金', path: '/gold', color: 'var(--pam-gold, #c48a23)', marketValue: data.value.gold.value, weight: data.value.top_level_weights.gold },
  { key: 'cash' as const, name: '现金', path: '/cash', color: 'var(--pam-cash, #886bc4)', marketValue: data.value.cash_total.value, weight: data.value.top_level_weights.cash },
] : [])
const trendPeriod = ref<TrendPeriod>('6m')
const trendCategory = ref<AssetCategory>('total_assets')
function hasChartWeight(weight: (typeof allocations.value)[number]['weight']) {
  return weight.state === 'EVALUATED' && weight.value !== null && Number(weight.value) >= 0 && Number(weight.value) <= 1
}
const completeWeights = computed(() => allocations.value.length === 4 && allocations.value.every(({ weight }) => hasChartWeight(weight)))
function shortPercent(value: string) {
  return percent(value, 2).replace(/\.?0+$/, '')
}
function targetRange(range?: { lower: string | null; upper: string | null }) {
  if (range?.lower != null && range.upper != null) return shortPercent(range.lower) + '–' + shortPercent(range.upper) + '%'
  if (range?.lower != null) return '≥ ' + shortPercent(range.lower) + '%'
  if (range?.upper != null) return '≤ ' + shortPercent(range.upper) + '%'
  return '未设置'
}
function bandStyle(range?: { lower: string | null; upper: string | null }) {
  if (range?.lower == null && range?.upper == null) return { display: 'none' }
  return { left: Number(range?.lower ?? 0) * 100 + '%', right: (1 - Number(range?.upper ?? 1)) * 100 + '%' }
}
function bandStatus(item: (typeof allocations.value)[number]) {
  const range = data.value?.target_ranges[item.key]
  if (!range || !hasChartWeight(item.weight) || uncertain.value) return '待核验'
  if (range.lower != null && Number(item.weight.value) < Number(range.lower)) return '低于目标'
  if (range.upper != null && Number(item.weight.value) > Number(range.upper)) return '高于目标'
  return range.lower == null && range.upper == null ? '未设置' : '区间内'
}
function groupAmount(value: string) {
  const [whole, fraction] = value.split('.')
  return maskMoney(whole!.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (fraction === undefined ? '' : '.' + fraction))
}
function money(value: string | null | undefined) {
  return value == null ? '—' : groupAmount(fixedDecimal(value, 2))
}
function leadFinding(module: string) {
  const known = data.value?.known_findings.filter(row => row.definition.module === module) ?? []
  return known.find(row => row.status === 'RED') ?? known.find(row => row.status === 'YELLOW')
    ?? data.value?.unknown_rules.find(row => row.definition.module === module) ?? known.find(row => row.status === 'GREEN')
}
const allocation = computed(() => leadFinding('ALLOCATION'))
const duration = computed(() => leadFinding('BOND_DURATION'))
const uncertain = computed(() => !!outdated.value.length || !!page.error.value || data.value?.unreproduced || data.value?.data_status !== 'FRESH')
function issueState(row?: Finding) {
  if (row?.status === 'GREEN' && (uncertain.value || intervalPosition(row.current,row.target)?.direction !== 'WITHIN' ||
      !row.applicable || row.missing_dependency_ids.length || !row.input_hash ||
      row.strategy_version_ref.id !== state.value?.overview.strategy_version_id ||
      !data.value?.evaluation_coverage.complete)) return 'NOT_EVALUATED'
  return row?.status
}
function issueStatus(row?: Finding) {
  if (!row || issueState(row) === 'NOT_EVALUATED') return '待核验'
  const position = intervalPosition(row.current, row.target)
  if (position?.direction === 'LOW') return '低于目标'
  if (position?.direction === 'HIGH') return '高于目标'
  return label(row.status)
}
function issueDescription(row: Finding | undefined, name: string) {
  if (name === '债券久期' && row?.status === 'NOT_EVALUATED' && row.reason === 'TARGET_OR_TOLERANCE_MISSING') {
    const current = row.current == null ? '' : `当前修正久期 ${explain(row.current, 'years', 2)}，`
    return current + '达标区间或容忍度尚未设置，请在「计算参数 → 债券控制」配置。'
  }
  if (!row || row.current == null) return name + '暂无法判断。'
  const unit = row.definition.unit
  const subject = name === '资产配置' ? label(row.definition.scope) + '占比' : '修正久期'
  const range = row.target == null ? '未提供' : explain(row.target, unit, 2)
  const position = intervalPosition(row.current, row.target)
  let description = subject + ' ' + explain(row.current, unit, 2) + '，目标区间 ' + range + '。'
  if (position && position.direction !== 'WITHIN') {
    const distance = unit === 'fraction' || unit === 'DECIMAL_RATE' ? percent(position.distance, 2) + ' 个百分点' : amount(position.distance, unit, 2)
    description += (position.direction === 'HIGH' ? '超出上限 ' : '距下限 ') + distance + '。'
  }
  if (issueState(row) === 'NOT_EVALUATED') description += '本期暂无法判断。'
  return description
}
const repayment = computed(() => {
  const forecast = state.value?.coverage?.forecast
  const gap = forecast?.payments.find(row => BigInt(row.shortfall_minor) > 0n)
  if (gap) return { date: gap.date, status: '有缺口', state: 'YELLOW', text: gap.date + ' 应还 ' + minorAmount(gap.same_day_total_minor) + '，缺口 ' + minorAmount(gap.shortfall_minor) + '。' }
  if (forecast?.state !== 'READY') return { status: '待核验', state: '', text: forecast?.payments.length ? '尚有期数缺少偿债预测依据' : '缺少同批偿债预测' }
  if (uncertain.value || forecast.reason) return { status:'待核验', state:'', text:'预测依据未确认，暂不能判断是否无缺口。' }
  return { status: '无缺口', state: 'GREEN', text: '已知到期款项无缺口。' }
})
const trendEndDate = computed(() => state.value ? trendEnd(state.value.overview.valuation_date,
  data.value?.daily_series ?? [], state.value.monthly.points) : '')
const trendStart = computed(() => trendEndDate.value ? windowStart(trendEndDate.value, trendPeriod.value) : '')
const monthlyFallback = computed(() => state.value ? preLaunchMonths(state.value.monthly.points,
  data.value?.daily_series ?? [], trendStart.value, trendEndDate.value) : [])
const mayNeedMonthly = computed(() => !!data.value && (!data.value.daily_series.length || !trendStart.value
  || trendStart.value < data.value.daily_series[0]!.business_date))
watch(mayNeedMonthly, needed => { if (needed) void history.ensure() }, { immediate: true })
const resources = () => [page, goals, coverage, ...(mayNeedMonthly.value ? [history] : [])]
function refreshOverview() { return Promise.all(resources().map(resource => resource.refresh())) }
useAutoRefresh(refreshOverview, () => resources().some(resource => resource.busy.value), 60_000,
  () => resources().some(resource => resource.error.value))
const trend = computed(() => assetTrend('资产走势', trendCategory.value, data.value?.daily_series ?? [],
  monthlyFallback.value, trendStart.value, true))
const goalOpen = ref(false)
function toggleGoal(event: Event) {
  goalOpen.value = (event.currentTarget as HTMLDetailsElement).open
}
const path = computed(() => {
  const goal = state.value?.goal
  return { title: '目标假设路径', description: '服务端规划假设路径，不代表保证收益或交易建议。', unit: '元',
    dates: goal?.data.path_points.map(point => `距估值 ${fixedDecimal(point.years, 0)} 年`) ?? [],
    series: [{ name: '规划资产', values: goal?.data.path_points.map(point => point.assets.value) ?? [] }],
    basis: '年末连续规划近似；保持当前估值批次的原策略假设', provenance: [],
    strategy_version_ref: goal ? { entity_type: 'strategy_version', id: goal.strategy_version_id, version: null } : null }
})
const sources = computed(() => state.value?.snapshots ?? [])
const clock = useSnapshotClock(() => sources.value.map(item => item.snapshot))
const outdated = computed(() => sources.value.flatMap(({ label, snapshot }) =>
  snapshot && !snapshotCurrent(snapshot, clock.value) ? [{ label, snapshot }] : []))
</script>
<template>
  <div class="read-page overview-page">
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!state" :received-at="page.receivedAt.value" @retry="refreshOverview" />
    <template v-if="state && data">
      <h1 class="visually-hidden">资产总览</h1>
      <section class="bento-card overview-balances" aria-label="资产总量">
        <header class="overview-net">
          <h2>净资产</h2>
          <strong data-metric-value>{{ money(data.net_assets?.value) }} 元</strong>
          <MetricDelta :value="data.previous_day_delta?.net_worth" :date="data.previous_day_delta?.business_date"
            :label="data.previous_day_delta?.business_date ? '较 ' + data.previous_day_delta.business_date.slice(5) : undefined" />
          <span class="pending">在途资金 {{ money(data.pending_investment?.value) }} 元</span>
          <time :datetime="state.overview.valuation_date">估值日 {{ state.overview.valuation_date }}</time>
          <details v-if="outdated.length" data-snapshot-badge>
            <summary>{{ outdated.some(item => item.snapshot.state === 'ERROR') ? '快照更新失败' : '快照已过期' }}</summary>
            <div v-for="{ label, snapshot } in outdated" :key="label">
              来源 {{ label }} · 生成时间（北京）<time :datetime="snapshot.generated_at">{{ new Date(snapshot.generated_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) }}</time> · 原因 {{ snapshot.reason || (snapshot.state === 'ERROR' ? '更新失败' : '超过有效期') }}
            </div>
          </details>
          <small v-if="data.net_assets?.value === null">无法可靠评估：{{ reason(data.net_assets.not_evaluated_reason) }}</small>
        </header>
        <section class="trend-panel" aria-labelledby="trend-heading">
          <h2 id="trend-heading" class="visually-hidden">{{ performanceVisible ? '真实收益' : '资产走势' }}</h2>
          <div class="trend-toolbar">
            <div class="trend-periods analysis-switch" role="group" aria-label="分析视图">
              <button type="button" :aria-pressed="!performanceVisible" @click="performanceVisible = false">资产走势</button>
              <button type="button" :aria-pressed="performanceVisible" @click="showPerformance">真实收益</button>
            </div>
            <div v-if="!performanceVisible" class="panel-head trend-filter-group">
              <AssetTrendControls v-model="trendCategory" />
              <div class="trend-periods" role="group" aria-label="走势区间">
                <button v-for="period in trendPeriods" :key="period.value" type="button" :aria-pressed="trendPeriod === period.value" @click="trendPeriod = period.value">{{ period.label }}</button>
              </div>
            </div>
            <div v-else class="trend-periods performance-periods" role="group" aria-label="绩效区间">
              <button v-for="item in performancePeriods" :key="item.value" type="button" :aria-pressed="performancePeriod === item.value" @click="performancePeriod = item.value">{{ item.label }}</button>
            </div>
          </div>
          <RealPerformance v-if="performanceLoaded" v-show="performanceVisible" v-model:period="performancePeriod" hide-period-controls :client="client" :run-id="state.overview.run_id" />
          <div v-if="!performanceVisible">
            <ResourceFeedback v-if="mayNeedMonthly" :busy="history.busy.value" :error="history.error.value" :has-value="!!history.value.value" :received-at="history.receivedAt.value" @retry="history.refresh" />
            <TrendChart v-if="trend.dates.length" class="compact-trend" :chart="trend" />
            <p v-else-if="!history.busy.value && !history.error.value" class="read-note">所选区间暂无估值记录。</p>
            <p v-if="monthlyFallback.length && state.monthly.partial" role="status" class="read-note">部分历史不可用，曲线保留空段。</p>
          </div>
        </section>
        <div class="balance-foot">
          <div role="group" aria-label="总资产">总资产（元）
            <strong data-metric-value>{{ money(data.personal_total.value) }}</strong>
            <MetricDelta :value="data.previous_day_delta?.total_assets" :date="data.previous_day_delta?.business_date" />
            <small v-if="data.personal_total.value === null">{{ reason(data.personal_total.not_evaluated_reason) }}</small>
          </div>
          <div>未偿本金（元）
            <strong data-metric-value>{{ state.coverage?.forecast.outstanding_principal_minor == null ? '—' : groupAmount(showMinor(state.coverage.forecast.outstanding_principal_minor)) }}</strong>
            <MetricDelta :value="data.previous_day_delta?.debt_principal" :date="data.previous_day_delta?.business_date" />
          </div>
          <div>战略配置基数（元）
            <strong data-metric-value>{{ money(data.strategic_base.value) }}</strong>
            <small v-if="data.strategic_base.value === null">{{ reason(data.strategic_base.not_evaluated_reason) }}</small>
          </div>
        </div>
      </section>
      <section class="bento-card allocation-panel" aria-labelledby="strategic-heading">
        <div class="panel-head">
          <h2 id="strategic-heading">资产配置</h2>
          <button type="button" aria-haspopup="dialog" @click="showPanel('全资产持仓', $event)">全资产持仓 ›</button>
        </div>
        <div class="allocation-bar" aria-label="战略配置比例">
          <template v-if="completeWeights"><span v-for="item in allocations" :key="item.key" :style="{ width: percent(item.weight.value) + '%', backgroundColor: item.color }" /></template>
        </div>
        <div class="allocation-grid">
          <RouterLink v-for="item in allocations" :key="item.key" class="allocation-card" :style="{ '--asset': item.color }" :to="item.path">
            <div><span class="allocation-name">{{ item.name }}</span><small>{{ bandStatus(item) }}</small></div>
            <div><strong class="allocation-weight">{{ hasChartWeight(item.weight) ? shortPercent(item.weight.value!) + '%' : '—' }}</strong>
              <small>{{ money(item.marketValue) }} 元</small></div>
            <span class="target-track" aria-hidden="true">
              <i :style="bandStyle(data.target_ranges[item.key])" />
              <b v-if="hasChartWeight(item.weight)" :style="{ left: percent(item.weight.value) + '%' }" />
            </span>
            <small class="allocation-target">目标 {{ targetRange(data.target_ranges[item.key]) }}</small>
          </RouterLink>
        </div>
        <p v-if="state.denominatorProblem" role="alert">{{ state.denominatorProblem }}</p>
      </section>
      <section class="bento-card attention-card" aria-label="资产与偿债提示">
        <div class="panel-head">
          <h2>关注事项</h2>
          <button type="button" aria-haspopup="dialog" :aria-description="timeline?.unread ? '未读' : undefined" aria-label="风险记录 ›" @click="showPanel('风险记录', $event)">
            <small v-if="timeline?.unread">未读</small> 风险记录 ›
          </button>
        </div>
        <p v-if="uncertain" class="basis">估值依据过期或不完整，以下结果待核验。</p>
        <div class="issue-list">
          <article :data-issue-state="issueState(allocation)">
            <div class="issue-title"><h3>资产配置</h3><span class="issue-status" :data-state="issueState(allocation)">{{ issueStatus(allocation) }}</span></div>
            <p>{{ issueDescription(allocation, '资产配置') }}</p>
          </article>
          <article :data-issue-state="issueState(duration)">
            <div class="issue-title"><h3>债券久期</h3><span class="issue-status" :data-state="issueState(duration)">{{ issueStatus(duration) }}</span></div>
            <p>{{ issueDescription(duration, '债券久期') }}</p>
          </article>
          <article class="overview-returns" aria-labelledby="returns-heading">
            <div class="issue-title"><h3 id="returns-heading">收益</h3><span class="issue-status">双口径</span></div>
            <p v-if="!returnSummary" role="status">正在读取收益。</p>
            <p v-else>
              <template v-for="row in returnSummary" :key="row.name">{{ row.name }} <span v-if="row.value !== null" :class="outdated.length ? undefined : row.tone">{{ row.value }}</span>{{ row.suffix }}</template>
              <button v-if="returns.value.value?.some(item => item.failed)" type="button" :disabled="returns.busy.value" @click="returns.refresh">重试读取</button>
            </p>
          </article>
          <article :data-issue-state="repayment.state">
            <div class="issue-title"><h3>偿债覆盖</h3><span class="issue-status" :data-state="repayment.state">{{ repayment.status }}</span></div>
            <p>{{ repayment.text }}</p>
          </article>
        </div>
      </section>
      <section class="bento-card goal-panel" aria-label="长期目标">
        <div><h2>长期目标进度</h2>
          <p v-if="state.goalProblem" role="alert">{{ state.goalProblem }}</p>
          <template v-if="state.goal">
            <p v-if="!state.goal.data.assumptions.enabled">目标已关闭</p>
            <p v-else>目标净资产 {{ state.goal.data.target_assets.value === null ? '未提供' : money(state.goal.data.target_assets.value) + ' 元' }}</p>
          </template>
        </div>
        <template v-if="state.goal?.data.assumptions.enabled">
          <template v-if="state.goal.data.completion.value !== null">
            <div class="goal-track"><progress max="1" :value="state.goal.data.completion.value" aria-label="长期目标完成度" />
            <GoalMilestones /></div>
            <strong class="goal-ratio">{{ percent(state.goal.data.completion.value, 2) }}%</strong>
          </template>
          <p v-else class="goal-unavailable">无法可靠评估：{{ reason(state.goal.data.completion.not_evaluated_reason) }}</p>
        </template>
        <details v-if="state.goal?.data.assumptions.enabled || state.goal?.data.path_points.length" class="goal-details" @toggle="toggleGoal">
          <summary>目标假设路径</summary>
          <template v-if="state.goal">
            <p>剩余 {{ state.goal.data.remaining_years.value === null ? '未知' : fixedDecimal(state.goal.data.remaining_years.value, 0) }} 年</p>
            <GoalPathBadge :status="state.goal.data.path_status" :reason="reason(state.goal.data.not_evaluated_reason)" />
            <ChartPanel v-if="goalOpen && state.goal.data.path_points.length" :chart="path" :show-data-table="false" />
            <p v-if="!state.goal.data.path_points.length">目标路径暂不可评估。</p>
          </template>
        </details>
      </section>
      <dialog ref="sheet" class="overview-sheet" :class="{ wide: panel === '全资产持仓' }" aria-labelledby="sheet-heading"
        @cancel.prevent="closePanel" @mousedown="backdrop = $event.target === $event.currentTarget" @click.self="closeOnBackdrop">
        <div class="sheet-body" tabindex="-1" autofocus>
          <h2 v-if="panel" id="sheet-heading" class="visually-hidden">{{ panel }}</h2>
          <RiskTimeline ref="timeline" :run-id="state.overview.run_id" :summary="state.overview.data" :key="state.overview.run_id" @close="closePanel" :open="panel === '风险记录'" :client="client" />
          <PortfolioHoldingsOverview v-if="panel === '全资产持仓'" :client="client" :snapshot="state.overview" />
          <details v-if="panel === '全资产持仓'" class="related">
            <summary>相关页面与资金操作</summary>
            <nav aria-label="资金操作" @click="closePanel">
              <RouterLink to="/cash?action=calibrate">余额校对</RouterLink>
              <RouterLink to="/cash?action=event">支出校对</RouterLink>
              <RouterLink to="/cash?action=salary">工资状态</RouterLink>
              <RouterLink to="/cash">现金</RouterLink>
              <RouterLink to="/strategy">计算参数</RouterLink>
              <RouterLink :to="repaymentLink(repayment.date)">偿债覆盖</RouterLink>
            </nav>
              <nav aria-label="相关页面" @click="closePanel">
                <RouterLink to="/strategy?tab=execution">配置偏差</RouterLink>
                <RouterLink to="/equity#fund-overlap">基金重合下限</RouterLink>
                <RouterLink to="/bonds">债券明细</RouterLink>
                <RouterLink to="/strategy?tab=execution#scenario-comparison">利率冲击</RouterLink>
                <RouterLink to="/history">历史报告</RouterLink>
                <RouterLink to="/cash?tab=liabilities#repayment-timeline">还款时间线</RouterLink>
              </nav>
          </details>
        </div>
        <footer><button type="button" @click="closePanel">关闭</button></footer>
      </dialog>
    </template>
  </div>
</template>

<style scoped src="../features/overview/overview.css"></style>
