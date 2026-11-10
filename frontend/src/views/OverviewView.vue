<script setup lang="ts">
import { RouterLink } from 'vue-router'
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
import { problem, useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
const props = defineProps<{ transport?: ReadTransport }>()
const client = props.transport ?? api
const page = useResource(async () => {
  const overview = readEnvelope(await client.request('/api/v1/overview/'), 'asset-read-v1', overviewData)
  let goal: Envelope<Goal> | null, goalProblem = '', denominator: boolean | null = null, denominatorProblem = ''
  const results = await Promise.allSettled([client.request('/api/v1/goals/'), client.request('/api/v1/cash/')])
  try { if (results[0].status === 'rejected') throw results[0].reason
    goal = readEnvelope(results[0].value, 'risk-goal-read-v1', goalData); sameRun(overview, goal)
  } catch (cause) { goal = null; goalProblem = problem(cause) }
  try { if (results[1].status === 'rejected') throw results[1].reason
    const cash = readEnvelope(results[1].value, 'asset-read-v1', shape({ emergency_in_strategic_denominator: bool })); sameRun(overview, cash)
    denominator = cash.data.emergency_in_strategic_denominator
  } catch (cause) { denominatorProblem = problem(cause) }
  return { overview, goal, goalProblem, denominator, denominatorProblem }
}, { key: 'overview:summary', transport: client })
const history = useResource(() => loadMonthly(client), { key: 'assets:monthly-trend', transport: client })
const state = computed(() => page.value.value ? { ...page.value.value, monthly: history.value.value ?? { points: [], partial: false }, historyProblem: history.error.value } : null)
const data = computed(() => state.value?.overview.data)
useAutoRefresh(() => Promise.all([page.refresh(), history.refresh()]), () => page.busy.value || history.busy.value)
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
  return `${position.direction === 'HIGH' ? '偏高，超出上限 ' + amount(position.distance, row.definition.unit, 2) : '偏低，距下限 ' + amount(position.distance, row.definition.unit, 2)}，${row.status === 'RED' ? '需人工检查' : '需关注'}`
}
const trend = computed(() => monthlyChart(history.value.value?.points ?? [], [{ key: 'allocation.personal_total', name: '总资产' }], '总资产月度变化'))
const path = computed(() => {
  const goal = state.value?.goal
  return { title: '目标假设路径', description: '服务端规划假设路径，不代表保证收益或交易建议。', unit: '元',
    dates: goal?.data.path_points.map(point => `距估值 ${fixedDecimal(point.years, 0)} 年`) ?? [],
    series: [{ name: '规划资产', values: goal?.data.path_points.map(point => point.assets.value) ?? [] }],
    basis: '年末连续规划近似；保持当前估值批次的原策略假设', provenance: [],
    strategy_version_ref: goal ? { entity_type: 'strategy_version', id: goal.strategy_version_id, version: null } : null }
})
</script>
<template><div class="read-page overview-page">
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!state" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="state && data">
    <div class="overview-head">
      <section class="common-card"><h2>资产总量</h2><div class="metric-grid compact"><MetricValue compact label="总资产" :metric="data.personal_total" /><MetricValue v-if="data.net_assets" compact label="净资产" :metric="data.net_assets" /><div v-else><span class="metric-label">净资产</span><p>—</p><p class="read-note">未偿本金待核对</p></div></div></section>
      <section class="common-card"><h2>长期目标</h2><p v-if="state.goalProblem" role="alert">{{ state.goalProblem }}</p>
        <template v-if="state.goal"><p v-if="!state.goal.data.assumptions.enabled" class="read-note">目标已关闭</p>
          <div v-else><MetricValue compact label="完成比例" :metric="state.goal.data.completion" /><p>目标净资产 {{ amount(state.goal.data.target_assets.value, 'CNY', 2) }}<span class="goal-remaining"> · 剩余 {{ state.goal.data.remaining_years.value === null ? '未知' : fixedDecimal(state.goal.data.remaining_years.value, 0) }} 年</span></p><GoalPathBadge :status="state.goal.data.path_status" :reason="reason(state.goal.data.not_evaluated_reason)" /></div>
        </template>
      </section>
    </div>
    <section class="common-card attention-card"><h2>当前需注意事项</h2>
      <p v-if="!attention.length && !undecidable.length && data.investment_risk_status !== 'NOT_EVALUATED'" class="read-empty">当前没有需要关注的配置或债券指标。</p>
      <div v-if="attention.length" class="table-scroll" tabindex="0" aria-label="当前需注意事项"><table><thead><tr><th>状态</th><th>事项</th><th>当前值</th><th>目标 / 阈值</th><th>提示</th></tr></thead><tbody><tr v-for="row in attention" :key="`${row.definition.rule_id}:${row.definition.scope}`"><td><span class="status-badge" :data-state="row.status">{{ label(row.status) }}</span></td><th scope="row">{{ label(row.definition.module) }} · {{ label(row.definition.scope) }}</th><td>{{ explain(row.current, row.definition.unit, 2) }}</td><td>{{ explain(row.target, row.definition.unit, 2) }}</td><td>{{ attentionHint(row) }}</td></tr></tbody></table></div>
      <p v-if="undecidable.length || data.investment_risk_status === 'NOT_EVALUATED'" class="read-note">{{ undecidable.length ? `${undecidable.length} 项配置或债券指标` : '当前风险' }}暂无法判断；具体数据问题请查看系统监控。</p>
    </section>
    <section class="common-card"><h2>战略配置</h2><table class="strategic-table"><thead><tr><th>资产</th><th class="numeric">当前比例</th><th class="numeric">目标范围</th></tr></thead><tbody><tr v-for="item in allocations" :key="item.key"><th scope="row"><RouterLink :to="item.key === 'bond' ? '/bonds' : '/' + item.key">{{ item.name }}</RouterLink></th><td class="numeric">{{ amount(item.weight.value, item.weight.unit, 2) }}</td><td class="numeric">{{ data.target_ranges[item.key] ? explain(data.target_ranges[item.key]!, 'fraction', 2) : '未设置' }}</td></tr></tbody></table>
      <p v-if="state.denominatorProblem" role="alert">{{ state.denominatorProblem }}</p>
    </section>
    <div class="overview-charts">
      <ChartPanel v-if="state.goal?.data.path_points.length" :chart="path" :show-data-table="false" />
      <section v-else class="common-card"><h2>目标假设路径</h2><p class="read-empty">目标路径暂不可评估。</p></section>
      <div><ResourceFeedback :busy="history.busy.value" :error="history.error.value" :has-value="!!history.value.value" :received-at="history.receivedAt.value" @retry="history.refresh" />
        <ChartPanel v-if="state.monthly.points.length" :chart="trend" :show-data-table="false" />
        <section v-else class="common-card"><h2>总资产月度变化</h2><p v-if="!history.busy.value && !history.error.value">尚无月度原始快照。</p></section>
      </div>
    </div>
    <p v-if="state.monthly.partial" role="status" class="read-note">部分历史不可用，曲线保留空段。</p>
  </template>
</div></template>
