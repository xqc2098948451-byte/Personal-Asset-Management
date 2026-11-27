<script setup lang="ts">
import AssetTabs from '../components/AssetTabs.vue'
import RepaymentCoverage from '../features/finance/RepaymentCoverage.vue'
import LiabilityFinancialState from '../features/finance/LiabilityFinancialState.vue'
import { computed, inject, nextTick, ref, watch } from 'vue'
import { routeLocationKey } from 'vue-router'
import ExpenseBudgetEditor from '../features/cash/ExpenseBudgetEditor.vue'
import { expenseBudget, showMinor } from '../features/finance/contracts'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import ChartPanel from '../components/ChartPanel.vue'
import SnapshotWarning from '../features/read/SnapshotWarning.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import ManualControls from '../features/read/ManualControls.vue'
import CashflowForm from '../features/cash/CashflowForm.vue'
import CashCalibration from '../features/cash/CashCalibration.vue'
import InvestmentHistory from '../features/finance/InvestmentHistory.vue'
import { cashData } from '../features/cash/contracts'
import { balanceBasis } from '../features/cash/balance-basis'
import { day, record } from '../features/read/decode'
import { readEnvelope } from '../features/read/contracts'
import { amount, fixedDecimal, isExactZero } from '../features/read/format'
import { loadMonthly, monthlyChart } from '../features/read/monthly'
import type { MonthlyPoint } from '../features/read/monthly'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'

const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const page = useResource(async () => {
  const cash = readEnvelope(await client.request('/api/v1/cash/'), 'asset-read-v1', cashData)
  return { cash }
}, { key: 'cash:overview', transport: client })
const expenseList = useResource(async () => {
  const reply = record(await client.request('/api/v1/finance/state/'))
  const month = day(reply.business_date).slice(0, 7)
  const configured = reply.data === null ? undefined : record(record(reply.data).payload).expense_budget
  const current = configured === undefined ? null : expenseBudget(configured)
  return current?.month === month ? current : { month, items: null }
})
async function refreshBudget() {
  await Promise.all([page.refresh(), expenseList.refresh()])
}
const history = useResource(() => loadMonthly(client), { key: 'assets:monthly-trend', transport: client })
const value = computed(() => page.value.value ? { ...page.value.value, monthly: history.value.value ?? { points: [], partial: false }, historyProblem: history.error.value } : null)
const data = computed(() => value.value?.cash.data)
useAutoRefresh(() => Promise.all([refreshBudget(), history.refresh()]), () => page.busy.value || history.busy.value || expenseList.busy.value)
const activeTab = ref('accounts'), calibrating = ref(false), investmentOpen = ref(false)
const liabilitiesVisited = ref(false), investmentVisited = ref(false)
watch(activeTab, tab => { if (tab === 'liabilities') liabilitiesVisited.value = true }, { flush: 'sync' })
watch(investmentOpen, open => { if (open) investmentVisited.value = true }, { flush: 'sync' })
const expenseEditor = ref<InstanceType<typeof ExpenseBudgetEditor> | null>(null)
const route=inject(routeLocationKey,null)
watch(() => route?.query.tab, tab => {
  activeTab.value = tab === 'liabilities' ? 'liabilities' : 'accounts'
  investmentOpen.value = tab === 'dca'
}, { immediate: true })
watch(()=>[route?.hash,activeTab.value,!!data.value],async()=>{
  if(route?.hash==='#fixed-expenses'&&activeTab.value==='accounts'){await nextTick();document.getElementById('fixed-expenses')?.scrollIntoView?.()}
},{immediate:true})
const accounts = computed(() => data.value?.categories.filter(row => row.classification !== 'FIXED_EXPENSE') ?? [])
const tabs = [{ value: 'accounts', name: '现金账户' }, { value: 'liabilities', name: '偿债覆盖' }]
const budget = computed(() => data.value?.cash_budget)
const currentExpenses = computed(() => expenseList.error.value ? null : expenseList.value.value)
const expenseMonth = computed(() => currentExpenses.value?.month ?? budget.value?.month)
const listedExpenses = computed(() => currentExpenses.value?.items ?? (
  budget.value && budget.value.month === expenseMonth.value
    ? budget.value.items.map(item => ({ ...item, id: '' }))
    : null
))
const listedExpenseTotal = computed(() => currentExpenses.value?.items
  ? currentExpenses.value.items.reduce((sum, item) => sum + BigInt(item.amount_minor), 0n).toString()
  : budget.value?.month === expenseMonth.value ? budget.value?.total_minor : null)
const expenseBasis = computed(() => {
  if (currentExpenses.value?.items) return '已确认明细'
  if (budget.value?.month !== expenseMonth.value) return '待确认'
  return budget.value?.basis === 'LEGACY_ESTIMATE' ? '沿用旧预算，预留为预计' : '估值快照'
})
const cashNumber = (value: string | null | undefined) => value == null ? '—' : fixedDecimal(value).replace(/\B(?=(\d{3})+\.)/g, ',')
const minor = (value: number | string | null | undefined) => value == null ? '—' : cashNumber(showMinor(value))
const isNegative = (value: number | string | null | undefined) => Number(value) < 0
const flow = computed(() => data.value?.cashflow)
const cashBasis = computed(() => data.value ? balanceBasis(data.value.total_cash.value, data.value.categories) : null)
const series = [{ key: 'cashflow.balance', name: '余额' }, { key: 'cashflow.monthly_income', name: '收入' }, { key: 'cashflow.monthly_expense', name: '支出' }]
const historicPoints = computed<MonthlyPoint[]>(() => value.value?.monthly.points ?? [])
const trend = computed(() => monthlyChart(historicPoints.value, series, '现金月度历史'))
const manual = ref<InstanceType<typeof ManualControls> | null>(null)
</script>

<template>
  <div class="read-page cash-page">
    <h1 class="sr-only">现金</h1>
    <ManualControls ref="manual" contextual module="cash" :transport="client" :assessment="value?.cash" @saved="page.refresh" />
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
    <SnapshotWarning v-if="value" :sources="[{ label: '现金估值', snapshot: value.cash.snapshot }]" />
    <p class="cash-dateline">估值业务日 <time>{{ value?.cash.valuation_date ?? '—' }}</time></p>
    <dl class="cash-metrics">
      <div data-budget-available><dt>可用现金余额</dt><dd><span :data-metric-value="data ? '' : undefined" :class="{ 'negative-balance': isNegative(budget?.available_minor) }">{{ minor(budget?.available_minor) }}</span> <small>元</small>
        <small v-if="isNegative(budget?.available_minor)" class="negative-balance-note">余额为负</small></dd></div>
      <div><dt>账户余额合计</dt><dd>{{ cashNumber(cashBasis?.accountTotal) }} <small>元</small></dd></div>
      <div><dt>本月固定生活开支</dt><dd>{{ minor(budget?.total_minor) }} <small>元</small></dd></div>
      <div><dt>本月剩余定投预计支出</dt><dd>{{ minor(budget?.remaining_dca_minor) }} <small>元</small></dd></div>
    </dl>
    <AssetTabs v-model="activeTab" :items="tabs" />
    <div v-show="activeTab === 'accounts'" data-panel="accounts" role="tabpanel">
      <section class="cash-section" aria-label="现金账户">
        <div class="cash-bar">
          <small>最近校对 <time>{{ flow?.last_check?.as_of_date ?? '尚无记录' }}</time></small>
          <div class="cash-actions"><button type="button" @click="calibrating=true">余额校对</button><button data-cash-add type="button" @click="manual?.addHolding()">＋ 添加账户</button></div>
        </div>
        <p v-if="!data" class="read-note">账户列表和指标在取得可用估值后展示。可先校对余额或录入明细。</p>
        <p v-else-if="!accounts.length" class="read-empty">暂无已确认现金明细。</p>
        <div v-else class="table-scroll" tabindex="0" aria-label="现金分类与存放明细">
          <table><thead><tr><th>账户 / 存放</th><th class="numeric">余额（元）</th><th>操作</th></tr></thead><tbody>
            <tr v-for="row in accounts" :key="row.position_id ?? row.holding_id">
              <th scope="row"><button class="account-edit" data-cash-edit type="button" :aria-label="'修改 ' + (row.storage_label || '现金明细')" @click="manual?.editHolding(row.position_id ?? row.holding_id)">{{ row.storage_label || '未提供' }}</button></th>
              <td class="numeric"><span :class="{ 'negative-balance': isNegative(row.amount) }">{{ cashNumber(row.amount) }}</span>
                <small v-if="isNegative(row.amount)" class="negative-balance-note">余额为负</small></td>
              <td><div class="cash-row-actions">
                <button type="button" class="cash-row-edit" :aria-label="'修改账户，' + (row.storage_label || '现金明细')" @click="manual?.editHolding(row.position_id ?? row.holding_id)">修改</button>
                <button v-if="isExactZero(row.amount)" type="button" class="account-edit" :aria-label="'删除 ' + (row.storage_label || '现金账户')" @click="manual?.archive(row.position_id ?? row.holding_id)">删除</button>
              </div></td>
            </tr>
          </tbody></table>
        </div>

        <p v-if="accounts.length" class="read-note">余额校对为零后，可以删除账户。</p>
      </section>
      <section id="fixed-expenses" class="cash-section expense-section" tabindex="-1">
        <div><h2>本月固定支出</h2><small v-if="expenseMonth">{{ expenseMonth }} · {{ expenseBasis }}</small></div>
        <ExpenseBudgetEditor ref="expenseEditor" :transport="client" @saved="refreshBudget" />
        <p v-if="expenseList.error.value" class="read-note" role="status">当前支出明细读取失败。<button type="button" @click="expenseList.refresh()">重试读取固定支出</button></p>
        <table v-if="listedExpenses" class="expense-table">
          <thead><tr><th>支出项目</th><th class="numeric">本月金额（元）</th><th v-if="currentExpenses?.items" scope="col">操作</th></tr></thead>
          <tbody><tr v-for="(item,index) in listedExpenses" :key="item.id || index">
            <th scope="row">{{ item.name }}</th>
            <td class="numeric">{{ minor(item.amount_minor) }}</td>
            <td v-if="currentExpenses?.items">
              <button type="button" class="account-edit expense-edit" :aria-label="'管理支出，' + item.name"
                @click="expenseEditor?.edit(currentExpenses.month, item)">管理支出</button>
            </td>
          </tr></tbody>
          <tfoot><tr><th scope="row">本月合计</th><td class="numeric">{{ minor(listedExpenseTotal) }}</td><td v-if="currentExpenses?.items"></td></tr></tfoot>
        </table><p v-else-if="!expenseList.busy.value && !expenseList.error.value">尚无该月已发布的预算。</p>
      </section>
      <template v-if="value && data">
        <section class="cash-extra" aria-labelledby="cash-balance-basis"><h2 id="cash-balance-basis">余额依据与生活费覆盖</h2>
          <p class="cash-caption">账户余额以最近录入或校对为基准，计入其后的定投扣款及冲销。</p>
          <MetricValue compact label="生活费覆盖月数" :metric="data.living_expense_coverage" />
          <details v-if="budget" class="cash-caption">
            <summary>可用现金计算明细</summary>
            <p>账本余额 {{ minor(budget.balance_minor) }} 元 − 未付固定支出 {{ minor(budget.remaining_fixed_minor) }} 元 − 剩余定投 {{ minor(budget.remaining_dca_minor) }} 元 = 可用现金 {{ minor(budget.available_minor) }} 元。</p>
          </details>
          <p v-if="cashBasis?.mismatch" class="read-notice" role="status" data-cash-basis>账本余额与账户快照合计（{{ amount(cashBasis.accountTotal, 'CNY', 2) }}）不同。请在“余额校对”中逐项核对存放位置。</p>
          <p v-if="!flow || flow.state === 'UNSET'" class="cash-caption">尚未校对现金基准。请逐账户核对余额和工资到账状态。</p>
        </section>
        <details class="cash-extra" :open="investmentOpen" @toggle="investmentOpen=($event.currentTarget as HTMLDetailsElement).open"><summary>定投扣款管理</summary>
          <CashflowForm v-if="investmentVisited" :transport="client" @saved="page.refresh" /><InvestmentHistory :transport="client" />
        </details>
    <section class="cash-extra common-card" aria-labelledby="cash-monthly-trend"><h2 id="cash-monthly-trend">月度余额与收支趋势</h2><p class="cash-caption">数据来自已保存的月度快照，缺失月份留空。</p>
      <ResourceFeedback :busy="history.busy.value" :error="history.error.value?'历史暂不可用 · '+history.error.value:''" :has-value="!!history.value.value" :received-at="history.receivedAt.value" @retry="history.refresh" />
      <p v-if="!history.busy.value && !history.error.value && !value.monthly.points.length" class="read-empty">尚无月度原始快照。</p>
      <template v-if="value.monthly.points.length"><ChartPanel :chart="trend" /><p v-if="value.monthly.partial" role="status" class="read-notice">历史部分可用，缺少原件的月份保留空段。</p>
        <div class="table-scroll" tabindex="0" aria-label="现金逐月余额"><table><thead><tr><th>月份</th><th>余额</th><th>收入</th><th>支出</th></tr></thead><tbody>
          <tr v-for="row in historicPoints" :key="row.period"><th scope="row">{{ row.period }}</th><td v-for="item in series" :key="item.key" class="numeric">{{ amount(row.values[item.key], 'CNY', 2) }}</td></tr>
        </tbody></table></div>
        <p class="cash-caption">收支取已发布指标，旧月份未记录的收支留空。</p>
      </template>
    </section>
      </template>
    </div>
    <div v-show="activeTab === 'liabilities'" class="cash-section liability-panel" data-panel="liabilities" role="tabpanel">
      <template v-if="liabilitiesVisited">
        <header class="cash-bar"><h2>负债到期覆盖</h2></header>
        <RepaymentCoverage :transport="client" />
        <LiabilityFinancialState :transport="client" @saved="page.refresh" />
      </template>
    </div>
    <CashCalibration v-if="calibrating" :transport="client" :budget="page.error.value ? undefined : budget" :budget-snapshot="value?.cash.snapshot" :valuation-date="value?.cash.valuation_date" :valuation-generation="value?.cash.data_generation" @saved="page.refresh" @close="calibrating=false" />
  </div>
</template>
<style scoped src="./cash-page.css"></style>
<style scoped>
.negative-balance, .negative-balance-note { color: var(--pam-danger); }
.negative-balance-note { display: block; margin-top: 2px; font-size: 12px; }
</style>
