<script setup lang="ts">
import AssetTabs from '../components/AssetTabs.vue'
import RepaymentCoverage from '../features/finance/RepaymentCoverage.vue'
import LiabilityFinancialState from '../features/finance/LiabilityFinancialState.vue'
import { computed, inject, nextTick, ref, watch } from 'vue'
import { routeLocationKey } from 'vue-router'
import ExpenseBudgetEditor from '../features/cash/ExpenseBudgetEditor.vue'
import { showMinor } from '../features/finance/contracts'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import ChartPanel from '../components/ChartPanel.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import ManualControls from '../features/read/ManualControls.vue'
import CashflowForm from '../features/cash/CashflowForm.vue'
import CashCalibration from '../features/cash/CashCalibration.vue'
import InvestmentHistory from '../features/finance/InvestmentHistory.vue'
import { cashData } from '../features/cash/contracts'
import { balanceBasis } from '../features/cash/balance-basis'
import { readEnvelope } from '../features/read/contracts'
import { amount, fixedDecimal } from '../features/read/format'
import { loadMonthly, monthlyChart } from '../features/read/monthly'
import type { MonthlyPoint } from '../features/read/monthly'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'

const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const page = useResource(async () => {
  const cash = readEnvelope(await client.request('/api/v1/cash/'), 'asset-read-v1', cashData)
  return { cash }
}, { key: 'cash:overview', transport: client })
const history = useResource(() => loadMonthly(client), { key: 'assets:monthly-trend', transport: client })
const value = computed(() => page.value.value ? { ...page.value.value, monthly: history.value.value ?? { points: [], partial: false }, historyProblem: history.error.value } : null)
const data = computed(() => value.value?.cash.data)
useAutoRefresh(() => Promise.all([page.refresh(), history.refresh()]), () => page.busy.value || history.busy.value)
const activeTab = ref('accounts'), calibrating = ref(false), investmentOpen = ref(false)
const liabilitiesVisited = ref(false)
watch(activeTab, tab => { if (tab === 'liabilities') liabilitiesVisited.value = true }, { flush: 'sync' })
const debtEditor = ref<InstanceType<typeof LiabilityFinancialState> | null>(null)
const debtDetails = ref<HTMLDetailsElement | null>(null)
const expenseEditor = ref<InstanceType<typeof ExpenseBudgetEditor> | null>(null)
async function addDebt() {
  if (!debtDetails.value || !debtEditor.value?.canAdd) return
  debtDetails.value.open = true
  debtEditor.value.add()
  await nextTick()
  Array.from(debtDetails.value.querySelectorAll<HTMLInputElement>('input[maxlength]')).at(-1)?.focus()
}
const route=inject(routeLocationKey,null)
watch(() => route?.query.tab, tab => {
  activeTab.value = tab === 'liabilities' ? 'liabilities' : 'accounts'
  investmentOpen.value = tab === 'dca'
}, { immediate: true })
watch(()=>[route?.hash,activeTab.value,!!data.value],async()=>{
  if(route?.hash==='#fixed-expenses'&&activeTab.value==='accounts'){await nextTick();document.getElementById('fixed-expenses')?.scrollIntoView?.()}
},{immediate:true})
const accounts = computed(() => data.value?.categories.filter(row => row.classification !== 'FIXED_EXPENSE') ?? [])
const legacyExpenses = computed(() => data.value?.categories.filter(row => row.classification === 'FIXED_EXPENSE') ?? [])
const tabs = [{ value: 'accounts', name: '现金账户' }, { value: 'liabilities', name: '偿债覆盖' }]
const budget = computed(() => data.value?.cash_budget)
const cashNumber = (value: string | null | undefined) => value == null ? '—' : fixedDecimal(value).replace(/\B(?=(\d{3})+\.)/g, ',')
const minor = (value: number | string | null | undefined) => value == null ? '—' : cashNumber(showMinor(value))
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
    <p class="cash-dateline">估值业务日 <time>{{ value?.cash.valuation_date ?? '—' }}</time></p>
    <dl class="cash-metrics">
      <div data-budget-available><dt>可用现金余额</dt><dd><span :data-metric-value="data ? '' : undefined">{{ minor(budget?.available_minor) }}</span> <small>元</small></dd></div>
      <div><dt>账户余额合计</dt><dd>{{ cashNumber(cashBasis?.accountTotal) }} <small>元</small></dd></div>
      <div><dt>本月固定生活开支</dt><dd>{{ minor(budget?.total_minor) }} <small>元</small></dd></div>
      <div><dt>本月剩余定投预计支出</dt><dd>{{ minor(budget?.remaining_dca_minor) }} <small>元</small></dd></div>
    </dl>
    <AssetTabs v-model="activeTab" :items="tabs" />
    <div v-show="activeTab === 'accounts'" data-panel="accounts" role="tabpanel">
      <section class="cash-section" aria-label="现金账户">
        <div class="cash-bar">
          <small>最近校对 <time>{{ flow?.last_check?.as_of_date ?? '尚无记录' }}</time></small>
          <div class="cash-actions"><button type="button" @click="calibrating=true">余额校对</button><button data-cash-add type="button" @click="manual?.addHolding()">＋ 添加明细</button></div>
        </div>
        <p v-if="!data" class="read-note">账户列表和指标在取得可用估值后展示。可先校对余额或录入明细。</p>
        <p v-else-if="!accounts.length" class="read-empty">暂无已确认现金明细。</p>
        <div v-else class="table-scroll" tabindex="0" aria-label="现金分类与存放明细">
          <table><thead><tr><th>账户 / 存放</th><th class="numeric">余额（元）</th></tr></thead><tbody>
            <tr v-for="row in accounts" :key="row.position_id ?? row.holding_id">
              <th scope="row"><button class="account-edit" data-cash-edit type="button" :aria-label="'修改 ' + (row.storage_label || '现金明细')" @click="manual?.editHolding(row.position_id ?? row.holding_id)">{{ row.storage_label || '未提供' }}</button></th>
              <td class="numeric">{{ cashNumber(row.amount) }}</td>
            </tr>
          </tbody></table>
        </div>

      </section>
      <section id="fixed-expenses" class="cash-section expense-section" tabindex="-1">
        <div><h2>本月固定支出</h2><small v-if="budget">{{ budget.month }} · {{ { CONFIRMED:'已确认明细', LEGACY_ESTIMATE:'沿用旧预算，预留为预计', UNKNOWN:'待确认' }[budget.basis] }}</small></div>
        <ExpenseBudgetEditor ref="expenseEditor" :transport="client" @saved="page.refresh" />
        <table v-if="budget" class="expense-table"><thead><tr><th>支出项目</th><th class="numeric">本月金额（元）</th></tr></thead>
          <tbody><tr v-for="(item,index) in budget.items" :key="index"><th scope="row"><button type="button" class="account-edit" :aria-label="'编辑本月固定支出，' + item.name" @click="expenseEditor?.edit()">{{ item.name }}</button></th><td class="numeric">{{ minor(item.amount_minor) }}</td></tr></tbody>
          <tfoot><tr><th scope="row">本月合计</th><td class="numeric">{{ minor(budget.total_minor) }}</td></tr></tfoot>
        </table><p v-else>尚无该月已发布的预算。</p>
        <details v-if="legacyExpenses.length" class="legacy-expenses"><summary>旧固定支出明细</summary>
          <table><thead><tr><th>支出项目 / 存放</th><th class="numeric">历史月支出</th></tr></thead><tbody>
            <tr v-for="row in legacyExpenses" :key="row.position_id ?? row.holding_id"><th scope="row"><button type="button" class="account-edit" @click="manual?.editHolding(row.position_id ?? row.holding_id)">{{ row.planned_use || row.storage_label || '旧固定支出' }}</button>
              <small v-if="row.storage_label && row.planned_use && row.storage_label !== row.planned_use"> · {{ row.storage_label }}</small></th>
              <td class="numeric">{{ amount(row.amount, 'CNY_PER_MONTH', 2) }}</td></tr>
          </tbody></table>
        </details>
      </section>
      <template v-if="value && data">
        <details class="cash-extra"><summary>余额依据与生活费覆盖</summary>
          <p>账户金额为最近录入或校对的快照。固定支出尚需预留 {{ minor(budget?.remaining_fixed_minor) }} 元。</p>
          <MetricValue compact label="生活费覆盖月数" :metric="data.living_expense_coverage" />
          <p v-if="cashBasis?.mismatch" class="read-notice" role="status" data-cash-basis>账本余额与账户快照合计（{{ amount(cashBasis.accountTotal, 'CNY', 2) }}）不同。请在“余额校对”中逐项核对存放位置。</p>
          <p v-if="!flow || flow.state === 'UNSET'" class="read-note">尚未校对现金基准。请按存放位置确认全部可用现金；工资到账状态不按计划日期推断。</p>
        </details>
        <details class="cash-extra" :open="investmentOpen" @toggle="investmentOpen=($event.currentTarget as HTMLDetailsElement).open"><summary>定投核验</summary>
          <MetricValue v-if="flow" compact label="模拟投资在途" :metric="flow.pending_investment" />
          <CashflowForm :transport="client" @saved="page.refresh" /><InvestmentHistory :transport="client" />
        </details>
    <details class="common-card"><summary>月度余额与收支趋势</summary><p class="read-note">按已保存的月度快照展示；不使用当前余额回填历史。</p>
      <ResourceFeedback :busy="history.busy.value" :error="history.error.value?'历史暂不可用 · '+history.error.value:''" :has-value="!!history.value.value" :received-at="history.receivedAt.value" @retry="history.refresh" />
      <p v-if="!history.busy.value && !history.error.value && !value.monthly.points.length" class="read-empty">尚无月度原始快照。</p>
      <template v-if="value.monthly.points.length"><ChartPanel :chart="trend" /><p v-if="value.monthly.partial" role="status" class="read-notice">历史部分可用，缺少原件的月份保留空段。</p>
        <div class="table-scroll" tabindex="0" aria-label="现金逐月余额"><table><thead><tr><th>月份</th><th>余额</th><th>收入</th><th>支出</th></tr></thead><tbody>
          <tr v-for="row in historicPoints" :key="row.period"><th scope="row">{{ row.period }}</th><td v-for="item in series" :key="item.key" class="numeric">{{ amount(row.values[item.key], 'CNY', 2) }}</td></tr>
        </tbody></table></div>
        <p class="read-note">新口径只展示已发布的现金收支指标；旧月份未记录的收支保持空缺，原始月度快照保持不变。</p>
      </template>
    </details>
      </template>
    </div>
    <div v-show="activeTab === 'liabilities'" class="cash-section" data-panel="liabilities" role="tabpanel">
      <template v-if="liabilitiesVisited">
        <header class="cash-bar"><h2>负债到期覆盖</h2><button class="debt-add" type="button" :disabled="!debtEditor?.canAdd" @click="addDebt">＋ 添加负债</button></header>
        <RepaymentCoverage :transport="client" />
        <details ref="debtDetails" class="cash-extra"><summary>负债明细与偿债预测设置</summary>
          <LiabilityFinancialState ref="debtEditor" external-add :transport="client" @saved="page.refresh" />
        </details>
      </template>
    </div>
    <CashCalibration v-if="calibrating" :transport="client" @saved="page.refresh" @close="calibrating=false" />
  </div>
</template>
<style scoped src="./cash-page.css"></style>
