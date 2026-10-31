<script setup lang="ts">
import { computed, ref } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import RunContext from '../features/read/RunContext.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import ManualControls from '../features/read/ManualControls.vue'
import RiskSummary from '../features/read/RiskSummary.vue'
import FindingsTable from '../features/read/FindingsTable.vue'
import PublicBondData from '../features/bonds/PublicBondData.vue'
import { bondsData, bondRiskData, cashflowsData, quoteRow } from '../features/bonds/contracts'
import { list, record } from '../features/read/decode'
import { pagination, readEnvelope, sameRun } from '../features/read/contracts'
import { amount, explain, label, reason } from '../features/read/format'
import { problem, useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const manual = ref<InstanceType<typeof ManualControls>>()
const market = ref<InstanceType<typeof PublicBondData>>()
const page = useResource(async () => readEnvelope(await client.request('/api/v1/bonds/'), 'asset-read-v1', bondsData))
const offset = ref(0)
const quotes = useResource(async () => {
  const raw = await client.request(`/api/v1/bonds/quotes/?limit=50&offset=${offset.value}`)
  return { ...readEnvelope(raw, 'asset-read-v1', list(quoteRow)), pagination: pagination(record(raw).pagination) }
})
const flows = useResource(async () => readEnvelope(await client.request('/api/v1/bonds/cashflows/?limit=50&offset=0'), 'asset-read-v1', cashflowsData))
const risk = useResource(async () => readEnvelope(await client.request('/api/v1/risk/'), 'risk-goal-read-v1', bondRiskData))
const value = computed(() => page.value.value), data = computed(() => value.value?.data)
function binding(other: { run_id: string; strategy_version_id: string; data_generation: number } | null) {
  if (!other || !value.value) return ''
  try { sameRun(value.value, other); return '' } catch (cause) { return problem(cause) }
}
const quoteProblem = computed(() => binding(quotes.value.value)), flowProblem = computed(() => binding(flows.value.value)), riskProblem = computed(() => binding(risk.value.value))
const quoteValue = computed(() => quoteProblem.value ? null : quotes.value.value)
const riskValue = computed(() => riskProblem.value ? null : risk.value.value)
async function refresh() { await Promise.all([page.refresh(), quotes.refresh(), flows.refresh(), risk.refresh(), market.value?.refresh()]) }
useAutoRefresh(refresh, () => page.busy.value || quotes.busy.value || flows.busy.value || risk.busy.value || !!market.value?.busy)
function move(n: number) { offset.value += n * 50; void quotes.refresh() }
const parameters = [
  ['bond.duration.target', '久期目标'], ['bond.duration.lower', '久期下限'], ['bond.duration.upper', '久期上限'],
  ['bond.duration.lower_tolerance', '久期下容忍带'], ['bond.duration.upper_tolerance', '久期上容忍带'],
  ['bond.ytm.mode', 'YTM 模式'], ['bond.ytm.lower', 'YTM 下限'], ['bond.ytm.upper', 'YTM 上限'],
  ['bond.ytm.lower_tolerance', 'YTM 下容忍带'], ['bond.ytm.upper_tolerance', 'YTM 上容忍带'],
  ['bond.ytm.reference.minimum_sample_size', '市场参考最小样本数'], ['rebalance.interval_months', '再平衡间隔'], ['rebalance.months', '再平衡检查月份'],
] as const
</script>
<template><div class="read-page">
  <ManualControls ref="manual" module="bond" :transport="client" @saved="refresh" />
  <PublicBondData ref="market" :transport="client" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="value && data"><RunContext :context="value" />
    <section class="common-card"><h2>总览</h2><div class="metric-grid"><MetricValue label="债券市值" :metric="data.market_value" /><MetricValue label="持仓面额" :metric="data.face_amount" /><MetricValue label="总成本" :metric="data.total_cost" /></div>
      <div class="metric-grid"><MetricValue label="组合 YTM" :metric="data.portfolio_ytm" /><MetricValue label="修正久期" :metric="data.modified_duration" /><MetricValue label="DV01" :metric="data.dv01" /></div>
      <p class="read-note">{{ data.coverage.complete ? '服务端规则评估覆盖完整' : '服务端规则评估覆盖不足，不能把可计算子集视为全组合' }}。DV01 单位为人民币元 / 1bp；指标缺失不补造。</p>
    </section>
    <section class="common-card"><h2>持仓债券</h2><HoldingsTable :rows="data.holdings" bond @archive="manual?.archive($event)" /><p class="read-note">面额以人民币元记录。原单位换算信息仅在人工确认资料中核对，前端不假设计息惯例或到期收益率。</p></section>
    <section class="common-card"><h2>农行债市宝行情</h2><p>客户买入＝用户向农行买债；客户卖出＝用户把债卖给农行。</p><p class="read-note">价格为每百元面额的全价（含应计利息），两侧独立可用。公开报价不是成交记录；YTM 由系统按该侧价格和已接受合同计算，不冒充官方收益率。</p>
      <ResourceFeedback :busy="quotes.busy.value" :error="quotes.error.value || quoteProblem" :has-value="!!quoteValue" :received-at="quotes.receivedAt.value" @retry="quotes.refresh" />
      <template v-if="quoteValue"><p v-if="!quoteValue.data.length" class="read-empty">暂无已接受的公开报价；不据此推断停牌或全市场覆盖。</p>
        <div v-else class="table-scroll" tabindex="0" aria-label="债市宝公开报价"><table class="quotes-table"><thead><tr><th>代码 / 名称</th><th>债券类型</th><th>票面利率</th><th>到期日</th><th>剩余期限</th><th>客户买入价格</th><th>客户买入 YTM</th><th>客户卖出价格</th><th>客户卖出 YTM</th><th>报价日期 / 可用性</th></tr></thead><tbody>
          <tr v-for="row in quoteValue.data" :key="row.instrument_code"><th scope="row">{{ row.instrument_code }}<small>{{ row.name }}</small></th><td>{{ row.type }}</td><td>{{ row.coupon === null ? '未提供' : `${row.coupon} %` }}</td><td>{{ row.maturity ?? '未提供' }}<small v-if="row.maturity === null">{{ reason(row.maturity_reason) }}</small></td><td>{{ row.remaining_maturity ?? '未提供' }}</td>
            <td data-price-side="CLIENT_BUY">{{ amount(row.client_buy_price.value, row.client_buy_price.unit) }}<small v-if="row.client_buy_price.value === null">{{ reason(row.client_buy_price.not_evaluated_reason) }}</small></td>
            <td>{{ amount(row.client_buy_ytm.value, row.client_buy_ytm.unit) }}<small>系统计算</small><small v-if="row.client_buy_ytm.value === null">{{ reason(row.client_buy_ytm.reason) }}</small></td>
            <td data-price-side="CLIENT_SELL">{{ amount(row.client_sell_price.value, row.client_sell_price.unit) }}<small v-if="row.client_sell_price.value === null">{{ reason(row.client_sell_price.not_evaluated_reason) }}</small></td>
            <td>{{ amount(row.client_sell_ytm.value, row.client_sell_ytm.unit) }}<small>系统计算</small><small v-if="row.client_sell_ytm.value === null">{{ reason(row.client_sell_ytm.reason) }}</small></td>
            <td>买入 {{ row.client_buy_price.quote_date ?? '未提供' }} · {{ row.client_buy_price.availability === 'FALLBACK' ? '沿用原日报价' : row.client_buy_price.availability === 'MISSING' ? '缺失' : '当前已接受报价' }}<small>卖出 {{ row.client_sell_price.quote_date ?? '未提供' }} · {{ row.client_sell_price.availability === 'FALLBACK' ? '沿用原日报价' : row.client_sell_price.availability === 'MISSING' ? '缺失' : '当前已接受报价' }}</small>
              <small>字段状态未提供</small><small>客户买入方向：{{ row.client_buy_price.value === null || row.client_buy_price.availability === 'MISSING' ? '报价缺失' : row.client_buy_price.used_in_current_run && row.client_buy_price.valuation_input_binding === 'IN_CURRENT_RUN' ? '已用于当前估值' : '未用于当前估值' }}</small>
              <small>客户卖出方向：{{ row.client_sell_price.value === null || row.client_sell_price.availability === 'MISSING' ? '报价缺失' : row.client_sell_price.used_in_current_run && row.client_sell_price.valuation_input_binding === 'IN_CURRENT_RUN' ? '已用于当前估值' : '未用于当前估值' }}</small><small v-if="row.client_buy_price.fallback_reason || row.client_sell_price.fallback_reason">沿用原因 {{ row.client_buy_price.fallback_reason ?? row.client_sell_price.fallback_reason }}</small></td>
          </tr></tbody></table></div>
        <div class="read-actions"><button type="button" :disabled="quotes.busy.value || quoteValue.pagination.offset === 0" @click="move(-1)">上一页</button><span>第 {{ Math.floor(quoteValue.pagination.offset / 50) + 1 }} 页 · 共 {{ quoteValue.pagination.count }} 券</span><button type="button" :disabled="quotes.busy.value || quoteValue.pagination.offset + quoteValue.pagination.limit >= quoteValue.pagination.count" @click="move(1)">下一页</button></div>
      </template>
    </section>
    <section class="common-card"><h2>期限结构</h2><p>{{ reason(data.maturity_structure.reason) }}。</p><h3>久期贡献</h3><p>{{ reason(data.duration_contribution.reason) }}。</p><h3>DV01 贡献</h3><p>{{ reason(data.dv01_contribution.reason) }}。</p><p class="read-note">上述指标均无法可靠评估，未使用新合同或当前报价补算既有估值批次。</p></section>
    <section class="common-card"><h2>现金流</h2><p class="read-note">未来合同票息和本金计划不代表已收款，也不是投资现金余额。</p>
      <ResourceFeedback :busy="flows.busy.value" :error="flows.error.value || flowProblem" :has-value="!!flows.value.value && !flowProblem" :received-at="flows.receivedAt.value" @retry="flows.refresh" />
      <p v-if="flows.value.value && !flowProblem">无法可靠评估：{{ reason(flows.value.value.data.reason) }}；{{ flows.value.value.data.contract_revisions.length }} 份当前批次合同引用。</p>
      <div class="table-scroll" tabindex="0" aria-label="未来合同现金流"><table><thead><tr><th>日期</th><th>债券</th><th>票息（元）</th><th>本金（元）</th></tr></thead><tbody><tr><td colspan="4">服务端未发布可评估的现金流明细，金额未知。</td></tr></tbody></table></div>
    </section>
    <section class="common-card"><h2>风险分析</h2><ResourceFeedback :busy="risk.busy.value" :error="risk.error.value || riskProblem" :has-value="!!riskValue" :received-at="risk.receivedAt.value" @retry="risk.refresh" />
      <template v-if="riskValue"><RiskSummary :summary="riskValue.data" :date="riskValue.valuation_date" /><p class="read-note">总体状态为服务端完整投资组合结果，以下单独列出债券相关事项。</p>
        <FindingsTable :rows="riskValue.data.known_findings.filter(row => row.definition.module.startsWith('BOND') || row.definition.scope.includes('bond'))" title="债券已知风险" />
        <FindingsTable :rows="riskValue.data.unknown_rules.filter(row => row.definition.module.startsWith('BOND') || row.definition.scope.includes('bond'))" title="债券未知规则" /></template>
      <p>流动性：{{ reason(data.liquidity_status.reason) }}</p>
    </section>
    <section class="common-card"><h2>再平衡检查</h2><p>仅为人工检查评估。资金顺序：{{ data.rebalance_assessment.funding_order.map(label).join(' → ') }}。</p>
      <div class="table-scroll" tabindex="0" aria-label="债券与再平衡策略"><table><thead><tr><th>参数</th><th>生效策略值</th></tr></thead><tbody><tr v-for="[key, name] in parameters" :key="key"><th scope="row">{{ name }}</th><td>{{ data.target_parameters[key] ? explain(data.target_parameters[key]!.value, data.target_parameters[key]!.unit) : '未提供' }}</td></tr></tbody></table></div>
      <p v-for="row in data.rebalance_assessment.deviations.filter(row => row.scope === 'bond')" :key="row.scope">债券偏离 {{ amount(row.deviation, 'fraction') }} · {{ reason(row.reason) }}</p>
      <p class="read-note">风险约束优先于收益目标，不生成自动调仓或买卖指令。</p>
    </section>
  </template>
</div></template>
