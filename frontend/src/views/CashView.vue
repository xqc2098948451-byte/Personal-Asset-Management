<script setup lang="ts">
import { computed } from 'vue'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import DataStatusBadge from '../components/DataStatusBadge.vue'
import ChartPanel from '../components/ChartPanel.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import RunContext from '../features/read/RunContext.vue'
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
const series = [{ key: 'allocation.emergency_cash', name: '应急现金' }, { key: 'allocation.active_cash', name: '投资现金' }, { key: 'allocation.pending_cash', name: '待分配现金' }]
const trend = computed(() => monthlyChart(value.value?.monthly.points ?? [], series, '现金月度历史'))
</script>

<template><div class="read-page">
  <header class="read-page-header"><div><p class="eyebrow">月度账户事实</p><h1>现金</h1><p>月度人工确认的现金分类、计划用途与历史。</p></div><button type="button" :disabled="page.busy.value" @click="page.refresh">重新读取</button></header>
  <ManualControls module="cash" :transport="client" @saved="page.refresh" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="value && data"><RunContext :context="value.cash" />
    <section class="common-card"><h2>现金概况</h2><DataStatusBadge :status="data.data_status" :as-of-date="value.cash.valuation_date" />
      <MetricValue label="现金总额" :metric="data.total_cash" />
      <div class="metric-grid"><MetricValue label="应急现金" :metric="data.emergency_cash" /><MetricValue label="投资现金" :metric="data.investment_cash" /><MetricValue label="待分配现金" :metric="data.pending_allocation_cash" /></div>
      <p class="read-note">以上余额为月度人工确认事实，日期逐项保留，读取时间不代表余额确认时间。现金陈旧仅反映数据状态，不自动判为投资风险红色。</p>
      <p class="read-notice">应急现金{{ data.emergency_in_strategic_denominator ? '按当前策略计入战略分母' : '计入总资产，不进入战略分母' }}。待分配现金仍为现金，计划用途不代表已配置到目标资产，且不会重复计入该资产。</p>
    </section>
    <section class="common-card"><h2>账户 / 存放明细</h2><p class="read-note">业务分类与存放方式分别记录。当前接口未发布银行账户名称、存放机构或活期存款 / 货币基金等存放方式；账户名称和存放方式未提供。</p>
      <p v-if="!data.categories.length" class="read-empty">暂无已确认现金明细。</p>
      <div v-else class="table-scroll" tabindex="0" aria-label="现金分类与存放明细"><table><thead><tr><th>业务分类</th><th>现金记录</th><th>金额</th><th>计划用途</th><th>事实日期</th><th>实际确认时间</th><th>字段状态</th></tr></thead><tbody>
        <tr v-for="row in data.categories" :key="row.position_id ?? row.holding_id"><th scope="row">{{ label(row.classification) }}</th><td>{{ row.position_id ?? '记录标识未提供' }}<small>账户 / 存放：未提供</small></td><td class="numeric">{{ amount(row.amount, row.unit) }}</td><td>{{ row.intended_asset === null ? '计划用途未填写' : label(row.intended_asset) }}</td><td>{{ row.as_of_date }}</td><td>{{ row.confirmation.confirmed_at }}</td><td>字段状态未提供<small>以模块整体数据状态为准</small></td></tr>
      </tbody></table></div>
      <p class="read-note">计划用途可以留空，仅用于记录安排。保存现金事实不自动扣款、划转或执行资产配置。</p>
    </section>
    <section class="common-card"><h2>生活费覆盖</h2><MetricValue label="生活费覆盖月数" :metric="data.living_expense_coverage" />
      <p class="read-note">覆盖月数由服务端按应急现金与策略中的月度生活费计算。生活费缺失或不可用时保持无法可靠评估，不以全部现金替代应急现金。</p>
    </section>
    <section class="common-card"><h2>人工确认日期</h2><p v-if="!data.confirmation_date.length" class="read-empty">尚无人工确认记录。</p>
      <ul v-else><li v-for="confirmation in data.confirmation_date" :key="confirmation.id">事实截至 {{ confirmation.as_of_date }}；实际确认时间 {{ confirmation.confirmed_at }}</li></ul>
      <p class="read-note">本月沿用与修改先进入草稿，预览后确认；大幅余额变更需额外确认。保存只更新本模块事实，原始月度快照保持不变。</p>
    </section>
    <section class="common-card"><h2>月度历史</h2><p class="read-note">读取已保存的月度原件，每月保留当时策略、数据日期和原件依据；不使用当前余额回填历史。现金接口内的占位历史不作为历史数据。</p>
      <p v-if="value.historyProblem" role="alert">历史暂不可用：{{ value.historyProblem }}</p>
      <p v-else-if="!value.monthly.points.length" class="read-empty">尚无月度原始快照。</p>
      <template v-else><ChartPanel :chart="trend" /><p v-if="value.monthly.partial" role="status" class="read-notice">历史部分可用，失败月份保留空段；当前最多读取最近一百份历史索引。</p>
        <div class="table-scroll" tabindex="0" aria-label="现金逐月原件与策略"><table><thead><tr><th>月份</th><th>应急现金</th><th>投资现金</th><th>待分配现金</th><th>数据日期</th><th>历史策略</th><th>历史数据状态</th><th>历史投资风险</th><th>覆盖状态 / 缺失原因</th><th>原件状态 / 依据</th></tr></thead><tbody>
          <tr v-for="row in value.monthly.points" :key="row.period"><th scope="row">{{ row.period }}</th><td v-for="item in series" :key="item.key" class="numeric">{{ amount(row.values[item.key]) }}</td><td>{{ row.dataDate ?? '未提供' }}</td><td>{{ row.strategyId ?? '未提供' }}</td><td><DataStatusBadge v-if="row.dataStatus" :status="row.dataStatus" :as-of-date="row.dataDate" /><span v-else>未提供</span></td><td>{{ label(row.riskStatus) }}</td><td>{{ label(row.coverageStatus) }}<small v-for="missing in row.missingReasons" :key="missing">{{ missing }}</small></td><td>{{ row.problem ?? '原件可读；数据完整性见历史状态' }}<small v-if="row.snapshotId">快照 {{ row.snapshotId }}</small><small v-if="row.originalHash">原件哈希 {{ row.originalHash }}</small></td></tr>
        </tbody></table></div>
      </template>
    </section>
  </template>
</div></template>
