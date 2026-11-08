<script setup lang="ts">
import RepaymentCoverage from '../features/finance/RepaymentCoverage.vue'
import { computed } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import ChartPanel from '../components/ChartPanel.vue'
import GoalPathBadge from '../components/GoalPathBadge.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import { goalData, overviewData, readEnvelope, sameRun } from '../features/read/contracts'
import type { Envelope, Finding, Goal } from '../features/read/contracts'
import { bool, shape } from '../features/read/decode'
import { amount, explain, fixedDecimal, label, reason } from '../features/read/format'
import { intervalPosition } from '../features/read/interval'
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
useAutoRefresh(page.refresh, () => page.busy.value)
const allocations = computed(() => data.value ? [
  { key: 'equity', name: '股票', value: data.value.equity, weight: data.value.top_level_weights.equity },
  { key: 'bond', name: '债券', value: data.value.bond, weight: data.value.top_level_weights.bond },
  { key: 'gold', name: '黄金', value: data.value.gold, weight: data.value.top_level_weights.gold },
  { key: 'cash', name: '现金余额', value: data.value.cash_balance, weight: data.value.top_level_weights.cash },
] : [])
const attentionModules = new Set(['ALLOCATION', 'BOND_DURATION', 'BOND_YTM', 'LIQUIDITY'])
const attention = computed(() => data.value?.known_findings.filter(row => attentionModules.has(row.definition.module) && ['RED', 'YELLOW'].includes(row.status)) ?? [])
const undecidable = computed(() => data.value?.unknown_rules.filter(row => attentionModules.has(row.definition.module)) ?? [])
function attentionHint(row: Finding): string {
  const position = intervalPosition(row.current, row.target)
  if (!position || position.direction === 'WITHIN') return reason(row.reason)
  return `${position.direction === 'HIGH' ? '高于目标上限' : '低于目标下限'}，${row.status === 'RED' ? '需人工检查' : '需关注'}`
}
const trend = computed(() => monthlyChart(state.value?.monthly.points ?? [], [{ key: 'allocation.personal_total', name: '总资产' }], '总资产月度变化'))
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
  <RepaymentCoverage :transport="client" />
  <div class="read-page">
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!state" :received-at="page.receivedAt.value" @retry="page.refresh" />
    <template v-if="state && data">
      <div class="metric-grid summary-metrics"><section class="common-card"><MetricValue compact label="总资产" :metric="data.personal_total" /></section>
        <section class="common-card"><MetricValue compact label="投资资产" :metric="data.strategic_base" /><p class="read-note">战略配置比例分母，按生效策略计算。</p></section>
        <section class="common-card"><MetricValue v-if="data.cash_balance" compact label="现金余额" :metric="data.cash_balance" /><template v-else><span class="metric-label">现金余额</span><p><span data-metric-value>—</span></p><p class="read-note">本批次尚未保存现金收支指标。</p></template></section>
        <section class="common-card"><MetricValue compact v-if="state.goal" label="长期目标完成度" :metric="state.goal.data.completion" /><template v-else><span class="metric-label">长期目标完成度</span><p>—</p><p class="read-note">目标资料暂不可用。</p></template></section></div>
      <section class="common-card attention-card"><h2>当前需注意事项</h2>
        <p v-if="data.nav_disclosure_policy" data-nav-disclosure-note class="read-note">基金净值沿用已披露数据及真实日期，不判断披露是否逾期。</p>
        <p v-if="!attention.length && !undecidable.length && data.investment_risk_status !== 'NOT_EVALUATED'" class="read-empty">当前没有需要关注的配置或债券指标。</p>
        <div v-if="attention.length" class="table-scroll" tabindex="0" aria-label="当前需注意事项"><table><thead><tr><th>状态</th><th>事项</th><th>当前值</th><th>目标 / 阈值</th><th>提示</th></tr></thead><tbody>
          <tr v-for="row in attention" :key="`${row.definition.rule_id}:${row.definition.scope}`"><td><span class="status-badge" :data-state="row.status">{{ label(row.status) }}</span></td><th scope="row">{{ label(row.definition.module) }} · {{ label(row.definition.scope) }}</th>
            <td>{{ explain(row.current, row.definition.unit, 2) }}</td><td>{{ explain(row.target, row.definition.unit, 2) }}</td><td>{{ attentionHint(row) }}</td></tr>
        </tbody></table></div>
        <p v-if="undecidable.length || data.investment_risk_status === 'NOT_EVALUATED'" class="read-note">{{ undecidable.length ? `${undecidable.length} 项配置或债券指标` : '当前风险' }}暂无法判断；具体数据问题请查看系统监控。</p>
      </section>
      <section class="common-card"><h2>战略配置</h2><div class="allocation-grid"><div v-for="item in allocations" :key="item.key">
        <MetricValue v-if="item.value" compact :label="item.name" :metric="item.value" /><template v-else><span class="metric-label">{{ item.name }}</span><p><span data-metric-value>—</span></p></template><p>配置比例：{{ item.value ? amount(item.weight.value, item.weight.unit, 2) : '—' }}</p>
        <p class="read-note">{{ !item.value ? '本批次尚未保存现金收支指标' : item.weight.value === null ? reason(item.weight.not_evaluated_reason) : '比例由服务端计算' }}</p>
      </div></div>
      <div class="table-scroll" tabindex="0" aria-label="现金口径"><table><caption>现金与战略分母</caption><thead><tr><th>现金余额</th><th>模拟投资待确认</th></tr></thead>
        <tbody><tr><td>{{ data.cash_balance?.value == null ? '—' : amount(data.cash_balance.value, 'CNY', 2) }}</td><td>{{ data.pending_investment?.value == null ? '—' : amount(data.pending_investment.value, 'CNY', 2) }}</td></tr></tbody></table></div>
        <p class="read-note">现金余额{{ state.denominator === null ? '是否进入战略分母：无法确认' : state.denominator ? '按当前策略计入战略分母' : '计入总资产，不进入战略分母' }}。模拟投资待确认单独记录，关联实际投资后替换，不生成真实持仓份额。</p>
        <p v-if="state.denominatorProblem" role="alert">{{ state.denominatorProblem }}</p>
      </section>
      <section class="common-card"><h2>长期目标</h2><p v-if="state.goalProblem" role="alert">{{ state.goalProblem }}</p>
        <template v-if="state.goal"><p v-if="!state.goal.data.assumptions.enabled" class="read-notice">目标已关闭</p>
          <GoalPathBadge :status="state.goal.data.path_status" :reason="reason(state.goal.data.not_evaluated_reason)" />
          <div class="metric-grid compact"><MetricValue compact label="当前资产" :metric="state.goal.data.current_assets" /><MetricValue compact label="目标资产" :metric="state.goal.data.target_assets" />
            <MetricValue compact label="完成比例" :metric="state.goal.data.completion" /><MetricValue compact label="剩余时间" :metric="state.goal.data.remaining_years" /></div>
          <p v-if="state.goal.data.assumptions.enabled" class="read-note">目标进度与路径基于当前策略假设计算。</p>
          <ChartPanel v-if="state.goal.data.path_points.length" :chart="path" :show-data-table="false" /><p v-else class="read-empty">目标路径无法可靠评估，未生成假设曲线。</p>
        </template>
      </section>
      <section v-if="!state.monthly.points.length || state.historyProblem" class="common-card"><h2>总资产月度变化</h2><p :role="state.historyProblem ? 'alert' : undefined">{{ state.historyProblem || '尚无月度原始快照，资产变化不可用。' }}</p></section>
      <template v-else><ChartPanel :chart="trend" /><p v-if="state.monthly.partial" role="status" class="read-notice">历史部分可用：含缺月、历史数据问题或覆盖不足；不可用数值保留空段。当前最多读取最近一百份历史索引。</p>
        <details open><summary>逐月策略与历史状态</summary><div class="table-scroll" tabindex="0" aria-label="逐月依据"><table><thead><tr><th>月份</th><th>历史策略</th><th>当时投资风险</th></tr></thead><tbody>
          <tr v-for="row in state.monthly.points" :key="row.period"><th scope="row">{{ row.period }}</th><td>{{ row.strategyId ?? '未提供' }}</td><td>{{ label(row.riskStatus) }}</td></tr>
        </tbody></table></div></details></template>
    </template>
  </div>
</template>
<style scoped>
.attention-card table { min-width: 720px; }
</style>
