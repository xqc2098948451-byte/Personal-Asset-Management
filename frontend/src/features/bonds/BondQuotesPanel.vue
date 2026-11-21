<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import QuoteDiagnostic from './QuoteDiagnostic.vue'
import { bondTypes, bondTypeName, filterQuotes, type useBondQuotes } from './quotes'
import { amount, fixedDecimal, reason, percent } from '../read/format'
import type { ReadTransport } from '../read/resource'
const props=defineProps<{transport:ReadTransport; quotes: ReturnType<typeof useBondQuotes>}>()
const offset=ref(0), selectedType=ref('ALL'), selectedTerm=ref('ALL'), selectedSort=ref('CODE'), pageSize=10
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
watch([selectedType,selectedTerm,selectedSort],()=>{offset.value=0})
watch(filteredQuotes,rows=>{if(quoteValue.value&&offset.value>=rows.length)offset.value=0})
function move(n:number){offset.value+=n*pageSize}
</script>
<template>
    <section class="common-card"><h2 class="visually-hidden">行情</h2>
      <div class="quote-meta"><span>农业银行 · 债市宝</span><span>本页报价业务日 {{ quoteDates }}</span></div>
      <ResourceFeedback :busy="quotes.busy.value" :error="quotes.error.value" :has-value="!!quoteValue" :received-at="quotes.receivedAt.value" @retry="quotes.refresh" />
      <template v-if="quoteValue">
        <div class="read-actions quote-filters" role="group" aria-label="债券报价筛选">
          <label>债券类型 <select v-model="selectedType" aria-label="债券报价类型"><option value="ALL">全部类型</option><option v-for="item in bondTypes" :key="item.value" :value="item.value">{{ item.name }}</option></select></label>
          <label>剩余期限 <select v-model="selectedTerm" aria-label="债券剩余期限"><option value="ALL">全部期限</option><option value="UP_TO_ONE">1年及以内</option><option value="ONE_TO_THREE">1年以上至3年</option><option value="THREE_TO_FIVE">3年以上至5年</option><option value="FIVE_TO_SEVEN">5年以上至7年</option><option value="SEVEN_TO_TEN">7年以上至10年</option><option value="OVER_TEN">10年以上</option><option value="UNKNOWN">期限未提供 / 未识别</option></select></label>
          <label class="quote-mobile-sort">排序 <select v-model="selectedSort" aria-label="债券指标排序"><option value="CODE">按代码</option><option value="BUY_ASC">买入YTM升序</option><option value="BUY_DESC">买入YTM降序</option><option value="DV01_ASC">DV01升序</option><option value="DV01_DESC">DV01降序</option></select></label><span role="status">{{ filteredQuotes.length }} / {{ quoteValue.data.length }} 只</span>
        </div>

        <p v-if="!quoteValue.data.length" class="read-empty">暂无已接受的公开报价；不据此推断停牌或全市场覆盖。</p>
        <p v-else-if="!filteredQuotes.length" class="read-empty">当前筛选条件下暂无债券报价。</p>
        <div v-else class="table-scroll" tabindex="0" aria-label="债券公开报价"><table class="quotes-table">
          <colgroup><col class="quote-name-col"><col class="quote-type-col"><col class="quote-coupon-col"><col class="quote-term-col"><col class="quote-price-col"><col span="3" class="quote-metric-col"></colgroup>
          <thead><tr><th>名称 / 代码</th><th>债券类型</th><th>票面利率</th><th>剩余期限</th><th class="quote-metric-column" aria-label="客户买入价格（元 / 百元面额）">客户买入价格<small>元 / 百元</small></th>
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
            </th>
          </tr></thead><tbody>
          <tr v-for="row in visibleQuotes" :key="row.instrument_code"><th scope="row" data-label="名称 / 代码">{{ row.name || row.instrument_code }}<small>{{ row.instrument_code }}</small><small v-if="pageDates.length > 1">报价业务日 {{ rowDate(row) ?? '未提供' }}</small></th><td data-label="债券类型">{{ bondTypeName(row.type) }}</td><td data-label="票面利率">{{ row.coupon === null ? '未提供' : `${row.coupon} %` }}</td><td data-label="剩余期限">{{ row.remaining_maturity === null ? '未提供' : /^\d+(?:\.\d+)?$/.test(row.remaining_maturity) ? amount(row.remaining_maturity, 'years', 2) : row.remaining_maturity }}</td>
            <td class="quote-metric-column" data-label="买入全价 / 元" data-price-side="CLIENT_BUY">{{ row.client_buy_price.value === null ? '未提供' : fixedDecimal(row.client_buy_price.value, 2) }}<small v-if="row.client_buy_price.value === null">{{ reason(row.client_buy_price.not_evaluated_reason) }}</small></td>
            <td class="quote-metric-column" data-label="买入 YTM / %">{{ row.client_buy_ytm.value === null ? '—' : percent(row.client_buy_ytm.value, 2) }}<small v-if="row.client_buy_ytm.value === null">{{ reason(row.client_buy_ytm.reason) }}</small></td>
            <td class="quote-metric-column" data-label="修正久期 / 年">{{ row.client_buy_ytm.modified_duration === null ? '—' : fixedDecimal(row.client_buy_ytm.modified_duration, 2) }}</td><td class="quote-metric-column" data-label="DV01 / 元 / 百元面额 / bp">{{ row.client_buy_ytm.dv01_per_100 === null ? '—' : fixedDecimal(row.client_buy_ytm.dv01_per_100, 2) }}</td>
          </tr></tbody></table></div>
        <div v-if="filteredQuotes.length" class="read-actions" aria-label="债券报价分页"><button type="button" :disabled="offset === 0" @click="move(-1)">上一页</button><span>第 {{ Math.floor(offset / pageSize) + 1 }} 页 · 共 {{ filteredQuotes.length }} 券</span><button type="button" :disabled="offset + pageSize >= filteredQuotes.length" @click="move(1)">下一页</button></div>
      </template>
        <p class="read-note">独立市场参考，持仓按原估值批次展示。价格为每百元面额全价；YTM、久期及 DV01 均为买入侧测算。DV01 单位：元 / 百元面额 / bp。</p>
      <details class="quote-source"><summary>农行报价采集诊断</summary><QuoteDiagnostic :transport="props.transport" /></details>
    </section>
</template>
<style scoped>
.quote-filters{flex-wrap:wrap;gap:12px 20px}
.table-scroll{overflow-x:auto}
.quote-meta{display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;margin-bottom:13px;color:var(--pam-muted);font-size:12px}
.read-page .quotes-table{min-width:0;width:100%;table-layout:fixed}
.quote-name-col{width:16%}.quote-type-col{width:13%}.quote-coupon-col{width:9%}.quote-term-col{width:11%}.quote-price-col{width:15%}.quote-metric-col{width:12%}
.quotes-table th,.quotes-table td{padding:10px 9px;overflow-wrap:anywhere;vertical-align:middle}
.quotes-table .quote-metric-column{text-align:center;font-variant-numeric:tabular-nums}
.quotes-table thead small{display:block;font-size:11px;font-weight:400;color:var(--pam-muted);margin-top:5px}
.quote-sort-header{display:flex;flex-direction:column;align-items:center;width:100%;border:0;padding:0;background:none;color:inherit;font:inherit;cursor:pointer}
.quote-sort-label{display:inline-flex;align-items:center;gap:5px;white-space:nowrap}.quote-sort-icon{color:var(--pam-muted)}
.quote-sort-header:hover,.quotes-table th[aria-sort="ascending"] .quote-sort-icon,.quotes-table th[aria-sort="descending"] .quote-sort-icon{color:var(--pam-accent)}
.quote-sort-header:focus:not(:focus-visible){outline:none;box-shadow:none}
@media(max-width:650px){.quotes-table thead{display:none}.quotes-table,.quotes-table tbody,.quotes-table tr{display:block}.quotes-table tbody tr{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));padding:12px 0;border-bottom:1px solid var(--pam-border)}.quotes-table tbody th,.quotes-table tbody td{display:flex;flex-direction:column;text-align:left!important;border:0;background:none;padding:8px}.quotes-table tbody th{grid-column:1/-1}.quotes-table td::before{content:attr(data-label);color:var(--pam-muted);font-size:11px;margin-bottom:4px}.quote-mobile-sort{display:flex!important}}
.quote-mobile-sort{display:none;gap:12px;align-items:center}
</style>
