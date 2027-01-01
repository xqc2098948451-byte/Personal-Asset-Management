<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import BondFilterRow from './BondFilterRow.vue'
import QuoteDiagnostic from './QuoteDiagnostic.vue'
import { bondBankFilters, bondTypeFilters, bondTypeName, filterQuotes, type useBondQuotes } from './quotes'
import { amount, fixedDecimal, reason, percent } from '../read/format'
import type { ReadTransport } from '../read/resource'
const props=defineProps<{transport:ReadTransport; quotes: ReturnType<typeof useBondQuotes>}>()
const bank = defineModel<string>('bank', { required: true })
const offset=ref(0), selectedType=ref('ALL'), selectedTerm=ref('ALL'), selectedSort=ref('CODE'), pageSize=10
const termOptions = [{ value: 'ALL', name: '全部期限' }, { value: 'UP_TO_ONE', name: '1年及以内' },
  { value: 'ONE_TO_THREE', name: '1年以上至3年' }, { value: 'THREE_TO_FIVE', name: '3年以上至5年' },
  { value: 'FIVE_TO_SEVEN', name: '5年以上至7年' }, { value: 'SEVEN_TO_TEN', name: '7年以上至10年' },
  { value: 'OVER_TEN', name: '10年以上' }, { value: 'UNKNOWN', name: '期限未提供 / 未识别' }]
const quoteValue=computed(()=>props.quotes.value.value)
const filteredQuotes=computed(()=>filterQuotes(quoteValue.value?.data??[],selectedType.value,selectedTerm.value,selectedSort.value))
const visibleQuotes=computed(()=>filteredQuotes.value.slice(offset.value,offset.value+pageSize))
// The quote API takes the row's name, coupon and remaining term from its buy
// side when present, or the sell side when it is the sole published side.
function rowDate(row: NonNullable<typeof quoteValue.value>['data'][number]) {
  return row.coverage.available_sides.includes('CLIENT_BUY') ? row.client_buy_price.quote_date : row.client_sell_price.quote_date
}
const pageDates = computed(() => [...new Set(visibleQuotes.value.map(rowDate))])
const quoteDates = computed(() => {
  const dates = pageDates.value.filter((day): day is string => day !== null).sort()
  if (!dates.length) return '未提供'
  const range = dates.length === 1 ? dates[0] : dates[0] + ' 至 ' + dates.at(-1)
  return pageDates.value.includes(null) ? range + ' · 部分日期未提供' : range
})
const quoteClock = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false,
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' })
function quoteTime(row: NonNullable<typeof quoteValue.value>['data'][number]) {
  const side = row.coverage.available_sides.includes('CLIENT_BUY') ? row.client_buy_price : row.client_sell_price
  const stamp = side.quote_timestamp ? Date.parse(side.quote_timestamp) : NaN
  return Number.isFinite(stamp) ? quoteClock.format(stamp) : side.quote_date ?? '未提供'
}
watch([bank,selectedType,selectedTerm,selectedSort],()=>{offset.value=0})
watch(filteredQuotes,rows=>{if(quoteValue.value&&offset.value>=rows.length)offset.value=0})
function move(n:number){offset.value+=n*pageSize}
</script>
<template>
    <section class="bento-card asset-card"><h2 class="visually-hidden">行情</h2>
      <div class="quote-header">
        <span class="quote-meta">本页报价业务日 {{ quoteDates }}</span>
        <p v-if="quoteValue" class="quote-count" role="status">{{ filteredQuotes.length }} / {{ quoteValue.data.length }} 条报价</p>
      </div>
      <ResourceFeedback :busy="quotes.busy.value" :error="quotes.error.value" :has-value="!!quoteValue" :received-at="quotes.receivedAt.value" @retry="quotes.refresh" />
      <div class="quote-filters" role="group" aria-label="债券报价筛选">
        <BondFilterRow v-model="bank" label="报价银行" :options="bondBankFilters" />
        <template v-if="quoteValue">
          <BondFilterRow v-model="selectedType" label="债券报价类型" :options="bondTypeFilters" />
          <BondFilterRow v-model="selectedTerm" label="债券剩余期限" :options="termOptions" />
        </template>
      </div>
      <template v-if="quoteValue">
        <p v-if="!quoteValue.data.length" class="read-empty">暂无已接受的公开报价；不据此推断停牌或全市场覆盖。</p>
        <p v-else-if="!filteredQuotes.length" class="read-empty">当前筛选条件下暂无债券报价。</p>
        <div v-else class="table-scroll" tabindex="0" aria-label="债券公开报价"><table class="quotes-table blotter-tbl">
          <colgroup><col class="quote-name-col"><col><col class="quote-type-col"><col><col><col><col span="3"><col class="quote-time-col"></colgroup>
          <thead><tr><th aria-label="名称 / 代码" :aria-sort="selectedSort === 'CODE' ? 'ascending' : 'none'">
              <span class="quote-name-heading">名称 / 代码</span>
              <button type="button" class="quote-sort-header quote-code-sort" aria-label="按债券代码排序" @click="selectedSort = 'CODE'">
                <span class="quote-sort-label">名称 / 代码<span class="quote-sort-icon" aria-hidden="true">{{ selectedSort === 'CODE' ? '↑' : '↕' }}</span></span>
              </button>
            </th><th>银行</th><th>债券类型</th><th>票面利率</th><th>剩余期限</th><th class="quote-metric-column" aria-label="买入全价（元 / 百元面额）">买入全价<small>元 / 百元</small></th>
            <th class="quote-metric-column" :aria-sort="selectedSort === 'BUY_ASC' ? 'ascending' : selectedSort === 'BUY_DESC' ? 'descending' : 'none'">
              <button type="button" class="quote-sort-header" :aria-label="`按客户买入 YTM${selectedSort === 'BUY_ASC' ? '降序' : '升序'}排序`" @click="selectedSort = selectedSort === 'BUY_ASC' ? 'BUY_DESC' : 'BUY_ASC'">
                <span class="quote-sort-label">客户买入 YTM<span class="quote-sort-icon" aria-hidden="true">{{ selectedSort === 'BUY_ASC' ? '↑' : selectedSort === 'BUY_DESC' ? '↓' : '↕' }}</span></span><small>%</small>
              </button>
            </th>
            <th class="quote-metric-column" aria-label="修正久期（年）">修正久期<small>年</small></th>
            <th class="quote-metric-column" :aria-sort="selectedSort === 'DV01_ASC' ? 'ascending' : selectedSort === 'DV01_DESC' ? 'descending' : 'none'">
              <button type="button" class="quote-sort-header" :aria-label="`按 DV01 ${selectedSort === 'DV01_ASC' ? '降序' : '升序'}排序`" @click="selectedSort = selectedSort === 'DV01_ASC' ? 'DV01_DESC' : 'DV01_ASC'">
                <span class="quote-sort-label">DV01<span class="quote-sort-icon" aria-hidden="true">{{ selectedSort === 'DV01_ASC' ? '↑' : selectedSort === 'DV01_DESC' ? '↓' : '↕' }}</span></span><small>元 / 百元面额 / bp</small>
              </button>
            </th><th>报价时间<small>北京时间</small></th>
          </tr></thead><tbody>
          <tr v-for="row in visibleQuotes" :key="`${row.instrument_code}:${row.bank_code}`"><th scope="row">{{ row.name || row.instrument_code }}<small>{{ row.instrument_code }}</small><small v-if="pageDates.length > 1">报价业务日 {{ rowDate(row) ?? '未提供' }}</small></th><td>{{ row.bank_name }}</td><td>{{ bondTypeName(row.type) }}</td><td>{{ row.coupon === null ? '未提供' : `${row.coupon} %` }}</td><td>{{ row.remaining_maturity === null ? '未提供' : /^\d+(?:\.\d+)?$/.test(row.remaining_maturity) ? amount(row.remaining_maturity, 'years', 2) : row.remaining_maturity }}</td>
            <td class="quote-metric-column" data-price-side="CLIENT_BUY">{{ row.client_buy_price.value === null ? '未提供' : fixedDecimal(row.client_buy_price.value, 2) }}<small v-if="row.client_buy_price.value === null">{{ reason(row.client_buy_price.not_evaluated_reason) }}</small></td>
            <td class="quote-metric-column">{{ row.client_buy_ytm.value === null ? '—' : percent(row.client_buy_ytm.value, 2) }}<small v-if="row.client_buy_ytm.value === null">{{ reason(row.client_buy_ytm.reason) }}</small></td>
            <td class="quote-metric-column">{{ row.client_buy_ytm.modified_duration === null ? '—' : fixedDecimal(row.client_buy_ytm.modified_duration, 2) }}</td><td class="quote-metric-column">{{ row.client_buy_ytm.dv01_per_100 === null ? '—' : fixedDecimal(row.client_buy_ytm.dv01_per_100, 2) }}</td>
            <td>{{ quoteTime(row) }}</td>
          </tr></tbody></table></div>
        <div v-if="filteredQuotes.length" class="read-actions" aria-label="债券报价分页"><button type="button" :disabled="offset === 0" @click="move(-1)">上一页</button><span>第 {{ Math.floor(offset / pageSize) + 1 }} 页 · 共 {{ filteredQuotes.length }} 条报价</span><button type="button" :disabled="offset + pageSize >= filteredQuotes.length" @click="move(1)">下一页</button></div>
      </template>
        <p class="read-note">独立市场参考，持仓按原估值批次展示。价格为每百元面额全价；YTM、久期及 DV01 均为买入侧测算。DV01 单位：元 / 百元面额 / bp。</p>
      <details class="quote-source"><summary>农行报价采集诊断</summary><QuoteDiagnostic :transport="props.transport" /></details>
    </section>
</template>
<style scoped>
.quote-header { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; margin-bottom: 12px; }
.quote-header :is(.quote-meta, .quote-count) {
  margin: 0;
  padding: 4px 10px;
  border-radius: var(--pam-pill-radius);
  background: var(--pam-segment-track);
  color: var(--pam-text);
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.quote-header .quote-count { background: var(--pam-accent-soft); color: var(--pam-link); }
.quote-filters {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 7px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--pam-border-soft);
}
.quote-filters :deep(.bond-filter-row) { margin: 0; }
.quote-filters :deep(.bond-filter-row > button) {
  min-height: 32px;
  border: 0;
  border-radius: var(--pam-pill-radius);
  background: var(--pam-segment-track);
  color: var(--pam-text);
}
.quote-filters :deep(.bond-filter-row > button:hover:not([aria-pressed=true])) { background: var(--pam-inset); }
.quote-filters :deep(.bond-filter-row > button[aria-pressed=true]) {
  background: var(--pam-accent-soft);
  color: var(--pam-link);
  font-weight: 650;
}
.read-page .quotes-table{min-width:940px;width:100%;table-layout:fixed}
@container (min-width: 981px) {
  .quotes-table tbody td:is(:nth-child(2), :nth-child(3), :last-child) {
    white-space: nowrap;
    padding-inline: 4px;
    font-size: 12px;
  }
}
.quote-name-col{width:14%}.quote-type-col{width:12%}.quote-time-col{width:13%}
.quotes-table th,.quotes-table td{padding:10px 9px;overflow-wrap:anywhere;vertical-align:middle}
.quotes-table .quote-metric-column{text-align:center;font-variant-numeric:tabular-nums}
.quotes-table thead th { border-top: 0; border-bottom-color: var(--pam-border-soft); }
.quotes-table thead small{display:block;font-size:12px;font-weight:400;color:var(--pam-muted);margin-top:5px}
.quote-sort-header{display:flex;flex-direction:column;align-items:center;width:100%;border:0;padding:0;background:none;color:inherit;font:inherit;cursor:pointer}
.quote-sort-label{display:inline-flex;align-items:center;gap:5px;white-space:nowrap}.quote-sort-icon{color:var(--pam-muted)}
.quote-sort-header:hover,.quotes-table th[aria-sort="ascending"] .quote-sort-icon,.quotes-table th[aria-sort="descending"] .quote-sort-icon{color:var(--pam-accent)}
.quote-sort-header:focus:not(:focus-visible){outline:none;box-shadow:none}
.quote-code-sort { display: none; }
@media (max-width: 650px) {
  .quote-sort-label { white-space: normal; }
  .quote-name-heading { display: none; }
  .quote-code-sort { display: flex; align-items: flex-start; }
}
</style>
