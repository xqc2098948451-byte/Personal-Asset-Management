<script setup lang="ts">
import { computed } from 'vue'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import ChartPanel from '../components/ChartPanel.vue'
import GoalPathBadge from '../components/GoalPathBadge.vue'
import DataStatusBadge from '../components/DataStatusBadge.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import RiskSummary from '../features/read/RiskSummary.vue'
import FindingsTable from '../features/read/FindingsTable.vue'
import RunContext from '../features/read/RunContext.vue'
import { goalData, overviewData, readEnvelope, sameRun } from '../features/read/contracts'
import type { Envelope, Goal } from '../features/read/contracts'
import { bool, shape } from '../features/read/decode'
import { amount, label, reason } from '../features/read/format'
import { loadMonthly, monthlyChart } from '../features/read/monthly'
import type { MonthlyPoint } from '../features/read/monthly'
import { problem, useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
const props = defineProps<{ transport?: ReadTransport }>()
const client = props.transport ?? api
const page = useResource(async () => {
  const overview = readEnvelope(await client.request('/api/v1/overview/'), 'asset-read-v1', overviewData)
  let goal: Envelope<Goal> | null, goalProblem = '', denominator: boolean | null = null, denominatorProblem = ''
  let monthly: { points: MonthlyPoint[]; partial: boolean } = { points: [], partial: false }, historyProblem = ''
  const results = await Promise.allSettled([client.request('/api/v1/goals/'), client.request('/api/v1/cash/'), loadMonthly(client)])
  try { if (results[0].status === 'rejected') throw results[0].reason
    goal = readEnvelope(results[0].value, 'risk-goal-read-v1', goalData); sameRun(overview, goal)
  } catch (cause) { goal = null; goalProblem = problem(cause) }
  try { if (results[1].status === 'rejected') throw results[1].reason
    const cash = readEnvelope(results[1].value, 'asset-read-v1', shape({ emergency_in_strategic_denominator: bool })); sameRun(overview, cash)
    denominator = cash.data.emergency_in_strategic_denominator
  } catch (cause) { denominatorProblem = problem(cause) }
  if (results[2].status === 'fulfilled') monthly = results[2].value
  else historyProblem = problem(results[2].reason)
  return { overview, goal, goalProblem, denominator, denominatorProblem, monthly, historyProblem }
})
const state = computed(() => page.value.value), data = computed(() => state.value?.overview.data)
const allocations = computed(() => data.value ? [
  { key: 'equity', name: '股票', value: data.value.equity, weight: data.value.top_level_weights.equity },
  { key: 'bond', name: '债券', value: data.value.bond, weight: data.value.top_level_weights.bond },
  { key: 'gold', name: '黄金', value: data.value.gold, weight: data.value.top_level_weights.gold },
  { key: 'cash', name: '投资现金', value: data.value.investment_cash, weight: data.value.top_level_weights.cash },
] : [])
const trend = computed(() => monthlyChart(state.value?.monthly.points ?? [], [{ key: 'allocation.personal_total', name: '总资产' }], '总资产月度变化'))
const path = computed(() => {
  const goal = state.value?.goal
  return { title: '目标假设路径', description: '服务端规划假设路径，不代表保证收益或交易建议。', unit: '元',
    dates: goal?.data.path_points.map(point => `距估值 ${point.years} 年`) ?? [],
    series: [{ name: '规划资产', values: goal?.data.path_points.map(point => point.assets.value) ?? [] }],
    basis: '年末连续规划近似；保持当前估值批次的原策略假设', provenance: [],
    strategy_version_ref: goal ? { entity_type: 'strategy_version', id: goal.strategy_version_id, version: null } : null }
})
</script>
<template>
  <div class="read-page">
    <header class="read-page-header"><div><p class="eyebrow">资产与配置</p><h1>总览</h1><p>查看资产事实、战略配置与当前需要关注的问题。</p></div>
      <button type="button" :disabled="page.busy.value" @click="page.refresh">重新读取</button></header>
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!state" :received-at="page.receivedAt.value" @retry="page.refresh" />
    <template v-if="state && data">
      <RunContext :context="state.overview" />
      <div class="metric-grid summary-metrics"><section class="common-card"><MetricValue label="总资产" :metric="data.personal_total" /></section>
        <section class="common-card"><MetricValue label="投资资产" :metric="data.strategic_base" /><p class="read-note">战略配置比例分母，按生效策略计算。</p></section>
        <section class="common-card"><MetricValue label="现金合计" :metric="data.cash_total" /></section>
        <section class="common-card"><MetricValue v-if="state.goal" label="长期目标完成度" :metric="state.goal.data.completion" /><template v-else><span class="metric-label">长期目标完成度</span><p>—</p><p class="read-note">目标资料暂不可用。</p></template></section></div>
      <section class="common-card"><h2>战略配置</h2><div class="allocation-grid"><div v-for="item in allocations" :key="item.key">
        <MetricValue :label="item.name" :metric="item.value" /><p>配置比例：{{ amount(item.weight.value, item.weight.unit) }}</p>
        <p class="read-note">数据日期 {{ item.weight.as_of_date ?? '未提供' }}；{{ item.weight.value === null ? reason(item.weight.not_evaluated_reason) : '比例由服务端计算' }}</p>
      </div></div>
      <div class="table-scroll" tabindex="0" aria-label="现金口径"><table><caption>三类现金与战略分母</caption><thead><tr><th>应急现金</th><th>投资现金</th><th>待分配现金</th></tr></thead>
        <tbody><tr><td>{{ amount(data.emergency_cash.value) }}</td><td>{{ amount(data.investment_cash.value) }}</td><td>{{ amount(data.pending_allocation_cash.value) }}</td></tr></tbody></table></div>
        <p class="read-note">应急现金{{ state.denominator === null ? '是否进入战略分母：无法确认' : state.denominator ? '按当前策略计入战略分母' : '计入总资产，不进入战略分母' }}。待分配现金仍为现金，计划用途不代表已配置到目标资产。</p>
        <p v-if="state.denominatorProblem" role="alert">{{ state.denominatorProblem }}</p>
      </section>
      <section class="common-card"><h2>投资风险与数据状态</h2><RiskSummary :summary="data" :date="state.overview.valuation_date" /></section>
      <section class="common-card"><h2>长期目标</h2><p v-if="state.goalProblem" role="alert">{{ state.goalProblem }}</p>
        <template v-if="state.goal"><p v-if="!state.goal.data.assumptions.enabled" class="read-notice">目标已关闭</p>
          <GoalPathBadge :status="state.goal.data.path_status" :reason="reason(state.goal.data.not_evaluated_reason)" />
          <div class="metric-grid compact"><MetricValue label="当前资产" :metric="state.goal.data.current_assets" /><MetricValue label="目标资产" :metric="state.goal.data.target_assets" />
            <MetricValue label="完成比例" :metric="state.goal.data.completion" /><MetricValue label="剩余时间" :metric="state.goal.data.remaining_years" /></div>
          <details><summary>目标假设与口径</summary><dl class="fact-list"><dt>目标日期 / 年龄</dt><dd>{{ state.goal.data.assumptions.target_date ?? '未提供' }} / {{ state.goal.data.assumptions.target_age ?? '未提供' }}</dd>
            <dt>每月生活费</dt><dd>{{ amount(state.goal.data.assumptions.monthly_living_expense) }}</dd><dt>长期规划收益率</dt><dd>{{ amount(state.goal.data.assumptions.planning_return, 'fraction') }}</dd>
            <dt>年度新增投入</dt><dd>{{ amount(state.goal.data.assumptions.annual_contribution) }}</dd><dt>规划依据</dt><dd>{{ state.goal.data.planning_basis }}</dd></dl></details>
          <ChartPanel v-if="state.goal.data.path_points.length" :chart="path" /><p v-else class="read-empty">目标路径无法可靠评估，未生成假设曲线。</p>
        </template>
      </section>
      <section class="common-card"><h2>当前待关注事项</h2><FindingsTable :rows="data.known_findings.filter(row => row.status !== 'GREEN')" title="已知风险事项" />
        <FindingsTable :rows="data.unknown_rules" title="未知与不可评估事项" /></section>
      <section v-if="!state.monthly.points.length || state.historyProblem" class="common-card"><h2>总资产月度变化</h2><p :role="state.historyProblem ? 'alert' : undefined">{{ state.historyProblem || '尚无月度原始快照，资产变化不可用。' }}</p></section>
      <template v-else><ChartPanel :chart="trend" /><p v-if="state.monthly.partial" role="status" class="read-notice">历史部分可用：含缺月、历史数据问题或覆盖不足；不可用数值保留空段。当前最多读取最近一百份历史索引。</p>
        <details open><summary>逐月策略、历史状态与原件依据</summary><div class="table-scroll" tabindex="0" aria-label="逐月依据"><table><thead><tr><th>月份</th><th>数据日期</th><th>历史策略</th><th>当时数据与风险</th><th>覆盖 / 原件</th></tr></thead><tbody>
          <tr v-for="row in state.monthly.points" :key="row.period"><th scope="row">{{ row.period }}</th><td>{{ row.dataDate ?? '未提供' }}</td><td>{{ row.strategyId ?? '未提供' }}</td><td><DataStatusBadge :status="row.dataStatus" /><small>当时投资风险：{{ label(row.riskStatus) }}</small></td><td>{{ row.problem ?? '原件可读' }} · {{ row.coverageStatus === 'COMPLETE' ? '当时覆盖完整' : '当时覆盖不足或未知' }}<small>{{ row.missingReasons.join('；') }}</small><small>{{ row.originalHash }}</small></td></tr>
        </tbody></table></div></details></template>
    </template>
  </div>
</template>
