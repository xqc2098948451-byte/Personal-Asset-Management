<script setup lang="ts">
import { computed } from 'vue'
import { api } from '../api/client'
import { useResource, type ReadTransport } from '../features/read/resource'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { fixedDecimal } from '../features/read/format'
import { decodeReferences } from '../features/market-references/contracts'

const props = defineProps<{ group: 'equity' | 'gold'; transport?: ReadTransport }>()
const client = props.transport ?? api
const page = useResource(async () => decodeReferences(await client.request('/api/v1/market-references/')), { key: 'market:references', transport: client })
const rows = computed(() => page.value.value?.items.filter(row => row.group === props.group) ?? [])
useAutoRefresh(page.refresh, () => page.busy.value)
const units = { POINTS: '点', CNY_PER_GRAM: '元/克', USD_PER_TROY_OUNCE: '美元/金衡盎司' }
const localTime = (value: string) => new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
</script>

<template>
  <section class="market-references" aria-label="参考行情">
    <div class="market-reference-grid">
      <details v-for="row in rows" :key="row.key" :data-reference-key="row.key">
        <summary>
          <span class="reference-heading">{{ row.name }}
            <small v-if="row.close === null">资料待补</small>
            <small v-else-if="row.status === 'STALE' || row.issue || page.error.value">保留上次行情</small>
            <small v-else-if="row.delayed">延时行情</small>
          </span>
          <span class="market-reference-price"><strong>{{ row.close === null ? '—' : fixedDecimal(row.close, 2) }}</strong>
            <span v-if="row.change_percent !== null" class="reference-change"
              :class="{ positive: Number(row.change_percent) > 0, negative: Number(row.change_percent) < 0 }">
              {{ Number(row.change_percent) > 0 ? '+' : '' }}{{ fixedDecimal(row.change_percent, 2) }}%
            </span>
            <small>{{ units[row.unit] }} · {{ row.source }}</small>
            <small class="reference-date">行情日期 <time v-if="row.close !== null && row.source_date" :datetime="row.source_date">{{ row.source_date }}</time><template v-else>未提供</template></small>
          </span>
        </summary>
        <div class="reference-detail">
          <span v-if="row.market_state === 'CLOSED'">休市沿用</span>
          <span v-if="row.source_at">行情时间 {{ localTime(row.source_at) }}（北京时间）</span>
          <span v-else-if="row.source_date">未提供具体时分</span>
          <span v-if="row.captured_at">最近抓取 {{ localTime(row.captured_at) }}（北京时间）</span>
          <span v-if="row.quote_kind === 'INTRADAY'">交易时段每30分钟更新</span>
          <a :href="row.source_url" target="_blank" rel="noopener noreferrer">行情来源</a>
        </div>
      </details>
    </div>
    <p v-if="page.error.value" role="status" class="read-note">{{ rows.length ? '行情读取未成功，保留上次参考值。' : '行情暂不可用，可在系统监控中查看数据状态。' }}</p>
    <p v-else-if="page.busy.value && !rows.length" role="status" class="read-note">正在读取行情…</p>
  </section>
</template>
<style scoped>
.market-references { padding: 1px 0 17px; }
.market-reference-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 24px; align-items: start; }
.market-reference-grid details { min-width: 0; margin: 0; border-left: 2px solid var(--pam-border); padding: 5px 11px; }
.market-reference-grid summary { cursor: pointer; list-style: none; }
.market-reference-grid summary:hover .reference-heading { text-decoration: underline; }
.reference-heading, .market-reference-price { display: block; }
.reference-date { display: block; }
.reference-heading, .market-reference-price small { color: var(--pam-muted); font-size: 12px; }
.reference-heading small { font-size: 11px; }
.market-reference-price { margin-top: 3px; color: var(--pam-ink); font-size: 14px; }
.market-reference-price strong { font: 600 18px/1.55 var(--investment-number); }
.reference-change { margin-inline: 6px; font: 600 12px/1.5 var(--investment-number); white-space: nowrap; }
.reference-change.positive { color: var(--pam-success); }
.reference-change.negative { color: var(--pam-danger); }
.reference-detail { display: grid; gap: 3px; margin-top: 8px; color: var(--pam-muted); font-size: 12px; }
.reference-detail a { color: var(--pam-link); }
</style>
