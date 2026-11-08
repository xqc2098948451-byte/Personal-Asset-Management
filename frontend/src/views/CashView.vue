<script setup lang="ts">
import RepaymentCoverage from '../features/finance/RepaymentCoverage.vue'
import FinancialState from '../features/finance/FinancialState.vue'
import { computed, ref } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import ChartPanel from '../components/ChartPanel.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import ManualControls from '../features/read/ManualControls.vue'
import CashflowForm from '../features/cash/CashflowForm.vue'
import InvestmentHistory from '../features/finance/InvestmentHistory.vue'
import { cashData } from '../features/cash/contracts'
import { readEnvelope } from '../features/read/contracts'
import { amount, label } from '../features/read/format'
import { loadMonthly, monthlyChart } from '../features/read/monthly'
import type { MonthlyPoint } from '../features/read/monthly'
import { problem, useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'

const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const page = useResource(async () => {
  const cash = readEnvelope(await client.request('/api/v1/cash/'), 'asset-read-v1', cashData)
  let monthly: { points: MonthlyPoint[]; partial: boolean } = { points: [], partial: false }, historyProblem = ''
  try { monthly = await loadMonthly(client) } catch (cause) { historyProblem = problem(cause) }
  return { cash, monthly, historyProblem }
})
const value = computed(() => page.value.value), data = computed(() => value.value?.cash.data)
useAutoRefresh(page.refresh, () => page.busy.value)
const visibleRows = computed(() => data.value?.categories.filter(row => row.amount === null || Number(row.amount) !== 0) ?? [])
const flow = computed(() => data.value?.cashflow)
const series = [{ key: 'cashflow.balance', name: '余额' }, { key: 'cashflow.monthly_income', name: '收入' }, { key: 'cashflow.monthly_expense', name: '支出' }]
const historicPoints = computed<MonthlyPoint[]>(() => value.value?.monthly.points ?? [])
const trend = computed(() => monthlyChart(historicPoints.value, series, '现金月度历史'))
const manual = ref<InstanceType<typeof ManualControls> | null>(null)
const cashLabel = (kind: string) => kind === 'FIXED_EXPENSE' ? '每月固定支出' : kind === 'INVESTMENT' ? '现金余额' : '现金余额（旧记录）'
</script>

<template><div class="read-page">
  <ManualControls ref="manual" contextual module="cash" :transport="client" @saved="page.refresh" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="value && data">
    <section class="common-card"><h2>现金概况</h2>
      <div v-if="flow" class="metric-grid"><MetricValue compact label="现金余额" :metric="flow.balance" /><MetricValue compact label="本月收入" :metric="flow.monthly_income" /><MetricValue compact label="本月支出" :metric="flow.monthly_expense" /></div>
      <div v-else class="metric-grid"><p v-for="name in ['现金余额', '本月收入', '本月支出']" :key="name">{{ name }} <span data-metric-value>—</span></p></div>
      <p v-if="!flow || flow.state === 'UNSET'" class="read-notice">尚未校对现金基准（UNSET）。请先确认全部可用现金；未填写的收支与个人参数保持未设置。</p>
      <p v-else-if="flow.state === 'UNAVAILABLE'" class="read-notice">关联的实际投资记录尚未纳入当前估值，资产衔接暂不可评估。</p>
      <p class="read-note">余额＝最近校对余额＋其后收入－其后支出；本月支出包括模拟定投扣款及实际投资付款；投资回收本金计现金流，不等于投资收益。固定支出明细是覆盖月数的分母，已记入支出的费用不再次扣减。</p>
      <p v-if="flow?.last_check" class="read-note">最近校对 {{ flow.last_check.as_of_date }}：实际 {{ amount(flow.last_check.actual, 'CNY', 2) }}，模拟 {{ amount(flow.last_check.simulated, 'CNY', 2) }}，差额 {{ amount(flow.last_check.difference, 'CNY', 2) }}。工资到账后另记收入。</p>
      <MetricValue v-if="flow" compact label="模拟投资在途" :metric="flow.pending_investment" />
    </section>
    <CashflowForm :transport="client" @saved="page.refresh" />
    <RepaymentCoverage :transport="client" />
  <FinancialState :transport="client" @saved="page.refresh" />
  <InvestmentHistory :transport="client" />
    <section class="common-card"><div class="section-heading"><h2>账户 / 存放明细</h2><button data-cash-add type="button" @click="manual?.addHolding()">添加</button></div>
      <p class="read-note">旧账户事实保留，初次现金校对不会覆盖这些记录。每月固定支出按明细汇总，不计入现金资产。</p>
      <p v-if="!visibleRows.length" class="read-empty">暂无已确认现金明细。</p>
      <div v-else class="table-scroll" tabindex="0" aria-label="现金分类与存放明细"><table><thead><tr><th>业务分类</th><th>账户 / 存放</th><th>金额</th><th>计划用途</th><th>操作</th></tr></thead><tbody>
        <tr v-for="row in visibleRows" :key="row.position_id ?? row.holding_id"><th scope="row">{{ cashLabel(row.classification) }}</th><td>{{ row.storage_label || '未提供' }}</td><td class="numeric">{{ amount(row.amount, row.classification === 'FIXED_EXPENSE' ? 'CNY_PER_MONTH' : row.unit, 2) }}</td><td>{{ row.planned_use || (row.intended_asset === null ? '计划用途未填写' : label(row.intended_asset)) }}</td><td><button data-cash-edit type="button" @click="manual?.editHolding(row.position_id ?? row.holding_id)">修改</button></td></tr>
      </tbody></table></div>
      <p class="read-note">计划用途可以留空，仅用于记录安排。保存现金事实不自动扣款、划转或执行资产配置。</p>
    </section>
    <section class="common-card"><h2>生活费覆盖</h2><MetricValue compact label="生活费覆盖月数" :metric="data.living_expense_coverage" />
      <p class="read-note">覆盖月数＝全部可用现金余额 ÷ 每月固定支出合计；两项均来自现金模块。固定支出未填写或合计为零时不可计算。</p>
    </section>
    <section class="common-card"><h2>月度历史</h2><p class="read-note">按已保存的月度快照展示；不使用当前余额回填历史。</p>
      <p v-if="value.historyProblem" role="alert">历史暂不可用：{{ value.historyProblem }}</p>
      <p v-else-if="!value.monthly.points.length" class="read-empty">尚无月度原始快照。</p>
      <template v-else><ChartPanel :chart="trend" /><p v-if="value.monthly.partial" role="status" class="read-notice">历史部分可用，失败月份保留空段；当前最多读取最近一百份历史索引。</p>
        <div class="table-scroll" tabindex="0" aria-label="现金逐月余额"><table><thead><tr><th>月份</th><th>余额</th><th>收入</th><th>支出</th></tr></thead><tbody>
          <tr v-for="row in historicPoints" :key="row.period"><th scope="row">{{ row.period }}</th><td v-for="item in series" :key="item.key" class="numeric">{{ amount(row.values[item.key], 'CNY', 2) }}</td></tr>
        </tbody></table></div>
        <p class="read-note">新口径只展示已发布的现金收支指标；旧月份未记录的收支保持空缺，原始月度快照保持不变。</p>
      </template>
    </section>
  </template>
</div></template>
