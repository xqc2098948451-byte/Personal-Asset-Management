<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import ManualControls from '../features/read/ManualControls.vue'
import { bondsData, cashflowsData } from '../features/bonds/contracts'
import { bondTypes, bondTypeName, filterQuotes, readQuotes } from '../features/bonds/quotes'
import { readEnvelope, sameRun } from '../features/read/contracts'
import { amount, reason } from '../features/read/format'
import { problem, useResource } from '../features/read/resource'
import type { ReadTransport } from '../features/read/resource'
const props = defineProps<{ transport?: ReadTransport }>(), client = props.transport ?? api
const manual = ref<InstanceType<typeof ManualControls>>()
const page = useResource(async () => readEnvelope(await client.request('/api/v1/bonds/'), 'asset-read-v1', bondsData))
const offset = ref(0), selectedType = ref('ALL'), selectedTerm = ref('ALL'), selectedSort = ref('CODE'), pageSize = 10
const quotes = useResource(() => readQuotes(client))
const flows = useResource(async () => readEnvelope(await client.request('/api/v1/bonds/cashflows/?limit=50&offset=0'), 'asset-read-v1', cashflowsData))
const value = computed(() => page.value.value), data = computed(() => value.value?.data)
function binding(other: { run_id: string; strategy_version_id: string; data_generation: number } | null) {
  if (!other || !value.value) return ''
  try { sameRun(value.value, other); return '' } catch (cause) { return problem(cause) }
}
const quoteProblem = computed(() => binding(quotes.value.value)), flowProblem = computed(() => binding(flows.value.value))
const quoteValue = computed(() => quoteProblem.value ? null : quotes.value.value)
const filteredQuotes = computed(() => filterQuotes(quoteValue.value?.data ?? [], selectedType.value, selectedTerm.value, selectedSort.value))
const visibleQuotes = computed(() => filteredQuotes.value.slice(offset.value, offset.value + pageSize))
const cashflowDates = computed(() => {
  const entries = [...(flows.value.value?.data.cashflows ?? [])]
    .sort((a, b) => a.date.localeCompare(b.date) || a.instrument_code.localeCompare(b.instrument_code))
  const dates: { date: string; rows: typeof entries }[] = []
  for (const entry of entries) {
    const current = dates.at(-1)
    if (current?.date === entry.date) current.rows.push(entry)
    else dates.push({ date: entry.date, rows: [entry] })
  }
  return dates
})
watch([selectedType, selectedTerm, selectedSort], () => { offset.value = 0 })
watch(filteredQuotes, rows => { if (quoteValue.value && offset.value >= rows.length) offset.value = 0 })
async function refresh() { await Promise.all([page.refresh(), quotes.refresh(), flows.refresh()]) }
useAutoRefresh(refresh, () => page.busy.value || quotes.busy.value || flows.busy.value)
function move(n: number) { offset.value += n * pageSize }
</script>
<template><div class="read-page">
  <ManualControls ref="manual" contextual module="bond" :transport="client" @saved="refresh" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="value && data">
    <section class="common-card"><h2>总览</h2><div class="metric-grid"><MetricValue compact label="债券市值" :metric="data.market_value" /><MetricValue compact label="持仓面额" :metric="data.face_amount" /><MetricValue compact label="总成本" :metric="data.total_cost" /></div>
      <div class="metric-grid"><MetricValue compact label="组合 YTM" :metric="data.portfolio_ytm" /><MetricValue compact label="修正久期" :metric="data.modified_duration" /><MetricValue compact label="DV01" :metric="data.dv01" /></div>
      <p class="read-note">{{ data.coverage.complete ? '服务端规则评估覆盖完整' : '服务端规则评估覆盖不足，不能把可计算子集视为全组合' }}。DV01 单位为人民币元 / 1bp；指标缺失不补造。</p>
    </section>
    <section class="common-card"><div class="read-card-heading"><h2>持仓债券</h2><button type="button" @click="manual?.addHolding()">添加</button></div>
      <HoldingsTable compact editable hide-archive :rows="data.holdings" bond @edit="manual?.editHolding($event)" />
      <p class="read-note">面额以人民币元记录。原单位换算信息仅在人工确认资料中核对，前端不假设计息惯例或到期收益率。</p></section>
    <section class="common-card"><h2>农行债市宝行情</h2><p>客户买入＝用户向农行买债；客户卖出＝用户把债卖给农行。</p><p class="read-note">价格为每百元面额的全价（含应计利息），两侧独立可用。公开报价不是成交记录；YTM 由系统按该侧价格和已接受合同计算，不冒充官方收益率。</p>
      <ResourceFeedback :busy="quotes.busy.value" :error="quotes.error.value || quoteProblem" :has-value="!!quoteValue" :received-at="quotes.receivedAt.value" @retry="quotes.refresh" />
      <template v-if="quoteValue">
        <div class="read-actions quote-filters" role="group" aria-label="债券报价筛选">
          <label>债券类型 <select v-model="selectedType" aria-label="债券报价类型"><option value="ALL">全部类型</option><option v-for="item in bondTypes" :key="item.value" :value="item.value">{{ item.name }}</option></select></label>
          <label>剩余期限 <select v-model="selectedTerm" aria-label="债券剩余期限"><option value="ALL">全部期限</option><option value="UP_TO_ONE">1年及以内</option><option value="ONE_TO_THREE">1年以上至3年</option><option value="THREE_TO_FIVE">3年以上至5年</option><option value="FIVE_TO_TEN">5年以上至10年</option><option value="OVER_TEN">10年以上</option><option value="UNKNOWN">期限未提供 / 未识别</option></select></label>
          <label>YTM排序 <select v-model="selectedSort" aria-label="债券YTM排序"><option value="CODE">按代码</option><option value="BUY_DESC">客户买入YTM从高到低</option><option value="BUY_ASC">客户买入YTM从低到高</option><option value="SELL_DESC">客户卖出YTM从高到低</option><option value="SELL_ASC">客户卖出YTM从低到高</option></select></label>
          <span role="status">{{ filteredQuotes.length }} / {{ quoteValue.data.length }} 只</span>
        </div>
        <p class="read-note">YTM、久期和 DV01 为按合同日期的系统测算，未计入兑付日顺延及特殊选择权。久期和每百元面额 DV01 按客户卖出价格计算。资料不足时保留空值及原因。</p>
        <p v-if="!quoteValue.data.length" class="read-empty">暂无已接受的公开报价；不据此推断停牌或全市场覆盖。</p>
        <p v-else-if="!filteredQuotes.length" class="read-empty">当前筛选条件下暂无债券报价。</p>
        <div v-else class="table-scroll" tabindex="0" aria-label="债市宝公开报价"><table class="quotes-table"><thead><tr><th>代码 / 名称</th><th>债券类型</th><th>票面利率</th><th>到期日</th><th>剩余期限</th><th>客户买入价格</th><th>客户买入 YTM</th><th>客户卖出价格</th><th>客户卖出 YTM</th><th>修正久期（年）</th><th>DV01（元 / 百元面额 / 1bp）</th><th>报价可用性</th></tr></thead><tbody>
          <tr v-for="row in visibleQuotes" :key="row.instrument_code"><th scope="row">{{ row.instrument_code }}<small>{{ row.name }}</small></th><td>{{ bondTypeName(row.type) }}</td><td>{{ row.coupon === null ? '未提供' : `${row.coupon} %` }}</td><td>{{ row.maturity ?? '未提供' }}<small v-if="row.maturity === null">{{ reason(row.maturity_reason) }}</small></td><td>{{ row.remaining_maturity === null ? '未提供' : /^\d+(?:\.\d+)?$/.test(row.remaining_maturity) ? amount(row.remaining_maturity, 'years', 2) : row.remaining_maturity }}</td>
            <td data-price-side="CLIENT_BUY">{{ amount(row.client_buy_price.value, row.client_buy_price.unit) }}<small v-if="row.client_buy_price.value === null">{{ reason(row.client_buy_price.not_evaluated_reason) }}</small></td>
            <td>{{ amount(row.client_buy_ytm.value, row.client_buy_ytm.unit, 2) }}<small>系统计算</small><small v-if="row.client_buy_ytm.value === null">{{ reason(row.client_buy_ytm.reason) }}</small></td>
            <td data-price-side="CLIENT_SELL">{{ amount(row.client_sell_price.value, row.client_sell_price.unit) }}<small v-if="row.client_sell_price.value === null">{{ reason(row.client_sell_price.not_evaluated_reason) }}</small></td>
            <td>{{ amount(row.client_sell_ytm.value, row.client_sell_ytm.unit, 2) }}<small>系统计算</small><small v-if="row.client_sell_ytm.value === null">{{ reason(row.client_sell_ytm.reason) }}</small></td>
            <td>{{ amount(row.client_sell_ytm.modified_duration, 'years', 2) }}</td><td>{{ amount(row.client_sell_ytm.dv01_per_100, 'CNY_PER_1BP', 2) }}</td>
            <td>买入 {{ row.client_buy_price.availability === 'FALLBACK' ? '沿用原日报价' : row.client_buy_price.availability === 'MISSING' ? '缺失' : '已接受报价' }}<small>卖出 {{ row.client_sell_price.availability === 'FALLBACK' ? '沿用原日报价' : row.client_sell_price.availability === 'MISSING' ? '缺失' : '已接受报价' }}</small>
              <small>客户买入方向：{{ row.client_buy_price.value === null || row.client_buy_price.availability === 'MISSING' ? '报价缺失' : row.client_buy_price.used_in_current_run && row.client_buy_price.valuation_input_binding === 'IN_CURRENT_RUN' ? '已用于当前估值' : '未用于当前估值' }}</small>
              <small>客户卖出方向：{{ row.client_sell_price.value === null || row.client_sell_price.availability === 'MISSING' ? '报价缺失' : row.client_sell_price.used_in_current_run && row.client_sell_price.valuation_input_binding === 'IN_CURRENT_RUN' ? '已用于当前估值' : '未用于当前估值' }}</small><small v-if="row.client_buy_price.fallback_reason || row.client_sell_price.fallback_reason">沿用原因 {{ row.client_buy_price.fallback_reason ?? row.client_sell_price.fallback_reason }}</small></td>
          </tr></tbody></table></div>
        <div v-if="filteredQuotes.length" class="read-actions" aria-label="债券报价分页"><button type="button" :disabled="offset === 0" @click="move(-1)">上一页</button><span>第 {{ Math.floor(offset / pageSize) + 1 }} 页 · 共 {{ filteredQuotes.length }} 券</span><button type="button" :disabled="offset + pageSize >= filteredQuotes.length" @click="move(1)">下一页</button></div>
      </template>
    </section>
    <section class="common-card"><h2>期限结构</h2><p>流动性：{{ reason(data.liquidity_status.reason) }}</p><p>{{ reason(data.maturity_structure.reason) }}。</p><h3>久期贡献</h3><p>{{ reason(data.duration_contribution.reason) }}。</p><h3>DV01 贡献</h3><p>{{ reason(data.dv01_contribution.reason) }}。</p><p class="read-note">上述指标均无法可靠评估，未使用新合同或当前报价补算既有估值批次。</p></section>
    <section class="common-card"><h2>现金流</h2><p class="read-note">未来合同票息和本金计划不代表已收款，也不是投资现金余额。</p>
      <ResourceFeedback :busy="flows.busy.value" :error="flows.error.value || flowProblem" :has-value="!!flows.value.value && !flowProblem" :received-at="flows.receivedAt.value" @retry="flows.refresh" />
      <p v-if="flows.value.value && !flowProblem">{{ reason(flows.value.value.data.reason) }}。日期按合同约定展示，实际到账可能顺延；仅展示当前估值批次已捕获的持仓。</p>
      <ol v-if="cashflowDates.length" class="cashflow-timeline" aria-label="未来合同现金流时间轴">
        <li v-for="group in cashflowDates" :key="group.date">
          <time :datetime="group.date">{{ group.date }}</time>
          <ul class="cashflow-events">
            <li v-for="(row, index) in group.rows" :key="`${row.instrument_code}-${index}`">
              <span>债券 {{ row.instrument_code }}</span>
              <span>计划票息及本金 <strong>{{ amount(row.amount.value, 'CNY', 2) }}</strong></span>
            </li>
          </ul>
        </li>
      </ol>
      <p v-else class="read-empty">当前批次没有可展示的未来现金流，金额未知。</p>
    </section>
  </template>
</div></template>
<style scoped>
.quote-filters { flex-wrap: nowrap; overflow-x: auto; }
.quote-filters > * { flex-shrink: 0; }
.cashflow-timeline { position: relative; list-style: none; margin: 20px 0 0; padding: 0 0 0 36px; }
.cashflow-timeline::before { content: ''; position: absolute; top: 7px; bottom: 7px; left: 6px; width: 2px; background: var(--pam-border); }
.cashflow-timeline > li { position: relative; padding: 0 0 22px; }
.cashflow-timeline > li:last-child { padding-bottom: 0; }
.cashflow-timeline > li::before { content: ''; position: absolute; top: 4px; left: -36px; width: 10px; height: 10px; border: 2px solid var(--pam-accent); border-radius: 50%; background: var(--pam-surface); }
.cashflow-timeline time { color: var(--pam-ink); font-size: 14px; font-weight: 650; font-variant-numeric: tabular-nums; }
.cashflow-events { list-style: none; margin: 10px 0 0; padding: 0; border: 1px solid var(--pam-border); border-radius: var(--pam-radius); }
.cashflow-events li { display: flex; justify-content: space-between; gap: 12px; padding: 12px 14px; }
.cashflow-events li + li { border-top: 1px solid var(--pam-border); }
.cashflow-events strong { color: var(--pam-ink); font-variant-numeric: tabular-nums; white-space: nowrap; }
@media (max-width: 600px) { .cashflow-events li { flex-wrap: wrap; } }
</style>
