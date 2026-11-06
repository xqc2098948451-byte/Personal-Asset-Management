<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { api } from '../api/client'
import { useResource,type ReadTransport } from '../features/read/resource'
import { useAutoRefresh } from '../features/read/auto-refresh'
import { decodeReturns,type Index } from '../features/fund-returns/contracts'
import { sortReturns,percent,reasonText,type Order } from '../features/fund-returns/sort'
import ResourceFeedback from '../features/read/ResourceFeedback.vue'
const props=defineProps<{transport?:ReadTransport;index:Index}>(),client=props.transport??api
const index=computed(()=>props.index),period=ref(''),offset=ref(0),order=ref<Order>('ABS')
const resource=useResource(async()=>{const own=index.value,p=period.value
  const response=await client.request(`/api/v1/equity/fund-returns/?index=${own}${p?'&period='+encodeURIComponent(p):''}`)
  return decodeReturns(response,own,p||undefined)})
const data=computed(()=>{const d=resource.value.value;return d?.index===index.value&&(!period.value||period.value===d.period)?d:null})
const benchmarkName=computed(()=>index.value==='SP500'?'标普500（VOO）':'纳斯达克100（QQQM）')
const benchmarkReturn=computed(()=>data.value?.rows.find(row=>row.benchmark_cny_return_pct!==null)?.benchmark_cny_return_pct??null)
const sorted=computed(()=>sortReturns(data.value?.rows??[],order.value)),visible=computed(()=>sorted.value.slice(offset.value,offset.value+10))
watch(index,()=>{period.value=''},{flush:'sync'})
watch([index,period],()=>{offset.value=0;void resource.refresh()})
watch(order,()=>{offset.value=0})
watch(sorted,rows=>{if(offset.value>=rows.length)offset.value=0})
useAutoRefresh(resource.refresh,()=>resource.busy.value)
function periodLabel(p:string){return p.endsWith('Y')?`${p.slice(0,4)}年度`:`${p.slice(0,4)}年第${p.at(-1)}季度`}
</script>

<template>
  <section class="return-comparison" aria-label="基金收益对比">
    <h3>基金收益对比</h3>
    <p class="muted">比较基准：{{benchmarkName}}。采用该美国基金的 NAV 总回报（分红再投资），按同期汇率折算为人民币，与季报、年报披露的人民币净值增长率比较。</p>
    <div class="read-actions" role="group" aria-label="收益对比设置">
      <label>报告期 <select v-model="period" aria-label="收益对比报告期"><option value="">最新已入库期间</option><option v-for="p in data?.periods??[]" :key="p" :value="p">{{periodLabel(p)}}</option></select></label>
      <label>偏差排序 <select v-model="order" aria-label="偏差排序"><option value="ABS">绝对偏差由小到大</option><option value="ASC">偏差值由小到大</option><option value="DESC">偏差值由大到小</option></select></label>
    </div>
    <ResourceFeedback :busy="resource.busy.value" :error="resource.error.value" :has-value="!!data" :received-at="resource.receivedAt.value" @retry="resource.refresh" />
    <template v-if="data">
      <p v-if="data.period">{{periodLabel(data.period)}} · {{data.bounds?.start}} 至 {{data.bounds?.end}} · 可比较 {{data.rows.filter(r=>r.status==='AVAILABLE').length}} / {{data.rows.length}} 份额</p>
      <p class="muted">本期基准人民币总回报：{{benchmarkReturn===null?'未提供':`${percent(benchmarkReturn)} %`}}。收益偏差＝基金人民币净值增长率－基准人民币总回报。</p>
      <div v-if="data.rows.length" class="table-scroll" tabindex="0" aria-label="基金收益对比表"><table>
        <colgroup><col class="return-name-col"><col class="return-metric-col"></colgroup>
        <thead><tr><th>基金代码 / 名称</th><th class="return-metric" :aria-sort="order==='ASC'?'ascending':order==='DESC'?'descending':'other'"><button type="button" class="return-sort" @click="order=order==='ASC'?'DESC':'ASC'">收益偏差（百分点） {{order==='ASC'?'↑':order==='DESC'?'↓':'↕'}}</button></th></tr></thead>
        <tbody><tr v-for="r in visible" :key="r.code"><th scope="row">{{r.code}}<small>{{r.name}}</small><small v-if="r.reason" class="return-pending">{{reasonText[r.reason]}}</small></th><td class="return-metric">{{percent(r.deviation_pp,true)}}</td></tr></tbody>
      </table></div>
      <p v-else>本期尚无已入库报告，等待计划检查。</p>
      <div v-if="data.rows.length>10" class="read-actions"><button type="button" :disabled="offset===0" @click="offset-=10">上一页</button><span>第 {{Math.floor(offset/10)+1}} / {{Math.ceil(data.rows.length/10)}} 页，每页10条</span><button type="button" :disabled="offset+10>=data.rows.length" @click="offset+=10">下一页</button></div>
    </template>
    <p class="muted">收益偏差包含费用、税务、汇率和估值时点等差异，不等同于纯跟踪误差。缺项不填零、不参与排名；默认按绝对偏差从小到大排序。</p>
  </section>
</template>

<style scoped>
.return-comparison{margin-top:28px;padding-top:24px;border-top:1px solid var(--pam-border-soft)}
.return-comparison>h3{margin-top:0}
.read-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.read-actions label{display:flex;align-items:center;gap:8px}
.table-scroll{overflow-x:auto}table{width:100%;min-width:540px;table-layout:fixed}.return-name-col{width:64%}.return-metric-col{width:36%}
td,th{vertical-align:middle}.return-metric{text-align:center}.return-pending{font-weight:normal}
.return-sort{padding:0;border:0;background:transparent;color:inherit;font:inherit;cursor:pointer}.return-sort:hover{color:var(--pam-accent)}
.muted{color:var(--pam-muted)}
</style>
