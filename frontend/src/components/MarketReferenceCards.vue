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
</script>

<template>
  <section class="common-card market-references" aria-label="参考行情">
    <div class="market-reference-grid">
      <article v-for="row in rows" :key="row.key" :data-reference-key="row.key">
        <div class="reference-heading"><h3>{{row.name}}</h3><small>{{row.close===null?'资料待补':row.status==='STALE'||row.issue||page.error.value?'沿用已存行情':row.market_state==='CLOSED'?'休市沿用':row.delayed?'延时行情':'市场参考'}}</small></div>
        <p class="market-reference-price">{{row.close===null?'—':fixedDecimal(row.close,2)}} <small>{{units[row.unit]}}</small><span v-if="row.change_percent!==null" class="reference-change">{{row.change_percent.startsWith('-')?'':'+'}}{{fixedDecimal(row.change_percent,2)}}%</span></p>
      </article>
    </div>
    <p v-if="page.error.value&&rows.length" role="status" class="read-note">行情读取未成功，保留上次参考值。</p><p v-if="page.error.value&&!rows.length" role="status" class="read-note">行情暂不可用，可在系统监控中查看数据状态。</p>
    <p v-else-if="page.busy.value&&!rows.length" role="status" class="read-note">正在读取行情…</p>
    <p v-if="group==='gold'" class="read-note">国内 Au99.99；国际黄金为伦敦金 CFD 参考。</p>
  </section>
</template>
<style scoped>
.market-reference-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px}.market-reference-grid article+article{border-left:1px solid var(--pam-border);padding-left:24px}.reference-heading{display:flex;align-items:center;justify-content:space-between;gap:12px}.reference-heading h3{font-size:13px;margin:0;font-weight:550}.reference-heading small{font-size:11px;color:var(--pam-muted)}.market-reference-price{font-size:26px;font-weight:650;margin:12px 0 0;color:var(--pam-ink);font-variant-numeric:tabular-nums}.market-reference-price small{font-size:12px;font-weight:400}.reference-change{font-size:13px;font-weight:500;margin-left:14px;color:var(--pam-muted)}.market-references>.read-note{margin:12px 0 0;font-size:11px}
@media(max-width:640px){.market-reference-grid{grid-template-columns:1fr}.market-reference-grid article+article{border-left:0;padding-left:0;border-top:1px solid var(--pam-border);padding-top:16px}}
</style>
