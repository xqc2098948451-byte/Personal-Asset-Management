<script setup lang="ts">
import { snapshotCurrent, useSnapshotClock } from '../features/read/display-snapshot'
import { privacyMode } from '../features/theme/privacy'
import MetricBadge from '../components/MetricBadge.vue'
import LineIcon from '../components/LineIcon.vue'
import AssetTabs from '../components/AssetTabs.vue'
import RepaymentCoverage from '../features/finance/RepaymentCoverage.vue'
import LiabilityFinancialState from '../features/finance/LiabilityFinancialState.vue'
import { computed, defineAsyncComponent, inject, nextTick, ref, watch } from 'vue'
import { routeLocationKey, routerKey } from 'vue-router'
import ExpenseBudgetEditor from '../features/cash/ExpenseBudgetEditor.vue'
import { convertMinorToCny, expenseBudget, expensePeriod, expenseReceipt, fxRate, showMinor } from '../features/finance/contracts'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { usePostSaveRefresh } from '../features/read/post-save-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import MetricDelta from '../components/MetricDelta.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import type ManualControlsComponent from '../features/read/ManualControls.vue'
const ManualControls = defineAsyncComponent(() => import('../features/read/ManualControls.vue'))
import CashflowForm from '../features/cash/CashflowForm.vue'
import CashCalibration from '../features/cash/CashCalibration.vue'
import CashSchemeASyncDrawer from '../features/cash/CashSchemeASyncDrawer.vue'
import type { ImportedBalances } from '../features/cash/scheme-a-sync'
import { isAndroid } from '../features/mobile/android'
import { useCompactAssetLayout } from '../features/read/compact-asset-layout'
import '../features/read/asset-bento.css'
import { cashData, remainingDcaBudget } from '../features/cash/contracts'
import { expenseAmountLabel, expensePaymentStatus, expenseStatusLabel } from '../features/cash/recurring-expenses'
import { grossShare, reportDifference } from '../features/history/presentation'
import { balanceBasis } from '../features/cash/balance-basis'
import { day, integer, list, record } from '../features/read/decode'
import { overviewData, readEnvelope } from '../features/read/contracts'
import { amount, fixedDecimal, isExactZero } from '../features/read/format'
import { useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'

const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const page = useResource(async () => {
  const cash = readEnvelope(await client.request('/api/v1/cash/'), 'asset-read-v1', cashData)
  return { cash }
}, { key: 'cash:overview', transport: client })
// Portfolio weights are meaningful only for the same valuation as the cash ledger.
const overview = useResource(async () =>
  readEnvelope(await client.request('/api/v1/overview/'), 'asset-read-v1', overviewData),
  { key: 'cash:weight', transport: client })
const cashWeight = computed(() => {
  const snapshot = overview.value.value, cash = page.value.value?.cash
  return snapshot && cash && !overview.error.value && snapshot.run_id === cash.run_id &&
    snapshot.strategy_version_id === cash.strategy_version_id && snapshot.data_generation === cash.data_generation ? snapshot.data.top_level_weights.cash.value : null
})
const expenseList = useResource(async () => {
  const reply = record(await client.request('/api/v1/finance/state/'))
  const month = day(reply.business_date).slice(0, 7)
  const configured = reply.data === null ? undefined : record(record(reply.data).payload).expense_budget
  const current = configured === undefined ? null : expenseBudget(configured)
  return { month, items: current && current.month <= month ? current.items : null, fx: fxRate(reply.fx_rate),
    receipts: reply.expense_evidence === undefined ? [] : list(expenseReceipt)(reply.expense_evidence),
    generation: integer(reply.data_generation), date: day(reply.business_date), remainingDca: remainingDcaBudget(reply.dca_budget, month) }
})
const coverage = ref<InstanceType<typeof RepaymentCoverage> | null>(null)
async function refreshBudget() {
  await Promise.all([page.refresh(), overview.refresh(), expenseList.refresh(), coverage.value?.refresh?.()])
}
const refreshAfterSave = usePostSaveRefresh(refreshBudget, () => page.value.value?.cash.data_generation, client)
const value = page.value
const data = computed(() => value.value?.cash.data)
// Preserve one normal recovery interval before backing off repeated budget failures.
useAutoRefresh(refreshBudget, () => page.busy.value || expenseList.busy.value, 60_000,
  () => !!(page.error.value || expenseList.error.value), 2)
const activeTab = ref('accounts'), calibrating = ref(false)
const android = isAndroid()
const capturing = ref(false)
const importedBalances = ref<ImportedBalances>()
if (android) watch([() => api.state.sessionEpoch, () => api.state.accountId], () => {
  capturing.value = false
  closeCalibration()
}, { flush: 'sync' })
const cashPage = ref<HTMLElement|null>(null)
const compactLayout = useCompactAssetLayout(cashPage, 800)
const liabilitiesVisited = ref(false)
watch(activeTab, tab => { if (tab === 'liabilities') liabilitiesVisited.value = true }, { flush: 'sync' })
const expenseEditor = ref<InstanceType<typeof ExpenseBudgetEditor> | null>(null)
const route=inject(routeLocationKey,null)
watch(() => route?.query.tab, tab => {
  activeTab.value = tab === 'liabilities' ? tab : 'accounts'
}, { immediate: true })
watch(()=>[route?.fullPath,activeTab.value,!!data.value,coverage.value?.loaded],async()=>{
  if (route?.hash === '#repayment-timeline' && activeTab.value === 'liabilities' && coverage.value?.loaded) {
    await nextTick()
    document.getElementById('repayment-timeline')?.scrollIntoView?.()
  }
  if(route?.hash==='#fixed-expenses'&&activeTab.value==='accounts'){await nextTick();document.getElementById('fixed-expenses')?.scrollIntoView?.()}
},{immediate:true})
const accounts = computed(() => data.value?.categories.filter(row => row.classification !== 'FIXED_EXPENSE') ?? [])
const tabs = [
  { value: 'accounts', name: '现金账户', title: '账户' },
  { value: 'liabilities', name: '偿债覆盖', title: '安全底线与负债' },
]
function moveTab(event: KeyboardEvent) {
  const index = tabs.findIndex(item => item.value === activeTab.value)
  const delta = event.key === 'ArrowRight' ? 1 : -1
  const next = tabs[(index + delta + tabs.length) % tabs.length]!
  selectTab(next.value)
  document.getElementById('cash-tab-' + next.value)?.focus()
}
function selectTab(tab: string) {
  if (!router || !route) { activeTab.value = tab; return }
  void router.replace({ path: '/cash', query: { ...route.query, tab, bond: undefined, date: undefined }, hash: '' })
}
const budget = computed(() => data.value?.cash_budget)
const currentExpenses = computed(() => expenseList.error.value ? null : expenseList.value.value)
const expenseMonth = computed(() => currentExpenses.value?.month ?? budget.value?.month)
const currentBudget = computed(() => budget.value?.month === expenseMonth.value ? budget.value : null)
const fx = computed(() => currentExpenses.value?.fx ?? budget.value?.fx_rate)
const expenseDisplayAmount = (item: { original_amount_minor: number | string; currency: 'CNY' | 'USD'; amount_minor: number | string }) =>
  convertMinorToCny(item.original_amount_minor, item.currency, fx.value?.rate)?.toString() ?? item.amount_minor
const listedExpenses = computed(() => {
  const live = currentExpenses.value, published = currentBudget.value
  if (!live?.items) return (published?.items ?? []).map(item => {
    const paid = BigInt(item.paid_minor ?? (item.remaining_minor == null ? 0 : BigInt(item.amount_minor) - BigInt(item.remaining_minor)))
    return { ...item, paid, amount_minor: expenseDisplayAmount(item), editable: null,
      status: item.status ?? expensePaymentStatus(item, expenseMonth.value ?? '', item.settled, paid) }
  })
  const matchingSnapshot = live.generation === value.value?.cash.data_generation
  const publishedById = new Map(matchingSnapshot ? published?.items.map(item => [item.id, item]) : [])
  const receipts = new Map(live.receipts.map((receipt, index) => [receipt.id, { ...receipt, index }]))
  return live.items.map(item => {
    const active = item.paid_period === expensePeriod(item.cadence, live.month)
    let paid = 0n
    if (active) {
      const cutoff = item.calibration_event_id ? receipts.get(item.calibration_event_id)?.index : -1
      const captured = publishedById.get(item.id)
      // The finance endpoint returns only current-month receipts. A matching snapshot can resolve older annual evidence.
      paid = BigInt(item.paid_minor ?? captured?.paid_minor ?? item.calibrated_paid_minor)
      if (item.paid_minor === null && captured?.paid_minor == null && cutoff !== undefined) {
        for (const id of item.expense_event_ids) {
          const receipt = receipts.get(id)
          if (receipt && receipt.index > cutoff) paid += BigInt(receipt.amount_minor)
        }
      }
    }
    return { ...item, paid, amount_minor: expenseDisplayAmount(item), editable: item,
      status: expensePaymentStatus(item, live.month, active && item.settled, paid) }
  })
})
const expenseGroups = computed(() => {
  const monthly = listedExpenses.value.filter(item => item.cadence === 'MONTHLY')
  const annual = listedExpenses.value.filter(item => item.cadence === 'ANNUAL')
  const sum = (items: typeof monthly) => items.reduce((total, item) => total + BigInt(item.amount_minor), 0n)
  const live = currentExpenses.value?.items, published = currentBudget.value
  const monthlyTotal = live || monthly.length ? sum(monthly) : published?.monthly_total_minor ?? published?.total_minor
  const annualTotal = live || annual.length ? sum(annual) : published?.annual_total_minor ?? null
  const equivalent = annualTotal === null ? null : (BigInt(annualTotal) + 6n) / 12n
  return [
    { title: '每月固定支出', items: monthly, annual: false, total: monthlyTotal, footer: '每月合计', empty: '暂无每月固定支出，可添加房租等按月付款项目。' },
    { title: '年度固定支出', items: annual, annual: true, total: annualTotal, footer: '年度合计', empty: '暂无年度固定支出，可添加保险、订阅等年付项目。' },
  ].map(group => ({ ...group, equivalent }))
})
const expenseBasis = computed(() => {
  if (currentExpenses.value?.items) return '已确认明细'
  if (budget.value?.month !== expenseMonth.value) return '待确认'
  return budget.value?.basis === 'LEGACY_ESTIMATE' ? '沿用旧预算，预留为预计' : '估值快照'
})
const cashNumber = (value: string | null | undefined) => value == null ? '—' : privacyMode.value ? '****' : fixedDecimal(value).replace(/\B(?=(\d{3})+\.)/g, ',')
const minor = (value: number | string | bigint | null | undefined) => value == null ? '—' : cashNumber(showMinor(value))
const isNegative = (value: number | string | null | undefined) => /^-.*[1-9]/.test(String(value))
const flow = computed(() => data.value?.cashflow)
const cashBasis = computed(() => data.value ? balanceBasis(data.value.total_cash.value, data.value.categories) : null)
const accountShare = (balance: string | null) => privacyMode.value ? '****' :
  grossShare(balance, cashBasis.value?.accountTotal ?? null) ?? '—'
const snapshotGap = computed(() => reportDifference(data.value?.total_cash.value ?? null, cashBasis.value?.accountTotal ?? null))
const manual = ref<InstanceType<typeof ManualControlsComponent> | null>(null)
const router = inject(routerKey,null)
const entry = ref('calibrate')
watch(() => route?.query.action, action => {
  if (!route || !router || route.path !== '/cash' || typeof action !== 'string'
    || !['calibrate','salary','event'].includes(action)) return
  const query = {...route.query}
  delete query.action
  void router.replace({path:route.path,query,hash:route.hash})
  openCalibration(action)
}, {immediate:true})
function openCalibration(action='calibrate') {
  capturing.value = false
  entry.value = action
  calibrating.value = true
  void expenseList.refresh()
}
function closeCalibration() {
  calibrating.value = false
  importedBalances.value = undefined
}
function applyCapture(balances: ImportedBalances) {
  if (!capturing.value) return
  importedBalances.value = balances
  openCalibration()
}
async function addCaptureAccount() {
  capturing.value = false
  await nextTick()
  manual.value?.addHolding()
}
const sources = computed(() => [{ label: '现金估值', snapshot: value.value?.cash.snapshot }])
const clock = useSnapshotClock(() => sources.value.map(item => item.snapshot))
const outdated = computed(() => sources.value.flatMap(({ label, snapshot }) =>
  snapshot && !snapshotCurrent(snapshot, clock.value) ? [{ label, snapshot }] : []))
</script>

<template>
  <div ref="cashPage" class="read-page cash-page asset-bento-page">
    <h1 class="sr-only">现金</h1>
    <section class="cash-hero bento-card asset-card">
      <div class="cash-lead">
      <header class="cash-heading">
        <dl class="cash-metrics">
          <div data-budget-available><dt>可用现金余额</dt><dd class="metric-line"><span :data-metric-value="data ? '' : undefined" :class="{ 'negative-balance': isNegative(budget?.available_minor) }">{{ minor(budget?.available_minor) }}</span> <small>元</small>
            <small v-if="isNegative(budget?.available_minor)" class="negative-balance-note">余额为负</small></dd></div>
        </dl>
        <div class="cash-dateline">估值业务日 <time>{{ value?.cash.valuation_date ?? '—' }}</time>
          <details v-if="outdated.length" data-snapshot-badge>
            <summary>{{ outdated.some(item => item.snapshot.state === 'ERROR') ? '快照更新失败' : '快照已过期' }}</summary>
            <div v-for="{ label, snapshot } in outdated" :key="label">
              来源 {{ label }} · 生成时间（北京）<time :datetime="snapshot.generated_at">{{ new Date(snapshot.generated_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) }}</time> · 原因 {{ snapshot.reason || (snapshot.state === 'ERROR' ? '更新失败' : '超过有效期') }}
            </div>
          </details>
        </div>
      </header>
      <div class="ledger-line">账本余额 {{ budget?.balance_minor == null ? cashNumber(data?.total_cash.value) : minor(budget.balance_minor) }} 元 · 配置占比 {{ privacyMode ? '****' : amount(cashWeight, 'fraction', 2) }}
        <button v-if="cashBasis?.mismatch" class="diff-chip" @click="openCalibration()">快照差 {{ cashNumber(snapshotGap) }} 元 · 校对</button>
      </div>
      <details v-if="budget" class="cash-caption">
        <summary>可用现金计算明细</summary>
        <p>账本余额 {{ minor(budget.balance_minor) }} 元 − 未付月度固定支出 {{ minor(budget.remaining_monthly_minor ?? budget.remaining_fixed_minor) }} 元 − 未付本月到期年付 {{ minor(budget.remaining_annual_due_minor ?? 0) }} 元 − 剩余定投 {{ minor(budget.remaining_dca_minor) }} 元 = 可用现金 {{ minor(budget.available_minor) }} 元。</p>
      </details>
      </div>
      <dl class="cash-metrics cash-kpis hair-list">
        <div><dt>账户余额合计</dt><dd class="metric-line"><span>{{ cashNumber(cashBasis?.accountTotal) }}</span> <small>元</small>
          <MetricDelta :value="data?.previous_day_delta?.cash" :date="data?.previous_day_delta?.business_date"
            :label="!cashBasis || cashBasis.mismatch ? '估值现金' : undefined" />
        </dd></div>
        <div><dt>本月待付固定开支</dt><dd class="metric-line"><span>{{ minor(budget?.remaining_fixed_minor) }}</span> <small>元</small>
          <small v-if="budget?.annual_due_total_minor != null && BigInt(budget.annual_due_total_minor) > 0n" class="cash-metric-caption">本月到期年付总额 {{ minor(budget.annual_due_total_minor) }} 元</small>
        </dd></div>
        <div><dt>本月剩余定投</dt><dd class="metric-line"><span>{{ minor(budget?.remaining_dca_minor) }}</span> <small>元</small></dd></div>
        <div class="coverage-pill"><dt>生活费覆盖月数</dt><dd><MetricValue v-if="data" compact :metric="data.living_expense_coverage" /><span v-else>—</span></dd></div>
      </dl>
      <div class="cash-audit hair-list">
        <div><span>最近全局对账</span><span>{{ flow?.last_check?.as_of_date ?? '尚无记录' }}<template v-if="flow?.last_check"> · 差异 {{ cashNumber(flow.last_check.difference) }}</template></span></div>
        <div><span>CFETS 汇率</span><span>{{ fx?.rate ?? '—' }} {{ fx?.as_of_date }}</span></div>
      </div>
    </section>
    <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
    <div v-if="route" class="asset-tabs" role="tablist" aria-label="资产内容"
      @keydown.left.prevent="moveTab" @keydown.right.prevent="moveTab">
      <button v-for="item in tabs" :id="'cash-tab-' + item.value" :key="item.value" type="button" role="tab"
        :data-tab="item.value" :aria-controls="'cash-panel-' + item.value" :aria-selected="activeTab === item.value"
        :aria-label="item.value === 'accounts' ? item.name : item.title + ' · ' + item.name"
        :tabindex="activeTab === item.value ? 0 : -1" @click="selectTab(item.value)">{{ item.title }}</button>
    </div>
    <AssetTabs v-else id-prefix="cash" :model-value="activeTab" :items="tabs" @update:model-value="selectTab" />
    <ManualControls ref="manual" contextual module="cash" :transport="client" :assessment="value?.cash" @saved="refreshAfterSave()" />
    <div v-show="activeTab === 'accounts'" class="asset-panel" data-panel="accounts" id="cash-panel-accounts" aria-labelledby="cash-tab-accounts" role="tabpanel">
      <section class="bento-card asset-card cash-section" aria-label="现金账户">
        <div class="cash-bar">
          <small>最近校对 <time>{{ flow?.last_check?.as_of_date ?? '尚无记录' }}</time></small>
          <div class="cash-actions">
            <button type="button" @click="openCalibration()">余额校对</button>
            <button v-if="android" type="button" @click="capturing = true">手机自动采数校对</button>
            <button data-cash-add type="button" @click="manual?.addHolding()">＋ 添加账户</button>
          </div>
        </div>
        <p v-if="!data" class="read-note">账户列表和指标在取得可用估值后展示。可先校对余额或录入明细。</p>
        <p v-else-if="!accounts.length" class="read-empty">暂无已确认现金明细。</p>
        <ul v-else-if="compactLayout" class="asset-card-list hair-list" role="list" aria-label="现金分类与存放明细">
          <li v-for="row in accounts" :key="row.position_id ?? row.holding_id" class="asset-list-card asset-list-card-with-badge ledger-row">
            <span class="category-badge tone-cash" aria-hidden="true">
              <LineIcon name="cash" />
            </span>
            <div class="asset-list-line">
              <button class="account-edit" data-cash-edit type="button" :aria-label="'修改 ' + (row.storage_label || '现金明细')" @click="manual?.editHolding(row.position_id ?? row.holding_id)"><strong>{{ row.storage_label || '未提供' }}</strong></button>
              <span class="asset-list-figure" :class="{ 'negative-balance': isNegative(row.amount) }">{{ cashNumber(row.amount) }} 元</span>
            </div>
            <div class="asset-list-line">
              <small :class="{ 'negative-balance': isNegative(row.amount) }"><span v-if="isNegative(row.amount)">余额为负</span><template v-else>{{ row.confirmation.as_of_date }} · {{ accountShare(row.amount) }}</template></small>
              <div class="cash-row-actions">
                <button type="button" class="cash-row-edit" :aria-label="'修改账户，' + (row.storage_label || '现金明细')" @click="manual?.editHolding(row.position_id ?? row.holding_id)">修改</button>
                <button v-if="isExactZero(row.amount)" type="button" class="account-edit" :aria-label="'删除 ' + (row.storage_label || '现金账户')" @click="manual?.archive(row.position_id ?? row.holding_id)">删除</button>
              </div>
            </div>
          </li>
        </ul>
        <div v-else class="table-scroll" tabindex="0" aria-label="现金分类与存放明细">
          <table class="blotter-tbl"><thead><tr><th>账户 / 存放</th><th>确认日期</th><th class="numeric">占快照比</th><th class="numeric">余额（元）</th><th>操作</th></tr></thead><tbody>
            <tr v-for="row in accounts" :key="row.position_id ?? row.holding_id">
              <th scope="row"><button class="account-edit" data-cash-edit type="button" :aria-label="'修改 ' + (row.storage_label || '现金明细')" @click="manual?.editHolding(row.position_id ?? row.holding_id)">{{ row.storage_label || '未提供' }}</button></th>
              <td><time>{{ row.confirmation.as_of_date }}</time></td>
              <td class="account-share">{{ accountShare(row.amount) }}</td>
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
      <section id="fixed-expenses" class="bento-card asset-card cash-section expense-section" tabindex="-1">
        <div>
          <h2>固定支出</h2>
          <div class="expense-meta">
            <small v-if="expenseMonth">{{ expenseMonth }} · {{ expenseBasis }}</small>
            <small v-if="fx" class="cash-fx-badge">CFETS 美元中间价 {{ fx.rate }}<template v-if="fx.as_of_date"> · {{ fx.as_of_date }}</template></small>
          </div>
        </div>
        <ExpenseBudgetEditor ref="expenseEditor" :transport="client" @saved="refreshAfterSave(undefined, $event)" />
        <p v-if="expenseList.error.value" class="read-note panel-error" role="status">当前支出明细读取失败。<button type="button" @click="expenseList.refresh()">重试读取固定支出</button></p>
        <section v-for="group in expenseGroups" :key="group.title" class="expense-group" :aria-label="group.title">
          <h3>{{ group.title }}</h3>
          <p v-if="!group.items.length && !expenseList.busy.value" class="cash-caption">{{ group.empty }}</p>
          <div v-if="compactLayout && (group.items.length || group.total != null)" :aria-label="group.title + '明细'" role="group">
            <ul v-if="group.items.length" class="asset-card-list hair-list" role="list">
              <li v-for="(item, index) in group.items" :key="item.id || index" class="asset-list-card asset-list-card-with-badge ledger-row">
                <MetricBadge :name="group.annual ? 'calendar' : 'liability'" />
                <div class="asset-list-line"><strong>{{ item.name }}</strong><span class="asset-list-figure">{{ privacyMode ? '****' : expenseAmountLabel(item, item.currency === 'USD' && !fx) }}</span></div>
                <div class="asset-list-line">
                  <span>
                    <small v-if="group.annual">{{ item.due_month === null ? '月份未提供' : item.due_month + ' 月' }} · </small>
                    <span class="expense-status" :data-expense-status="item.status">{{ expenseStatusLabel(item, item.status) }}</span>
                  </span>
                  <button v-if="item.editable && expenseMonth" type="button" class="account-edit expense-edit" :aria-label="'管理支出，' + item.name"
                    @click="expenseEditor?.edit(expenseMonth, item.editable)">管理支出</button>
                </div>
              </li>
            </ul>
            <p class="expense-mobile-total">{{ group.footer }} {{ minor(group.total) }} 元
              <small v-if="group.annual" class="cash-metric-caption">折合月均 ¥{{ minor(group.equivalent) }}/月（计入生活费覆盖）</small>
            </p>
          </div>
          <div v-else-if="group.items.length || group.total != null" class="table-scroll" tabindex="0" :aria-label="group.title + '明细'">
            <table class="expense-table blotter-tbl">
              <thead v-if="group.items.length"><tr><th scope="col">支出项目</th><th v-if="group.annual" scope="col">预计月份</th>
                <th scope="col" class="numeric">金额</th><th scope="col">状态</th><th v-if="currentExpenses?.items" scope="col">操作</th></tr></thead>
              <tbody><tr v-for="(item,index) in group.items" :key="item.id || index">
                <th scope="row">{{ item.name }}</th>
                <td v-if="group.annual">{{ item.due_month === null ? '—' : item.due_month + ' 月' }}</td>
                <td class="numeric">{{ privacyMode ? '****' : expenseAmountLabel(item, item.currency === 'USD' && !fx) }}</td>
                <td><span class="expense-status" :data-expense-status="item.status">{{ expenseStatusLabel(item, item.status) }}</span></td>
                <td v-if="item.editable && expenseMonth">
                  <button type="button" class="account-edit expense-edit" :aria-label="'管理支出，' + item.name"
                    @click="expenseEditor?.edit(expenseMonth, item.editable)">管理支出</button>
                </td>
              </tr></tbody>
              <tfoot><tr><th scope="row">{{ group.footer }}</th><td :colspan="(group.annual ? 3 : 2) + (currentExpenses?.items ? 1 : 0)" class="numeric">
                {{ minor(group.total) }} 元
                <small v-if="group.annual" class="cash-metric-caption">折合月均 ¥{{ minor(group.equivalent) }}/月（计入生活费覆盖）</small>
              </td></tr></tfoot>
            </table>
          </div>
        </section>
      </section>
      <template v-if="value && data">
        <section id="dca-deductions" class="bento-card asset-card cash-extra" aria-labelledby="dca-manager-title">
          <h2 id="dca-manager-title">定投扣款管理</h2>
          <CashflowForm :transport="client" @saved="refreshAfterSave()" />
        </section>
      </template>
    </div>
    <div v-show="activeTab === 'liabilities'" class="bento-card asset-card cash-section liability-panel" data-panel="liabilities" id="cash-panel-liabilities" aria-labelledby="cash-tab-liabilities" role="tabpanel">
      <template v-if="liabilitiesVisited">
        <header class="cash-bar">
          <h2 class="liability-title"><MetricBadge name="shield" />负债到期覆盖</h2>
        </header>
        <p v-if="privacyMode" class="read-note">未偿本金 **** · 净资产 **** · 最大同日缺口 ****。隐私模式已隐藏逐期金额和负债编辑区。</p>
        <RepaymentCoverage v-else ref="coverage" :transport="client" />
        <KeepAlive>
          <LiabilityFinancialState v-if="!privacyMode" :transport="client" @saved="refreshAfterSave(undefined, $event)" />
        </KeepAlive>
      </template>
    </div>
    <CashSchemeASyncDrawer v-if="android && capturing" :transport="client" @close="capturing = false" @add="addCaptureAccount" @apply="applyCapture" />
    <CashCalibration v-if="calibrating" @capture="closeCalibration(); capturing = true" :entry="entry" :transport="client" :imported-balances="importedBalances" :budget="page.error.value ? undefined : budget" :budget-snapshot="value?.cash.snapshot" :valuation-date="value?.cash.valuation_date" :valuation-generation="value?.cash.data_generation" :current-dca="currentExpenses" @saved="refreshAfterSave()" @rebased="expenseList.refresh()" @close="closeCalibration" />
  </div>
</template>
<style scoped>
[data-snapshot-badge] { display:inline-block; font-size:12px; max-width:100%; overflow-wrap:anywhere; }
[data-snapshot-badge] summary { cursor:pointer; border:1px solid currentColor; border-radius:1em; padding:2px 8px; width:fit-content; }
</style>
<style scoped src="./cash-page.css"></style>
<style scoped>
.liability-title { display: flex; align-items: center; gap: 8px; }
.negative-balance, .negative-balance-note { color: var(--pam-danger); }
.negative-balance-note { display: block; margin-top: 2px; font-size: 12px; }
</style>
