<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { api } from '../api/client'
import { useResource,type ReadTransport } from '../features/read/resource'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { decodeReturns,type Index } from '../features/fund-returns/contracts'
import { sortReturns,percent,reasonText,type Order } from '../features/fund-returns/sort'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
const props=defineProps<{transport?:ReadTransport}>(),client=props.transport??api
const index=ref<Index>('SP500'),period=ref(''),offset=ref(0),order=ref<Order>('ABS')
const resource=useResource(async()=>{const own=index.value,p=period.value
  const response=await client.request(`/api/v1/equity/fund-returns/?index=${own}${p?'&period='+encodeURIComponent(p):''}`)
  return decodeReturns(response,own,p||undefined)})
const data=computed(()=>{const d=resource.value.value;return d?.index===index.value&&(!period.value||period.value===d.period)?d:null})
const sorted=computed(()=>sortReturns(data.value?.rows??[],order.value)),visible=computed(()=>sorted.value.slice(offset.value,offset.value+10))
watch(index,()=>{period.value=''},{flush:'sync'})
watch([index,period],()=>{offset.value=0;void resource.refresh()})
watch(order,()=>{offset.value=0})
watch(sorted,rows=>{if(offset.value>=rows.length)offset.value=0})
useAutoRefresh(resource.refresh,()=>resource.busy.value)
function periodLabel(p:string){return p.endsWith('Y')?`${p.slice(0,4)}年度`:`${p.slice(0,4)}年第${p.at(-1)}季度`}
</script>

<template>
  <section class="common-card return-comparison" aria-label="基金收益对比">
    <h2>基金收益对比</h2>
    <p class="muted">采用季报、年报披露的人民币净值增长率，与同期间美国基金NAV总回报（分红再投资、折算人民币）比较。</p>
    <div class="read-actions" role="group" aria-label="收益对比指数">
      <button type="button" :aria-pressed="index==='SP500'" :class="{primary:index==='SP500'}" @click="index='SP500'">标普500 · VOO</button>
      <button type="button" :aria-pressed="index==='NASDAQ100'" :class="{primary:index==='NASDAQ100'}" @click="index='NASDAQ100'">纳斯达克100 · QQQM</button>
      <label>报告期 <select v-model="period" aria-label="收益对比报告期"><option value="">最新已入库期间</option><option v-for="p in data?.periods??[]" :key="p" :value="p">{{periodLabel(p)}}</option></select></label>
      <label>偏差排序 <select v-model="order" aria-label="偏差排序"><option value="ABS">绝对偏差由小到大</option><option value="ASC">偏差值由小到大</option><option value="DESC">偏差值由大到小</option></select></label>
    </div>
    <ResourceFeedback :busy="resource.busy.value" :error="resource.error.value" :has-value="!!data" :received-at="resource.receivedAt.value" @retry="resource.refresh" />
    <template v-if="data">
      <p v-if="data.period">{{periodLabel(data.period)}} · {{data.bounds?.start}} 至 {{data.bounds?.end}} · 可比较 {{data.rows.filter(r=>r.status==='AVAILABLE').length}} / {{data.rows.length}} 份额</p>
      <p v-if="data.fx_start&&data.fx_end" class="muted">汇率：{{data.fx_start.date}} {{data.fx_start.cny_per_usd}} → {{data.fx_end.date}} {{data.fx_end.cny_per_usd}} 人民币/美元。</p>
      <div v-if="data.rows.length" class="table-scroll"><table>
        <thead><tr><th>基金代码 / 名称</th><th>人民币净值增长率</th><th>{{data.ticker}} 人民币总回报</th><th><button type="button" @click="order=order==='ASC'?'DESC':'ASC'">收益偏差（百分点） {{order==='ASC'?'↑':order==='DESC'?'↓':'↕'}}</button></th><th>报告发布日期 / 状态</th></tr></thead>
        <tbody><tr v-for="r in visible" :key="r.code"><td>{{r.code}}<div>{{r.name}}</div></td><td>{{percent(r.domestic_return_pct)}}<span v-if="r.domestic_return_pct!==null"> %</span></td><td>{{percent(r.benchmark_cny_return_pct)}}<span v-if="r.benchmark_cny_return_pct!==null"> %</span></td><td>{{percent(r.deviation_pp,true)}}</td><td><a v-if="r.source_url" :href="r.source_url" target="_blank" rel="noopener noreferrer">{{r.publication_date}} · 原报告</a><div v-if="r.reason">{{reasonText[r.reason]}}</div><div v-else>可比较</div></td></tr></tbody>
      </table></div>
      <p v-else>本期尚无已入库报告，等待计划检查。</p>
      <div v-if="data.rows.length>10" class="read-actions"><button type="button" :disabled="offset===0" @click="offset-=10">上一页</button><span>第 {{Math.floor(offset/10)+1}} / {{Math.ceil(data.rows.length/10)}} 页，每页10条</span><button type="button" :disabled="offset+10>=data.rows.length" @click="offset+=10">下一页</button></div>
    </template>
    <p class="muted">收益偏差包含费用、税务、汇率和估值时点等差异，不等同于纯跟踪误差。缺项不填零、不参与排名；默认按绝对偏差从小到大排序。</p>
  </section>
</template>

<style scoped>
.read-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.read-actions label{display:flex;align-items:center;gap:8px}.table-scroll{overflow-x:auto}table{width:100%;min-width:850px}td,th{vertical-align:top}td div{margin-top:6px}.primary{background:#2d51ff;color:white}.muted{color:var(--text-muted,#68717e)}
</style>
