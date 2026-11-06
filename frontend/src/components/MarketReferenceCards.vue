<script setup lang="ts">
import { computed } from 'vue'
import { api } from '../api/client'
import { useResource, type ReadTransport } from '../features/read/resource'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { fixedDecimal } from '../features/read/format'
import { decodeReferences } from '../features/market-references/contracts'

const props = defineProps<{ group: 'equity' | 'gold'; transport?: ReadTransport }>()
const client = props.transport ?? api
const page = useResource(async () => decodeReferences(await client.request('/api/v1/market-references/')))
const rows = computed(() => page.value.value?.items.filter(row => row.group === props.group) ?? [])
useAutoRefresh(page.refresh, () => page.busy.value)
const units = { POINTS: '点', CNY_PER_GRAM: '元/克', USD_PER_TROY_OUNCE: '美元/金衡盎司' }
const reasons: Record<string, string> = {
  INTRADAY_NOT_COLLECTED: '尚未取得盘中行情', INTRADAY_ATTEMPT_INCOMPLETE: '本次采集未完成',
  INTRADAY_SOURCE_LAG: '行情时间或采集时间尚未推进', INTRADAY_NETWORK_FAILED: '来源连接失败',
  INTRADAY_PARSE_FAILED: '来源格式或数据校验未通过', INTRADAY_HTTP_REJECTED: '来源响应不可用',
  INTRADAY_RETRY_AFTER: '来源要求稍后再试',
  INTRADAY_SOURCE_REGRESSION: '本次来源时间早于已知行情',
  REFERENCE_SOURCE_LAG: '来源尚未发布较新的收盘数据', REFERENCE_CALENDAR_UNCOVERED: '当前日期超出交易日历范围',
  REFERENCE_NOT_COLLECTED: '尚未取得收盘行情', REFERENCE_ATTEMPT_INCOMPLETE: '本次采集未完成',
  REFERENCE_SAME_DAY_CONFLICT: '同一日期的来源数值发生变化，等待核对',
  REFERENCE_HTTP_REJECTED: '来源响应不可用', REFERENCE_PARSE_FAILED: '来源格式或数据校验未通过',
  REFERENCE_NETWORK_FAILED: '来源连接失败', REFERENCE_RETRY_AFTER: '来源要求稍后再试',
}
const displayTime = (value: string) => new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) + '（北京时间）'
</script>

<template>
  <section class="common-card market-references" aria-label="参考行情">
    <h2>参考行情</h2>
    <p class="read-note">交易时段每30分钟更新，休市保留最后行情。{{ group === 'gold' ? '国际黄金为伦敦金 CFD 参考，非 LBMA 基准；国内黄金为 Au99.99 延时行情。' : '' }}仅作参考，持仓仍按基金净值估值。</p>
    <p v-if="page.error.value" role="status" class="read-notice">行情读取暂不可用。{{ page.value.value ? '保留上次读取的行情与日期。' : page.error.value }}</p>
    <p v-else-if="page.busy.value && !rows.length" role="status">正在读取行情…</p>
    <div class="market-reference-grid">
      <article v-for="row in rows" :key="row.key" :data-reference-key="row.key">
        <h3>{{ row.name }}</h3>
        <p class="market-reference-price">{{ row.close === null ? '—' : fixedDecimal(row.close, 2) }} <small>{{ units[row.unit] }}</small></p>
        <template v-if="row.status !== 'AWAITING_ACCESS'">
          <p v-if="row.change !== null || row.change_percent !== null">涨跌 {{ row.change === null ? '—' : fixedDecimal(row.change, 2) }} · {{ row.change_percent === null ? '—' : fixedDecimal(row.change_percent, 2) + '%' }}</p>
          <p v-if="row.source_at" class="read-note">行情时间 {{ displayTime(row.source_at) }}</p>
          <p v-else-if="row.business_date" class="read-note">{{ row.quote_kind === 'DAILY_CLOSE' ? '日收盘日期' : '来源日期' }} {{ row.business_date }}{{ row.quote_kind === 'INTRADAY' ? ' · 来源未提供具体时分' : '' }}</p>
          <p v-if="row.delayed" class="read-note">延时行情</p>
          <p v-if="row.captured_at" class="read-note">最近抓取 {{ displayTime(row.captured_at) }}</p>
          <p class="read-note">{{ row.quote_kind === 'DAILY_CLOSE' ? '保留的日收盘数据' : row.market_state === 'CLOSED' ? '当前休市，保留最后行情' : '盘中参考行情' }}</p>
          <p v-if="row.issue" role="status" class="read-note">{{ reasons[row.issue] ?? '来源状态待核对' }}{{ row.close !== null ? '；保留上次行情。' : '。' }}</p>
        </template>
        <p class="read-note">来源：<a :href="row.source_url" target="_blank" rel="noopener noreferrer">{{ row.source }}</a></p>
      </article>
    </div>
  </section>
</template>

<style scoped>
.market-reference-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 24px; }
.market-reference-price { font-size: 28px; font-weight: 700; }
.market-reference-price small { font-size: 14px; font-weight: 400; }
@media (max-width: 640px) { .market-reference-grid { grid-template-columns: 1fr; } }
</style>
