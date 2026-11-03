<script setup lang="ts">
import { computed, ref } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import ChartPanel from '../components/ChartPanel.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import ManualControls from '../features/read/ManualControls.vue'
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
const cashRows = computed(() => data.value?.categories.filter(row => row.classification !== 'FIXED_EXPENSE') ?? [])
const legacyPending = computed(() => cashRows.value.some(row => row.classification === 'PENDING_ALLOCATION'))
const series = [{ key: 'allocation.emergency_cash', name: '应急现金' }, { key: 'investmentWithLegacy', name: '投资现金' }]
function investmentWithLegacy(values: Record<string, string | null>): string | null {
  const active = values['allocation.active_cash'], legacy = values['allocation.pending_cash']
  if (active == null || legacy == null) return null
  const cents = (text: string) => { const [whole, decimal = ''] = text.split('.'); return BigInt(whole!) * 100n + BigInt(decimal.padEnd(2, '0')) }
  const result = cents(active) + cents(legacy)
  return `${result / 100n}.${String(result % 100n).padStart(2, '0')}`
}
const historicPoints = computed<MonthlyPoint[]>(() => (value.value?.monthly.points ?? []).map(row => ({ ...row,
  values: { ...row.values, investmentWithLegacy: investmentWithLegacy(row.values) } })))
const trend = computed(() => monthlyChart(historicPoints.value, series, '现金月度历史'))
const manual = ref<InstanceType<typeof ManualControls> | null>(null)
</script>

<template><div class="read-page">
  <ManualControls ref="manual" contextual module="cash" :transport="client" @saved="page.refresh" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="value && data">
    <section class="common-card"><h2>现金概况</h2>
      <MetricValue compact label="现金总额" :metric="data.total_cash" />
      <div class="metric-grid"><MetricValue compact label="应急现金" :metric="data.emergency_cash" /><MetricValue compact label="投资现金" :metric="data.investment_cash" /><MetricValue v-if="legacyPending" compact label="待分配现金（旧记录）" :metric="data.pending_allocation_cash" /></div>
      <p class="read-note">以上余额按已确认账户事实汇总；数据状态在系统监控中查看。</p>
      <p class="read-notice">应急现金{{ data.emergency_in_strategic_denominator ? '按当前策略计入战略分母' : '计入总资产，不进入战略分母' }}；投资现金进入战略分母。每月固定支出不是现金余额。</p>
      <p v-if="legacyPending" class="read-note">旧的待分配现金记录仍为现金，请在明细中改为投资现金；历史原件保持原分类。</p>
    </section>
    <section class="common-card"><h2>每月固定支出</h2>
      <MetricValue v-if="data.monthly_fixed_expense" compact label="固定支出合计" :metric="data.monthly_fixed_expense" />
      <p v-else class="read-empty">固定支出汇总尚不可用。</p>
      <p class="read-note">这是月度支出明细，不计入现金总额、总资产或投资配置分母；策略中的月生活费已包含固定与非固定支出，此处不重复相加。</p>
    </section>
    <section class="common-card"><div class="section-heading"><h2>账户 / 存放明细</h2><button data-cash-add type="button" @click="manual?.addHolding()">添加</button></div>
      <p class="read-note">按账户逐条记录，业务类型相同的金额计入同一分类汇总。</p>
      <p v-if="!data.categories.length" class="read-empty">暂无已确认现金明细。</p>
      <div v-else class="table-scroll" tabindex="0" aria-label="现金分类与存放明细"><table><thead><tr><th>业务分类</th><th>账户 / 存放</th><th>金额</th><th>计划用途</th><th>操作</th></tr></thead><tbody>
        <tr v-for="row in data.categories" :key="row.position_id ?? row.holding_id"><th scope="row">{{ label(row.classification) }}</th><td>{{ row.storage_label || '未提供' }}</td><td class="numeric">{{ amount(row.amount, row.classification === 'FIXED_EXPENSE' ? 'CNY_PER_MONTH' : row.unit, 2) }}</td><td>{{ row.planned_use || (row.intended_asset === null ? '计划用途未填写' : label(row.intended_asset)) }}</td><td><button data-cash-edit type="button" @click="manual?.editHolding(row.position_id ?? row.holding_id)">修改</button></td></tr>
      </tbody></table></div>
      <p class="read-note">计划用途可以留空，仅用于记录安排。保存现金事实不自动扣款、划转或执行资产配置。</p>
    </section>
    <section class="common-card"><h2>生活费覆盖</h2><MetricValue compact label="生活费覆盖月数" :metric="data.living_expense_coverage" />
      <p class="read-note">覆盖月数＝应急现金 ÷ 策略设置中的月生活费总额。该总额已含固定支出与非固定支出；固定支出明细不会再计入一次。</p>
    </section>
    <section class="common-card"><h2>月度历史</h2><p class="read-note">按已保存的月度快照展示；不使用当前余额回填历史。</p>
      <p v-if="value.historyProblem" role="alert">历史暂不可用：{{ value.historyProblem }}</p>
      <p v-else-if="!value.monthly.points.length" class="read-empty">尚无月度原始快照。</p>
      <template v-else><ChartPanel :chart="trend" /><p v-if="value.monthly.partial" role="status" class="read-notice">历史部分可用，失败月份保留空段；当前最多读取最近一百份历史索引。</p>
        <div class="table-scroll" tabindex="0" aria-label="现金逐月余额"><table><thead><tr><th>月份</th><th>应急现金</th><th>投资现金</th></tr></thead><tbody>
          <tr v-for="row in historicPoints" :key="row.period"><th scope="row">{{ row.period }}</th><td v-for="item in series" :key="item.key" class="numeric">{{ amount(row.values[item.key], 'CNY', 2) }}</td></tr>
        </tbody></table></div>
        <p class="read-note">历史投资现金展示值包含当时记录为待分配现金的金额；原始月度快照保持不变。</p>
      </template>
    </section>
  </template>
</div></template>
