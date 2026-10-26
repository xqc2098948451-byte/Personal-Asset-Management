<script setup lang="ts">
import { computed, ref } from 'vue'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import DataStatusBadge from '../components/DataStatusBadge.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import RunContext from '../features/read/RunContext.vue'
import RiskSummary from '../features/read/RiskSummary.vue'
import FindingsTable from '../features/read/FindingsTable.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import DcaTable from '../features/read/DcaTable.vue'
import ManualControls from '../features/read/ManualControls.vue'
import { goldData, goldFinding, goldRiskData } from '../features/gold/contracts'
import { readEnvelope, sameRun } from '../features/read/contracts'
import { explain } from '../features/read/format'
import { problem, useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'

const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const manual = ref<InstanceType<typeof ManualControls>>()
const page = useResource(async () => readEnvelope(await client.request('/api/v1/gold/'), 'asset-read-v1', goldData))
const risks = useResource(async () => readEnvelope(await client.request('/api/v1/risk/'), 'risk-goal-read-v1', goldRiskData))
const value = computed(() => page.value.value), data = computed(() => value.value?.data)
const riskProblem = computed(() => {
  if (!value.value || !risks.value.value) return ''
  try { sameRun(value.value, risks.value.value); return '' } catch (cause) { return problem(cause) }
})
const riskValue = computed(() => !value.value || riskProblem.value ? null : risks.value.value)
const relevant = (row: Parameters<typeof goldFinding>[0]) => goldFinding(row, data.value?.funds.map(fund => fund.holding_id) ?? [])
function refresh() { void page.refresh(); void risks.refresh() }
</script>

<template><div class="read-page">
  <header class="read-page-header"><div><p class="eyebrow">投资资产</p><h1>黄金</h1><p>当前黄金基金的持仓、估值与定投计划。</p></div><button type="button" :disabled="page.busy.value || risks.busy.value" @click="refresh">重新读取</button></header>
  <ManualControls ref="manual" module="gold" :transport="client" @saved="refresh" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="value && data"><RunContext :context="value" />
    <section class="common-card"><h2>持仓与估值</h2><DataStatusBadge :status="data.data_status" :as-of-date="value.valuation_date" />
      <div class="metric-grid"><MetricValue label="黄金市值" :metric="data.market_value" /><MetricValue label="总份额" :metric="data.units" /><MetricValue label="总成本" :metric="data.total_cost" /></div>
      <div class="metric-grid"><MetricValue label="浮动盈亏" :metric="data.unrealized_pl" /><MetricValue label="浮动收益率" :metric="data.unrealized_return" /><MetricValue label="占投资资产比例" :metric="data.current_weight" /></div>
      <h3>黄金目标区间</h3><p>{{ explain(data.target_range, 'fraction') }}</p>
      <p class="read-note">当前比例由服务端按战略投资资产分母计算；个人总资产占比未提供，不以战略比例替代。目标区间随估值批次的策略版本保留。</p>
      <p class="read-note">汇总指标未保存或净值缺失时保持不可评估；逐只持仓事实可独立查看，不在页面补算。</p>
    </section>
    <section class="common-card"><h2>当前黄金基金</h2><p class="read-note">仅跟踪当前投资基金。最新净值及净值日期来自本次估值捕获的官方单位净值；黄金参考行情不替代基金净值。</p>
      <p class="read-note">黄金参考行情暂不可用：当前估值接口未提供独立参考行情，不影响按已捕获的基金净值展示估值。</p>
      <HoldingsTable :rows="data.funds" @archive="manual?.archive($event)" />
    </section>
    <section class="common-card"><h2>定投计划</h2><DcaTable :rows="data.dca_plans" :holdings="data.funds" /></section>
    <section class="common-card"><h2>人工确认与数据日期</h2><p class="read-note">按月确认基金代码、份额、总成本和在途事实。沿用与编辑先生成草稿，保存后才更新本模块确认日期；高影响修改需额外确认。</p>
      <p v-if="!data.last_confirmation.length" class="read-empty">尚无人工确认记录。</p>
      <ul v-else><li v-for="confirmation in data.last_confirmation" :key="confirmation.id">事实截至 {{ confirmation.as_of_date }}；实际确认时间 {{ confirmation.confirmed_at }}</li></ul>
      <p class="read-note">在途资金归属、现金是否已包含及成本是否已包含按已确认事实展示；未知归属不推定为已到账或已投资。</p>
    </section>
    <section class="common-card"><h2>相关风险</h2><ResourceFeedback :busy="risks.busy.value" :error="risks.error.value || riskProblem" :has-value="!!riskValue" :received-at="risks.receivedAt.value" @retry="risks.refresh" />
      <template v-if="riskValue"><p class="read-note">以下总状态为服务端组合总体评估；黄金相关明细单独筛选，不据此重算总体风险或覆盖率。</p>
        <RiskSummary :summary="riskValue.data" :date="riskValue.valuation_date" />
        <FindingsTable :rows="riskValue.data.known_findings.filter(relevant)" title="黄金已知风险" /><FindingsTable :rows="riskValue.data.unknown_rules.filter(relevant)" title="黄金未知与不可评估规则" />
      </template>
    </section>
  </template>
</div></template>
