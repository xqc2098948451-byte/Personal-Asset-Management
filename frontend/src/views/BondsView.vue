<script setup lang="ts">
import BondPortfolioTrial from '../features/bonds/BondPortfolioTrial.vue'
import { computed, ref, watch } from 'vue'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { api } from '../api/client'
import MetricValue from '../components/MetricValue.vue'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
import HoldingsTable from '../features/read/HoldingsTable.vue'
import ManualControls from '../features/read/ManualControls.vue'
import InvestmentSettlementForm from '../features/finance/InvestmentSettlementForm.vue'
import { bondsData, cashflowsData } from '../features/bonds/contracts'
import { bondTypes, bondTypeName, filterQuotes, readQuotes } from '../features/bonds/quotes'
import { readEnvelope, sameRun } from '../features/read/contracts'
import { amount, fixedDecimal, reason } from '../features/read/format'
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
  <BondPortfolioTrial :transport="client" />
  <InvestmentSettlementForm module="bond" :transport="client" @saved="refresh" />
  <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!value" :received-at="page.receivedAt.value" @retry="page.refresh" />
  <template v-if="value && data">
    <section class="common-card"><h2>总览</h2><div class="metric-grid"><MetricValue compact label="债券市值" :metric="data.market_value" /><MetricValue compact label="持仓面额" :metric="data.face_amount" /><MetricValue compact label="总成本" :metric="data.total_cost" /></div>
      <div class="metric-grid"><MetricValue compact label="成本持有到期年化收益率" :metric="data.cost_xirr" /><MetricValue compact label="当前市场组合 YTM" :metric="data.portfolio_ytm" /><MetricValue compact label="修正久期" :metric="data.modified_duration" /><MetricValue compact label="DV01" :metric="data.dv01" /></div>
      <div class="metric-grid">
        <div data-reference="weighted-benchmark" :data-reference-reason="data.weighted_benchmark.data_status_reason ?? data.weighted_benchmark.not_evaluated_reason">
          <MetricValue compact label="加权基准 YTM" :metric="data.weighted_benchmark" />
          <p class="read-note">{{ data.weighted_benchmark.as_of_date ? `业务日期 ${data.weighted_benchmark.as_of_date}` : '业务日期未提供' }}<span v-if="data.weighted_benchmark.value !== null && data.weighted_benchmark.data_status_reason"> · {{ reason(data.weighted_benchmark.data_status_reason) }}</span></p>
        </div>
        <div data-reference="duration-target" :data-reference-reason="data.duration_target.not_evaluated_reason">
          <MetricValue compact label="目标久期" :metric="data.duration_target" />
          <p class="read-note">按已配置久期上下限取中点。</p>
        </div>
      </div>
      <p class="read-note">{{ data.coverage.complete ? '服务端规则评估覆盖完整' : '服务端规则评估覆盖不足，不能把可计算子集视为全组合' }}。DV01 单位为人民币元 / 1bp；指标缺失不补造。</p>
    </section>
    <section class="common-card"><div class="read-card-heading"><h2>持仓债券</h2><button type="button" @click="manual?.addHolding()">添加</button></div>
      <HoldingsTable compact editable hide-archive :rows="data.holdings" bond @edit="manual?.editHolding($event)" />
      <p class="read-note">面额以人民币元记录。原单位换算信息仅在人工确认资料中核对，前端不假设计息惯例或到期收益率。</p></section>
    <section class="common-card"><h2>农行债市宝行情</h2><p>客户买入表示用户向农行购买债券。</p><p class="read-note">价格为每百元面额的全价（含应计利息）。公开报价不是成交记录；买入 YTM 由系统按买入价格和已接受合同计算。</p>
      <ResourceFeedback :busy="quotes.busy.value" :error="quotes.error.value || quoteProblem" :has-value="!!quoteValue" :received-at="quotes.receivedAt.value" @retry="quotes.refresh" />
      <template v-if="quoteValue">
        <div class="read-actions quote-filters" role="group" aria-label="债券报价筛选">
          <label>债券类型 <select v-model="selectedType" aria-label="债券报价类型"><option value="ALL">全部类型</option><option v-for="item in bondTypes" :key="item.value" :value="item.value">{{ item.name }}</option></select></label>
          <label>剩余期限 <select v-model="selectedTerm" aria-label="债券剩余期限"><option value="ALL">全部期限</option><option value="UP_TO_ONE">1年及以内</option><option value="ONE_TO_THREE">1年以上至3年</option><option value="THREE_TO_FIVE">3年以上至5年</option><option value="FIVE_TO_TEN">5年以上至10年</option><option value="OVER_TEN">10年以上</option><option value="UNKNOWN">期限未提供 / 未识别</option></select></label>
          <span role="status">{{ filteredQuotes.length }} / {{ quoteValue.data.length }} 只</span>
        </div>
        <p class="read-note">行情中的 YTM、修正久期和每百元面额 DV01 均按客户买入价格计算；持仓估值仍按客户卖出价格计算。指标为按合同日期的系统测算，未计入兑付日顺延及特殊选择权，资料不足时保留空值及原因。</p>
        <p v-if="!quoteValue.data.length" class="read-empty">暂无已接受的公开报价；不据此推断停牌或全市场覆盖。</p>
        <p v-else-if="!filteredQuotes.length" class="read-empty">当前筛选条件下暂无债券报价。</p>
        <div v-else class="table-scroll" tabindex="0" aria-label="债市宝公开报价"><table class="quotes-table">
          <colgroup><col class="quote-name-col"><col class="quote-type-col"><col class="quote-coupon-col"><col class="quote-term-col"><col class="quote-price-col"><col span="3" class="quote-metric-col"></colgroup>
          <thead><tr><th>代码 / 名称</th><th>债券类型</th><th>票面利率</th><th>剩余期限</th><th class="quote-metric-column" aria-label="客户买入价格（元 / 百元面额）">客户买入价格<small>元 / 百元面额</small></th>
            <th class="quote-metric-column" :aria-sort="selectedSort === 'BUY_ASC' ? 'ascending' : selectedSort === 'BUY_DESC' ? 'descending' : 'none'">
              <button type="button" class="quote-sort-header" :aria-label="`按客户买入 YTM${selectedSort === 'BUY_ASC' ? '降序' : '升序'}排序`" @click="selectedSort = selectedSort === 'BUY_ASC' ? 'BUY_DESC' : 'BUY_ASC'">
                <span class="quote-sort-label">客户买入 YTM<span class="quote-sort-icon" aria-hidden="true">{{ selectedSort === 'BUY_ASC' ? '↑' : selectedSort === 'BUY_DESC' ? '↓' : '↕' }}</span></span><small>%</small>
              </button>
            </th>
            <th class="quote-metric-column" aria-label="修正久期（年）">修正久期<small>年</small></th>
            <th class="quote-metric-column" :aria-sort="selectedSort === 'DV01_ASC' ? 'ascending' : selectedSort === 'DV01_DESC' ? 'descending' : 'none'">
              <button type="button" class="quote-sort-header" :aria-label="`按 DV01 ${selectedSort === 'DV01_ASC' ? '降序' : '升序'}排序`" @click="selectedSort = selectedSort === 'DV01_ASC' ? 'DV01_DESC' : 'DV01_ASC'">
                <span class="quote-sort-label">DV01<span class="quote-sort-icon" aria-hidden="true">{{ selectedSort === 'DV01_ASC' ? '↑' : selectedSort === 'DV01_DESC' ? '↓' : '↕' }}</span></span><small>元 / 百元面额 / 1bp</small>
              </button>
            </th>
          </tr></thead><tbody>
          <tr v-for="row in visibleQuotes" :key="row.instrument_code"><th scope="row">{{ row.instrument_code }}<small>{{ row.name }}</small></th><td>{{ bondTypeName(row.type) }}</td><td>{{ row.coupon === null ? '未提供' : `${row.coupon} %` }}</td><td>{{ row.remaining_maturity === null ? '未提供' : /^\d+(?:\.\d+)?$/.test(row.remaining_maturity) ? amount(row.remaining_maturity, 'years', 2) : row.remaining_maturity }}</td>
            <td class="quote-metric-column" data-price-side="CLIENT_BUY">{{ row.client_buy_price.value === null ? '未提供' : fixedDecimal(row.client_buy_price.value, 2) }}<small v-if="row.client_buy_price.value === null">{{ reason(row.client_buy_price.not_evaluated_reason) }}</small></td>
            <td class="quote-metric-column">{{ amount(row.client_buy_ytm.value, row.client_buy_ytm.unit, 2) }}<small v-if="row.client_buy_ytm.value === null">{{ reason(row.client_buy_ytm.reason) }}</small></td>
            <td class="quote-metric-column">{{ amount(row.client_buy_ytm.modified_duration, 'years', 2) }}</td><td class="quote-metric-column">{{ amount(row.client_buy_ytm.dv01_per_100, 'CNY_PER_1BP', 2) }}</td>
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
.read-page .quotes-table { min-width: 1280px; table-layout: fixed; width: 100%; }
.quote-name-col { width: 15%; }
.quote-type-col { width: 12%; }
.quote-coupon-col { width: 8%; }
.quote-term-col { width: 10%; }
.quote-price-col, .quote-metric-col { width: 13.75%; }
.quotes-table tbody td { vertical-align: middle; }
.quotes-table .quote-metric-column { text-align: center; vertical-align: middle; }
.quotes-table thead .quote-metric-column { padding-top: 14px; padding-bottom: 14px; }
.quotes-table thead small { font-weight: 400; line-height: 1.4; }
.quote-sort-header { display: inline-flex; flex-direction: column; align-items: center; width: 100%; padding: 0; border: 0; background: transparent; color: inherit; font: inherit; cursor: pointer; }
.quote-sort-label { position: relative; }
.quote-sort-icon { position: absolute; left: calc(100% + 6px); color: var(--pam-muted); }
.quotes-table th[aria-sort="ascending"] .quote-sort-icon, .quotes-table th[aria-sort="descending"] .quote-sort-icon { color: var(--pam-accent); }
.quote-sort-header:focus:not(:focus-visible) { outline: none; box-shadow: none; }
.quote-sort-header:focus-visible { outline: 2px solid var(--pam-accent); outline-offset: 5px; border-radius: 2px; }
.quote-sort-header:hover { color: var(--pam-accent); }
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
