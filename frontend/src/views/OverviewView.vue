<script setup lang="ts">
import { RouterLink } from 'vue-router'
import { computed, ref } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import OverviewReturns from '../features/overview/OverviewReturns.vue'
import { createOverviewTrend } from '../features/overview/trend'
import { showMinor } from '../features/finance/contracts'
import ChartPanel from '../components/ChartPanel.vue'
import GoalPathBadge from '../components/GoalPathBadge.vue'
import SnapshotWarning from '../features/read/SnapshotWarning.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import { goalData, overviewData, readEnvelope, sameRun } from '../features/read/contracts'
import type { Envelope, Finding, Goal } from '../features/read/contracts'
import { bool, shape } from '../features/read/decode'
import { repaymentCoverage, minorAmount } from '../features/finance/coverage'
import { amount, explain, fixedDecimal, label, percent, reason } from '../features/read/format'
import { intervalPosition } from '../features/read/interval'
import { loadMonthly, monthlyChart } from '../features/read/monthly'
import { problem, useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
const props = defineProps<{ transport?: ReadTransport }>()
const client = props.transport ?? api
const page = useResource(async () => {
  const overview = readEnvelope(await client.request('/api/v1/overview/'), 'asset-read-v1', overviewData)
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
      const response = readEnvelope(results[2].value, 'asset-read-v1', repaymentCoverage)
      sameRun(overview, response)
      snapshots.push({ label: '偿债覆盖', snapshot: response.snapshot })
      coverage = response.data
    } catch { coverage = null }
  }
  return { snapshots, overview, goal, goalProblem, denominator, denominatorProblem, coverage }
}, { key: 'overview:summary', transport: client })
const history = useResource(() => loadMonthly(client, 'all'), { key: 'overview:full-monthly-trend', transport: client })
const state = computed(() => page.value.value ? { ...page.value.value, monthly: history.value.value ?? { points: [], partial: false }, historyProblem: history.error.value } : null)
const data = computed(() => state.value?.overview.data)
useAutoRefresh(() => Promise.all([page.refresh(), history.refresh()]), () => page.busy.value || history.busy.value)
const allocations = computed(() => data.value ? [
  { key: 'equity', name: '股票', color: '#566966', weight: data.value.top_level_weights.equity },
  { key: 'bond', name: '债券', color: '#8c9b93', weight: data.value.top_level_weights.bond },
  { key: 'gold', name: '黄金', color: '#b4a691', weight: data.value.top_level_weights.gold },
  { key: 'cash', name: '现金', color: '#c5c9c0', weight: data.value.top_level_weights.cash },
] : [])
const attentionNames: Record<string,string> = { BOND_DURATION: '债券修正久期', BOND_YTM: '债券组合到期收益率（YTM）' }
const attentionModules = new Set(['ALLOCATION', 'BOND_DURATION', 'BOND_YTM', 'LIQUIDITY'])
const attention = computed(() => data.value?.known_findings.filter(row => attentionModules.has(row.definition.module) && ['RED', 'YELLOW'].includes(row.status)) ?? [])
const undecidable = computed(() => data.value?.unknown_rules.filter(row => attentionModules.has(row.definition.module)) ?? [])
function attentionHint(row: Finding): string {
  const position = intervalPosition(row.current, row.target)
  if (!position || position.direction === 'WITHIN') return reason(row.reason)
  return `${position.direction === 'HIGH' ? '偏高，超出上限 ' + amount(position.distance, row.definition.unit, 2) : '偏低，距下限 ' + amount(position.distance, row.definition.unit, 2)}，${row.status === 'RED' ? '需人工检查' : '需关注'}`
}
const windowMonths = ref(6)
const periods = [{ months: 3, label: '近 3 月' }, { months: 6, label: '近 6 月' }, { months: 0, label: '使用以来' }]
const completeWeights = computed(() => allocations.value.length === 4 && allocations.value.every(({ weight }) =>
  weight.state === 'EVALUATED' && weight.value !== null && Number(weight.value) >= 0 && Number(weight.value) <= 1))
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
  return whole!.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (fraction === undefined ? '' : '.' + fraction)
}
function money(value: string | null | undefined) {
  return value == null ? '—' : groupAmount(fixedDecimal(value, 2))
}
function leadFinding(module: string) {
  const known = data.value?.known_findings.filter(row => row.definition.module === module) ?? []
  return known.find(row => row.status === 'RED') ?? known.find(row => row.status === 'YELLOW')
    ?? undecidable.value.find(row => row.definition.module === module) ?? known.find(row => row.status === 'GREEN')
}
const allocation = computed(() => leadFinding('ALLOCATION'))
const duration = computed(() => leadFinding('BOND_DURATION'))
function issueStatus(row?: Finding) {
  if (!row || row.status === 'NOT_EVALUATED') return '待核验'
  const position = intervalPosition(row.current, row.target)
  if (position?.direction === 'LOW') return '低于目标'
  if (position?.direction === 'HIGH') return '高于目标'
  return label(row.status)
}
function issueDescription(row: Finding | undefined, name: string) {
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
  if (row.status === 'NOT_EVALUATED') description += '本期暂无法判断。'
  return description
}
const repayment = computed(() => {
  const forecast = state.value?.coverage?.forecast
  const gap = forecast?.payments.find(row => BigInt(row.shortfall_minor) > 0n)
  if (gap) return { status: '有缺口', state: 'YELLOW', text: gap.date + ' 应还 ' + minorAmount(gap.same_day_total_minor) + '，缺口 ' + minorAmount(gap.shortfall_minor) + '。' }
  if (forecast?.state !== 'READY') return { status: '待核验', state: '', text: forecast?.payments.length ? '尚有期数缺少偿债预测依据' : '缺少同批偿债预测' }
  return { status: '无缺口', state: 'GREEN', text: '已知到期款项无缺口。' }
})
const trend = computed(() => monthlyChart((history.value.value?.points ?? []).slice(-windowMonths.value), [{ key: 'allocation.personal_total', name: '总资产' }], '资产走势'))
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
</script>
<template>
  <div class="read-page overview-page">
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!state" :received-at="page.receivedAt.value" @retry="page.refresh" />
    <SnapshotWarning v-if="state" :sources="state.snapshots" />
    <template v-if="state && data">
      <h1 class="visually-hidden">资产总览</h1>
      <div class="overview-topline"><span>估值业务日</span><time :datetime="state.overview.valuation_date">{{ state.overview.valuation_date }}</time></div>
      <section class="common-card overview-balances" aria-label="资产总量">
        <div class="overview-net">
          <h2>净资产</h2>
          <p class="net-amount"><strong data-metric-value>{{ money(data.net_assets?.value) }}</strong> <small>元</small></p>
          <p v-if="data.net_assets?.value === null" class="metric-note">无法可靠评估：{{ reason(data.net_assets.not_evaluated_reason) }}</p>
        </div>
        <dl class="balance-facts">
          <div aria-label="总资产"><dt>总资产</dt><dd data-metric-value>{{ money(data.personal_total.value) }}</dd>
            <dd v-if="data.personal_total.value === null" class="metric-note">无法可靠评估：{{ reason(data.personal_total.not_evaluated_reason) }}</dd></div>
          <div><dt>未偿本金</dt><dd data-metric-value>{{ state.coverage?.forecast.outstanding_principal_minor == null ? '—' : groupAmount(showMinor(state.coverage.forecast.outstanding_principal_minor)) }}</dd></div>
        </dl>
      </section>
      <div class="dashboard-grid">
        <section class="trend-panel" aria-labelledby="trend-heading">
          <div class="panel-head">
            <h2 id="trend-heading">资产走势</h2>
            <div class="trend-periods" role="group" aria-label="走势区间">
              <button v-for="period in periods" :key="period.months" type="button" :aria-pressed="windowMonths === period.months" @click="windowMonths = period.months">{{ period.label }}</button>
            </div>
          </div>
          <ResourceFeedback :busy="history.busy.value" :error="history.error.value" :has-value="!!history.value.value" :received-at="history.receivedAt.value" @retry="history.refresh" />
          <ChartPanel v-if="state.monthly.points.length" class="compact-trend" :chart="trend" :show-data-table="false" :create-chart="createOverviewTrend" />
          <p v-else-if="!history.busy.value && !history.error.value" class="read-note">尚无月度原始快照。</p>
          <p v-if="state.monthly.partial" role="status" class="read-note">部分历史不可用，曲线保留空段。</p>
        </section>
        <section aria-labelledby="strategic-heading">
          <h2 id="strategic-heading">战略配置</h2>
          <div class="allocation-bar" aria-label="战略配置比例">
            <template v-if="completeWeights"><span v-for="item in allocations" :key="item.key" :style="{ width: percent(item.weight.value) + '%', backgroundColor: item.color }" /></template>
          </div>
          <table class="strategic-table">
            <thead><tr><th scope="col">类别</th><th scope="col" class="numeric">当前比例</th><th scope="col" class="numeric">目标区间</th></tr></thead>
            <tbody>
              <tr v-for="item in allocations" :key="item.key">
                <th scope="row"><RouterLink :to="item.key === 'bond' ? '/bonds' : '/' + item.key"><i aria-hidden="true" :style="{ backgroundColor: item.color }" />{{ item.name }}</RouterLink></th>
                <td class="numeric">{{ item.weight.value === null ? '未提供' : shortPercent(item.weight.value) + '%' }}</td>
                <td class="numeric">{{ targetRange(data.target_ranges[item.key]) }}</td>
              </tr>
            </tbody>
          </table>
          <p v-if="state.denominatorProblem" role="alert">{{ state.denominatorProblem }}</p>
        </section>
      </div>
      <section class="attention-card" aria-labelledby="attention-heading">
        <h2 id="attention-heading">需要关注</h2>
        <div class="issue-list">
          <article>
            <div class="issue-title"><h3>资产配置</h3><span class="issue-status" :data-state="allocation?.status">{{ issueStatus(allocation) }}</span></div>
            <p>{{ issueDescription(allocation, '资产配置') }}</p>
          </article>
          <article>
            <div class="issue-title"><h3>债券久期</h3><span class="issue-status" :data-state="duration?.status">{{ issueStatus(duration) }}</span></div>
            <p>{{ issueDescription(duration, '债券久期') }}</p>
          </article>
          <OverviewReturns :overview="state.overview" :transport="client" />
          <article>
            <div class="issue-title"><h3><RouterLink to="/cash?tab=liabilities">偿债覆盖</RouterLink></h3><span class="issue-status" :data-state="repayment.state">{{ repayment.status }}</span></div>
            <p>{{ repayment.text }}</p>
          </article>
        </div>
        <details v-if="attention.length || undecidable.length || data.investment_risk_status === 'NOT_EVALUATED'" class="issue-details">
          <summary>配置与债券指标明细</summary>
          <p v-if="undecidable.length || data.investment_risk_status === 'NOT_EVALUATED'" class="read-note">{{ undecidable.length ? undecidable.length + ' 项配置或债券指标' : '当前风险' }}暂无法判断；请核对当期指标。</p>
          <div v-if="attention.length" class="table-scroll" tabindex="0" aria-label="配置与债券指标明细">
            <table><thead><tr><th>状态</th><th>事项</th><th>当前值</th><th>目标 / 阈值</th><th>提示</th></tr></thead>
              <tbody><tr v-for="row in attention" :key="row.definition.rule_id + ':' + row.definition.scope"><td><span class="status-badge" :data-state="row.status">{{ label(row.status) }}</span></td><th scope="row">{{ attentionNames[row.definition.module] ?? label(row.definition.module) }} · {{ label(row.definition.scope) }}</th><td>{{ explain(row.current, row.definition.unit, 2) }}</td><td>{{ explain(row.target, row.definition.unit, 2) }}</td><td>{{ attentionHint(row) }}</td></tr></tbody>
            </table>
          </div>
        </details>
      </section>
      <section class="goal-panel" aria-label="长期目标">
        <div><h2>长期目标进度</h2>
          <p v-if="state.goalProblem" role="alert">{{ state.goalProblem }}</p>
          <template v-if="state.goal">
            <p v-if="!state.goal.data.assumptions.enabled">目标已关闭</p>
            <p v-else>目标净资产 {{ state.goal.data.target_assets.value === null ? '未提供' : money(state.goal.data.target_assets.value) + ' 元' }}</p>
          </template>
        </div>
        <template v-if="state.goal?.data.assumptions.enabled">
          <template v-if="state.goal.data.completion.value !== null">
            <progress max="1" :value="state.goal.data.completion.value" aria-label="长期目标完成度" />
            <strong class="goal-ratio">{{ percent(state.goal.data.completion.value, 2) }}%</strong>
          </template>
          <p v-else class="goal-unavailable">无法可靠评估：{{ reason(state.goal.data.completion.not_evaluated_reason) }}</p>
        </template>
      </section>
      <details v-if="state.goal?.data.assumptions.enabled || state.goal?.data.path_points.length" class="goal-details" @toggle="toggleGoal">
        <summary>目标假设路径</summary>
        <template v-if="state.goal">
          <p>剩余 {{ state.goal.data.remaining_years.value === null ? '未知' : fixedDecimal(state.goal.data.remaining_years.value, 0) }} 年</p>
          <GoalPathBadge :status="state.goal.data.path_status" :reason="reason(state.goal.data.not_evaluated_reason)" />
          <ChartPanel v-if="goalOpen && state.goal.data.path_points.length" :chart="path" :show-data-table="false" />
          <p v-if="!state.goal.data.path_points.length">目标路径暂不可评估。</p>
        </template>
      </details>
    </template>
  </div>
</template>

<style scoped src="../features/overview/overview.css"></style>
