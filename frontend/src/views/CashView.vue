<script setup lang="ts">
import AssetTabs from '../components/AssetTabs.vue'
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
import CashCalibration from '../features/cash/CashCalibration.vue'
import InvestmentHistory from '../features/finance/InvestmentHistory.vue'
import { cashData } from '../features/cash/contracts'
import { balanceBasis } from '../features/cash/balance-basis'
import { readEnvelope } from '../features/read/contracts'
import { amount, label } from '../features/read/format'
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
const activeTab=ref('accounts'),accountFilter=ref('ALL'),calibrating=ref(false)
const visibleRows = computed(() => data.value?.categories.filter(row=>accountFilter.value==='ALL'||(accountFilter.value==='EXPENSE')===(row.classification==='FIXED_EXPENSE')) ?? [])
const tabs=[{value:'accounts',name:'账户明细'},{value:'dca',name:'定投核验'},{value:'liabilities',name:'负债覆盖'}]
const filters=[['ALL','全部'],['CASH','现金余额'],['EXPENSE','固定支出']]
const flow = computed(() => data.value?.cashflow)
const cashBasis = computed(() => data.value ? balanceBasis(data.value.total_cash.value, data.value.categories) : null)
const series = [{ key: 'cashflow.balance', name: '余额' }, { key: 'cashflow.monthly_income', name: '收入' }, { key: 'cashflow.monthly_expense', name: '支出' }]
const historicPoints = computed<MonthlyPoint[]>(() => value.value?.monthly.points ?? [])
const trend = computed(() => monthlyChart(historicPoints.value, series, '现金月度历史'))
const manual = ref<InstanceType<typeof ManualControls> | null>(null)
const cashLabel = (kind: string) => kind === 'FIXED_EXPENSE' ? '每月固定支出' : kind === 'INVESTMENT' ? '现金余额' : '现金余额（旧记录）'
</script>

<template><div class="read-page">
  <ManualControls ref="manual" contextual module="cash" :transport="client" :assessment="value?.cash" @saved="page.refresh" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <AssetTabs v-model="activeTab" :items="tabs" />
  <section v-if="!data && activeTab==='accounts'" role="tabpanel" data-panel="accounts" class="common-card">
    <div class="section-heading"><h2>账户 / 存放明细</h2><div class="cash-actions"><button class="calibration-entry" type="button" @click="calibrating=true">余额校对</button><button class="add-entry" data-cash-add type="button" @click="manual?.addHolding()">＋ 添加明细</button></div></div>
    <p class="read-note">账户列表和指标在取得可用估值后展示。可先校对余额或录入明细。</p>
  </section>
  <template v-if="value && data">
    <div v-show="activeTab==='dca'" class="read-page" data-panel="dca" role="tabpanel">
      <section class="common-card"><h2>定投模拟</h2><MetricValue v-if="flow" compact label="模拟投资在途" :metric="flow.pending_investment" /><p class="read-note">模拟待确认不生成真实份额。已确认的实际投资与结算记录只读保留。</p></section>
      <CashflowForm :transport="client" @saved="page.refresh" /><InvestmentHistory :transport="client" />
    </div>
    <div v-show="activeTab==='liabilities'" class="read-page" data-panel="liabilities" role="tabpanel"><RepaymentCoverage :transport="client" /><FinancialState :transport="client" section="liabilities" @saved="page.refresh" /></div>
    <div v-show="activeTab==='accounts'" class="read-page" data-panel="accounts" role="tabpanel">
    <section class="common-card"><div class="section-heading"><h2>账户 / 存放明细</h2><div class="cash-actions"><button class="calibration-entry" type="button" @click="calibrating=true">余额校对</button><button class="add-entry" data-cash-add type="button" @click="manual?.addHolding()">＋ 添加明细</button></div></div>
      <p class="read-note">账户金额为最近录入或校对的快照；可用现金还会反映账本中的资金变动，固定支出不计入现金余额。</p>
      <div class="read-actions filter-choices" aria-label="账户明细分类"><button v-for="[key,name] in filters" :key="key" type="button" :aria-pressed="accountFilter===key" @click="accountFilter=key!">{{ name }}</button></div>
      <div class="cash-totals"><MetricValue compact label="可用现金合计" :metric="data.total_cash" /><MetricValue v-if="data.monthly_fixed_expense" compact label="每月固定支出合计" :metric="data.monthly_fixed_expense" /></div>
      <p v-if="cashBasis?.mismatch" class="read-notice" role="status" data-cash-basis>可用现金与账户快照合计（{{ amount(cashBasis.accountTotal, 'CNY', 2) }}）不同，尚不能按当前存放位置分配账本余额。请在“余额校对”中核对全部账户；系统不会自动分摊差额或改写旧记录。</p>
      <p v-if="!flow||flow.state==='UNSET'" class="read-notice">尚未校对现金基准。请按存放位置确认全部可用现金；工资到账状态不按计划日期推断。</p>
      <p v-if="!visibleRows.length" class="read-empty">暂无已确认现金明细。</p>
      <div v-else class="table-scroll" tabindex="0" aria-label="现金分类与存放明细"><table><thead><tr><th>业务分类</th><th>账户 / 存放</th><th class="numeric">金额</th><th>计划用途</th><th>操作</th></tr></thead><tbody>
        <tr v-for="row in visibleRows" :key="row.position_id ?? row.holding_id"><th scope="row">{{ cashLabel(row.classification) }}</th><td>{{ row.storage_label || '未提供' }}</td><td class="numeric">{{ amount(row.amount, row.classification === 'FIXED_EXPENSE' ? 'CNY_PER_MONTH' : row.unit, 2) }}</td><td>{{ row.planned_use || (row.intended_asset === null ? '计划用途未填写' : label(row.intended_asset)) }}</td><td><button data-cash-edit type="button" @click="manual?.editHolding(row.position_id ?? row.holding_id)">修改</button></td></tr>
      </tbody></table></div>
      <p class="read-note">计划用途可以留空，仅用于记录安排。保存现金事实不自动扣款、划转或执行资产配置。</p>
    </section>
    <section class="common-card living-coverage"><h2>生活费覆盖</h2><MetricValue compact label="生活费覆盖月数" :metric="data.living_expense_coverage" />
      <p class="read-note">覆盖月数＝全部可用现金余额 ÷ 每月固定支出合计；两项均来自现金模块。固定支出未填写或合计为零时不可计算。</p>
    </section>
    <details class="common-card"><summary>月度余额与收支趋势</summary><p class="read-note">按已保存的月度快照展示；不使用当前余额回填历史。</p>
      <ResourceFeedback :busy="history.busy.value" :error="history.error.value" :has-value="!!history.value.value" :received-at="history.receivedAt.value" @retry="history.refresh" />
      <p v-if="!history.busy.value && !history.error.value && !value.monthly.points.length" class="read-empty">尚无月度原始快照。</p>
      <template v-if="value.monthly.points.length"><ChartPanel :chart="trend" /><p v-if="value.monthly.partial" role="status" class="read-notice">历史部分可用，失败月份保留空段；当前最多读取最近一百份历史索引。</p>
        <div class="table-scroll" tabindex="0" aria-label="现金逐月余额"><table><thead><tr><th>月份</th><th>余额</th><th>收入</th><th>支出</th></tr></thead><tbody>
          <tr v-for="row in historicPoints" :key="row.period"><th scope="row">{{ row.period }}</th><td v-for="item in series" :key="item.key" class="numeric">{{ amount(row.values[item.key], 'CNY', 2) }}</td></tr>
        </tbody></table></div>
        <p class="read-note">新口径只展示已发布的现金收支指标；旧月份未记录的收支保持空缺，原始月度快照保持不变。</p>
      </template>
    </details>
    </div>
  </template>
  <CashCalibration v-if="calibrating" :transport="client" @saved="page.refresh" @close="calibrating=false" />
</div></template>

<style scoped>.cash-actions{display:flex;align-items:center;flex-wrap:wrap;gap:8px}.cash-actions .calibration-entry{background:none;border-color:transparent;color:var(--pam-link);font-size:12px}.cash-totals{display:flex;flex-wrap:wrap;gap:28px;margin:20px 0}.living-coverage{width:100%}.cash-actions button{white-space:nowrap}</style>
