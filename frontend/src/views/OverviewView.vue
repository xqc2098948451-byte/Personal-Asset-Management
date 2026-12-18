<script setup lang="ts">
import { snapshotCurrent, useSnapshotClock } from '../features/read/display-snapshot'
import PortfolioHoldingsOverview from '../features/overview/PortfolioHoldingsOverview.vue'
import GoalMilestones from '../components/GoalMilestones.vue'
import { maskMoney } from '../features/theme/privacy'
import RiskTimeline from '../features/risk/RiskTimeline.vue'
import RealPerformance from '../features/overview/RealPerformance.vue'
import MetricBadge from '../components/MetricBadge.vue'
import LineIcon from '../components/LineIcon.vue'
import { RouterLink } from 'vue-router'
import { computed, ref, nextTick, onDeactivated } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import { assetTrend, performancePeriods, preLaunchMonths, trendEnd, trendPeriods, windowStart, type PerformancePeriod, type TrendPeriod } from '../features/overview/trend'
import { showMinor } from '../features/finance/contracts'
import ChartPanel from '../components/ChartPanel.vue'
import TrendChart from '../components/TrendChart.vue'
import AssetTrendControls from '../components/AssetTrendControls.vue'
import MetricDelta from '../components/MetricDelta.vue'
import GoalPathBadge from '../components/GoalPathBadge.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import { goalData, metric, overviewData, readEnvelope, sameRun } from '../features/read/contracts'
import type { Envelope, Finding, Goal } from '../features/read/contracts'
import { bool, invalid, record, shape } from '../features/read/decode'
import { repaymentCoverage, minorAmount, repaymentLink } from '../features/finance/coverage'
import { amount, explain, fixedDecimal, label, percent, reason } from '../features/read/format'
import { intervalPosition } from '../features/read/interval'
import { loadMonthly } from '../features/read/monthly'
import type { AssetCategory } from '../features/read/daily-assets'
import { problem, useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
const props = defineProps<{ transport?: ReadTransport }>()
const client = props.transport ?? api
const expanded = ref<string[]>([])
function toggleIssue(name: string) {
  expanded.value = expanded.value.includes(name) ? expanded.value.filter(item => item !== name) : [...expanded.value, name]
}
const performanceVisible = ref(false)
const performanceLoaded = ref(false)
const performancePeriod = ref<PerformancePeriod>('ALL')
function showPerformance() {
  performanceLoaded.value = true
  performanceVisible.value = true
}
const timeline = ref<InstanceType<typeof RiskTimeline>>()
const panel = ref<'更多' | '风险记录' | '投资持仓'>()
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
async function loadOverview() {
  const overview = readEnvelope(await client.request('/api/v1/overview/'), 'asset-read-v1',
    raw => ({...overviewData(raw), unreproduced:reproductionFailed(raw)}))
  let goal: Envelope<Goal> | null, goalProblem = '', denominator: boolean | null = null, denominatorProblem = '', coverage: ReturnType<typeof repaymentCoverage> | null = null
  const snapshots = [{ label: '总览估值与风险', snapshot: overview.snapshot }]
  const results = await Promise.allSettled([client.request('/api/v1/goals/'), client.request('/api/v1/cash/'), client.request('/api/v1/finance/coverage/')])
  try { if (results[0].status === 'rejected') throw results[0].reason
    goal = readEnvelope(results[0].value, 'risk-goal-read-v1', goalData); sameRun(overview, goal)
    snapshots.push({ label: '长期目标', snapshot: goal.snapshot ?? null })
  } catch (cause) { goal = null; goalProblem = problem(cause) }
  try { if (results[1].status === 'rejected') throw results[1].reason
    const cash = readEnvelope(results[1].value, 'asset-read-v1', shape({ emergency_in_strategic_denominator: bool })); sameRun(overview, cash)
    snapshots.push({ label: '现金配置', snapshot: cash.snapshot })
    denominator = cash.data.emergency_in_strategic_denominator
  } catch (cause) { denominatorProblem = problem(cause) }
  if (results[2].status === 'fulfilled') {
    try {
      const response = readEnvelope(results[2].value, 'asset-read-v1', raw => {
        const decoded = repaymentCoverage(raw)
        if (reproductionFailed(raw) || reproductionFailed(record(raw).forecast)) return invalid()
        return decoded
      })
      sameRun(overview, response)
      snapshots.push({ label: '偿债覆盖', snapshot: response.snapshot })
      coverage = response.data
    } catch { coverage = null }
  }
  return { snapshots, overview, goal, goalProblem, denominator, denominatorProblem, coverage }
}
const page = useResource(loadOverview, { key: 'overview:summary', transport: client })
const history = useResource(() => loadMonthly(client, 'all'), { key: 'overview:full-monthly-trend', transport: client })
const state = computed(() => page.value.value ? { ...page.value.value, monthly: history.value.value ?? { points: [], partial: false } } : null)
const data = computed(() => state.value?.overview.data)
const returnSources = [
  { path: 'bonds', field: 'cost_xirr', key: 'bond_portfolio.cost_xirr', name: '债券成本年化' },
  { path: 'equity', field: 'unrealized_return', key: 'equity.unrealized_return', name: '股票浮动收益率' },
  { path: 'gold', field: 'unrealized_return', key: 'gold.unrealized_return', name: '黄金浮动收益率' },
]
const returns = useResource(async () => {
  const overview = page.value.value?.overview
  if (!overview) return null
  return Promise.all(returnSources.map(async source => {
    try {
      const response = readEnvelope(await client.request(`/api/v1/${source.path}/`), 'asset-read-v1', data => {
        const raw = record(data)[source.field]
        if (raw === undefined) return null
        const value = metric(raw)
        if (value.metric_key !== source.key || !['fraction', 'DECIMAL_RATE'].includes(value.unit)) return invalid()
        return value
      })
      sameRun(overview, response)
      const value = response.data
      return { value: value?.state === 'EVALUATED' ? value.value : null,
        missing: value ? reason(value.not_evaluated_reason) : '本批次未提供', failed: false }
    } catch (cause) {
      return { value: null, missing: problem(cause), failed: true }
    }
  }))
}, { key: () => {
  const overview = page.value.value?.overview
  return overview ? `overview:returns:${overview.run_id}:${overview.strategy_version_id}:${overview.data_generation}` : ''
}, transport: client })
const returnSummary = computed(() => {
  const rows = returns.value.value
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
useAutoRefresh(() => Promise.all([page.refresh(), history.refresh()]), () => page.busy.value || history.busy.value)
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
const mayNeedMonthly = computed(() => !data.value?.daily_series.length || !trendStart.value
  || trendStart.value < data.value.daily_series[0]!.business_date)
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
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!state" :received-at="page.receivedAt.value" @retry="page.refresh" />
    <template v-if="state && data">
      <h1 class="visually-hidden">资产总览</h1>
      <section class="overview-balances" aria-label="资产总量">
        <div class="overview-topline"><span>估值业务日</span><time :datetime="state.overview.valuation_date">{{ state.overview.valuation_date }}</time>
          <details v-if="outdated.length" data-snapshot-badge>
            <summary>{{ outdated.some(item => item.snapshot.state === 'ERROR') ? '快照更新失败' : '快照已过期' }}</summary>
            <div v-for="{ label, snapshot } in outdated" :key="label">
              来源 {{ label }} · 生成时间（北京）<time :datetime="snapshot.generated_at">{{ new Date(snapshot.generated_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) }}</time> · 原因 {{ snapshot.reason || (snapshot.state === 'ERROR' ? '更新失败' : '超过有效期') }}
            </div>
          </details>
        </div>
        <div class="common-card bento-card overview-kpi overview-net">
          <svg class="overview-hero-art" viewBox="0 0 320 208" aria-hidden="true" focusable="false">
            <path d="M100 220C112 110 244 152 320 12M126 220C138 114 258 164 331 39M152 220C166 132 274 176 347 64M180 220C199 156 289 192 362 89M208 220C234 175 309 205 383 112" />
          </svg>
          <h2 class="kpi-label"><MetricBadge name="scale" />净资产</h2>
          <p class="net-amount metric-line">
            <span class="metric-main"><strong data-metric-value>{{ money(data.net_assets?.value) }}</strong> <small class="metric-secondary">元</small></span>
          </p>
          <MetricDelta :value="data.previous_day_delta?.net_worth" :date="data.previous_day_delta?.business_date" />
          <p v-if="data.net_assets?.value === null" class="metric-note">无法可靠评估：{{ reason(data.net_assets.not_evaluated_reason) }}</p>
        </div>
        <div class="bento-card overview-kpi" role="group" aria-label="总资产">
          <div class="kpi-label">
            <MetricBadge name="vault" />
            总资产
          </div>
          <p class="metric-line">
            <span class="metric-main"><strong data-metric-value>{{ money(data.personal_total.value) }}</strong> <small class="metric-secondary">元</small></span>
          </p>
          <MetricDelta :value="data.previous_day_delta?.total_assets" :date="data.previous_day_delta?.business_date" />
          <p v-if="data.personal_total.value === null" class="metric-note">无法可靠评估：{{ reason(data.personal_total.not_evaluated_reason) }}</p>
        </div>
        <div class="bento-card overview-kpi">
          <div class="kpi-label">
            <MetricBadge name="liability" />
            未偿本金
          </div>
          <p class="metric-line">
            <span class="metric-main"><strong data-metric-value>{{ state.coverage?.forecast.outstanding_principal_minor == null ? '—' : groupAmount(showMinor(state.coverage.forecast.outstanding_principal_minor)) }}</strong> <small class="metric-secondary">元</small></span>
          </p>
          <MetricDelta :value="data.previous_day_delta?.debt_principal" :date="data.previous_day_delta?.business_date" />
        </div>
        <div class="bento-card overview-kpi">
          <div class="kpi-label">
            <MetricBadge name="shield" />
            战略配置基数
          </div>
          <p class="metric-line"><span class="metric-main"><strong data-metric-value>{{ money(data.strategic_base.value) }}</strong> <small class="metric-secondary">元</small></span></p>
          <p v-if="data.strategic_base.value === null" class="metric-note">无法可靠评估：{{ reason(data.strategic_base.not_evaluated_reason) }}</p>
        </div>
      </section>
      <div class="overview-mobile-tools">
        <nav class="hero-actions" aria-label="快捷操作">
          <RouterLink to="/cash?action=calibrate">余额校对</RouterLink>
          <RouterLink to="/cash?action=event">支出校对</RouterLink>
          <button type="button" aria-haspopup="dialog" @click="showPanel('更多', $event)">更多</button>
        </nav>
      </div>
      <div class="dashboard-grid">
        <section class="bento-card allocation-panel" aria-labelledby="strategic-heading">
          <h2 id="strategic-heading">战略配置</h2>
          <div class="allocation-bar" aria-label="战略配置比例">
            <template v-if="completeWeights"><span v-for="item in allocations" :key="item.key" :style="{ width: percent(item.weight.value) + '%', backgroundColor: item.color }" /></template>
          </div>
          <div class="allocation-grid">
            <RouterLink v-for="item in allocations" :key="item.key" class="allocation-card" :class="'tone-' + item.key" :to="item.path">
              <div class="allocation-card-head">
                <span class="allocation-ring" aria-hidden="true">
                  <svg class="allocation-arc" viewBox="0 0 56 56" focusable="false">
                    <circle class="allocation-track-circle" cx="28" cy="28" r="25" />
                    <circle v-if="hasChartWeight(item.weight) && Number(item.weight.value) > 0" cx="28" cy="28" r="25" pathLength="100"
                      :stroke-dasharray="percent(item.weight.value) + ' 100'" />
                  </svg>
                  <span class="category-badge"><LineIcon :name="item.key" /></span>
                </span>
                <span class="allocation-name">{{ item.name }}</span>
              </div>
              <strong class="allocation-weight">{{ item.weight.value === null ? '未提供' : shortPercent(item.weight.value) + '%' }}</strong>
              <small class="allocation-target">目标 {{ targetRange(data.target_ranges[item.key]) }}</small>
            </RouterLink>
          </div>
          <p v-if="state.denominatorProblem" role="alert">{{ state.denominatorProblem }}</p>
        </section>
        <section class="bento-card trend-panel" aria-labelledby="trend-heading">
          <h2 id="trend-heading" class="visually-hidden">{{ performanceVisible ? '真实绩效' : '资产走势' }}</h2>
          <div class="trend-toolbar">
            <div class="trend-periods analysis-switch" role="group" aria-label="分析视图">
              <button type="button" :aria-pressed="!performanceVisible" @click="performanceVisible = false">资产走势</button>
              <button type="button" :aria-pressed="performanceVisible" @click="showPerformance">真实绩效</button>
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
      </div>
      <div class="overview-bottom">
        <section class="bento-card overview-breakdown" aria-labelledby="breakdown-heading">
          <div class="panel-head">
            <h2 id="breakdown-heading">资产构成</h2>
            <button type="button" aria-haspopup="dialog" @click="showPanel('投资持仓', $event)">投资持仓 ›</button>
          </div>
          <dl>
            <div v-for="item in allocations" :key="item.key">
              <dt :class="'tone-' + item.key"><LineIcon :name="item.key" />{{ item.name }}</dt>
              <dd>{{ item.marketValue === null ? '未提供' : money(item.marketValue) + ' 元' }}</dd>
            </div>
          </dl>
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
            <article :class="{ expanded: expanded.includes('allocation') }" :data-issue-state="issueState(allocation)">
              <div class="issue-title"><h3>资产配置</h3><span class="issue-status" :data-state="issueState(allocation)">{{ issueStatus(allocation) }}</span></div>
              <button type="button" class="issue-toggle" :aria-expanded="expanded.includes('allocation')"
                :aria-label="(expanded.includes('allocation') ? '收起' : '展开') + '资产配置'" @click="toggleIssue('allocation')">{{ expanded.includes('allocation') ? '收起' : '展开' }}</button>
              <p>{{ issueDescription(allocation, '资产配置') }}</p>
              <p class="basis">{{ state.overview.valuation_date }} · 战略基数 {{ money(data.strategic_base.value) }} 元，按策略区间判断偏离。<RouterLink to="/strategy?tab=execution">查看依据</RouterLink> · 基金重合下限 <RouterLink to="/equity#fund-overlap">查看依据</RouterLink></p>
            </article>
            <article :class="{ expanded: expanded.includes('duration') }" :data-issue-state="issueState(duration)">
              <div class="issue-title"><h3>债券久期</h3><span class="issue-status" :data-state="issueState(duration)">{{ issueStatus(duration) }}</span></div>
              <button type="button" class="issue-toggle" :aria-expanded="expanded.includes('duration')"
                :aria-label="(expanded.includes('duration') ? '收起' : '展开') + '债券久期'" @click="toggleIssue('duration')">{{ expanded.includes('duration') ? '收起' : '展开' }}</button>
              <p>{{ issueDescription(duration, '债券久期') }}</p>
              <p class="basis">{{ state.overview.valuation_date }} · 债券 {{ money(data.bond.value) }} 元，修正久期反映利率敏感度。<RouterLink to="/bonds">查看依据</RouterLink> · 利率冲击 <RouterLink to="/strategy?tab=execution#scenario-comparison">查看依据</RouterLink></p>
            </article>
            <article :class="{ expanded: expanded.includes('returns') }" class="overview-returns" aria-labelledby="returns-heading">
              <h3 id="returns-heading">收益</h3>
              <button type="button" class="issue-toggle" :aria-expanded="expanded.includes('returns')"
                :aria-label="(expanded.includes('returns') ? '收起' : '展开') + '收益'" @click="toggleIssue('returns')">{{ expanded.includes('returns') ? '收起' : '展开' }}</button>
              <p v-if="!returnSummary" role="status">正在读取收益。</p>
              <p v-else>
                <template v-for="row in returnSummary" :key="row.name">{{ row.name }} <span v-if="row.value !== null" :class="outdated.length ? undefined : row.tone">{{ row.value }}</span>{{ row.suffix }}</template>
                <button v-if="returns.value.value?.some(item => item.failed)" type="button" :disabled="returns.busy.value" @click="returns.refresh">重试读取</button>
              </p>
              <p class="basis">{{ state.overview.valuation_date }} · 成本年化与浮动收益率口径不同，历史以冻结报告为准。<RouterLink to="/history">查看依据</RouterLink></p>
            </article>
            <article :class="{ expanded: expanded.includes('repayment') }" :data-issue-state="repayment.state">
              <div class="issue-title"><h3><RouterLink :to="repaymentLink(repayment.date)">偿债覆盖</RouterLink></h3><span class="issue-status" :data-state="repayment.state">{{ repayment.status }}</span></div>
              <button type="button" class="issue-toggle" :aria-expanded="expanded.includes('repayment')"
                :aria-label="(expanded.includes('repayment') ? '收起' : '展开') + '偿债覆盖'" @click="toggleIssue('repayment')">{{ expanded.includes('repayment') ? '收起' : '展开' }}</button>
              <p>{{ repayment.text }}</p>
              <p class="basis">{{ state.overview.valuation_date }} · 按到期日核对付款前可用资金。{{ state.coverage?.forecast.reason ? reason(state.coverage.forecast.reason) : '' }} <RouterLink to="/cash?tab=liabilities#repayment-timeline">查看依据</RouterLink></p>
            </article>
          </div>
        </section>
      </div>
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
      <dialog ref="sheet" class="overview-sheet" :class="{ wide: panel === '投资持仓' }" aria-labelledby="sheet-heading"
        @cancel.prevent="closePanel" @mousedown="backdrop = $event.target === $event.currentTarget" @click.self="closeOnBackdrop">
        <div class="sheet-body">
          <div class="panel-head">
            <h2 v-if="panel" id="sheet-heading">{{ panel }}</h2>
            <button type="button" autofocus @click="closePanel">关闭</button>
          </div>
          <nav v-if="panel === '更多'" aria-label="更多操作" @click="closePanel">
            <RouterLink to="/cash?action=salary">工资状态</RouterLink>
            <RouterLink to="/cash">现金</RouterLink>
            <RouterLink to="/strategy">计算参数</RouterLink>
            <RouterLink :to="repaymentLink(repayment.date)">偿债覆盖</RouterLink>
          </nav>
          <RiskTimeline ref="timeline" :key="state.overview.run_id" @close="closePanel" :open="panel === '风险记录'" :client="client" />
          <PortfolioHoldingsOverview v-if="panel === '投资持仓'" :client="client" :snapshot="state.overview" />
        </div>
      </dialog>
    </template>
  </div>
</template>

<style scoped>
.overview-topline { flex-wrap: wrap; }
.basis { font-size:12px; overflow-wrap:anywhere }
.basis a { color:var(--pam-link); white-space:nowrap }
@media(max-width:650px){ .issue-list article:not(.expanded) p.basis { display:none } }
[data-snapshot-badge] { display:inline-block; font-size:12px; max-width:100%; overflow-wrap:anywhere; }
[data-snapshot-badge] summary { cursor:pointer; border:1px solid currentColor; border-radius:1em; padding:2px 8px; width:fit-content; }
</style>
<style scoped src="../features/overview/overview.css"></style>
