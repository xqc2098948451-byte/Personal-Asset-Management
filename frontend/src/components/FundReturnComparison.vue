<script setup lang="ts">
import { computed } from 'vue'
import type { Index,Returns } from '../features/fund-returns/contracts'
import { percent,type PoolOrder } from '../features/fund-returns/sort'
const props=defineProps<{index:Index;data:Returns|null;period:string;order:PoolOrder}>()
const emit=defineEmits<{'update:period':[value:string];'update:order':[value:PoolOrder]}>()
const period=computed({get:()=>props.period,set:value=>emit('update:period',value)})
const order=computed({get:()=>props.order,set:value=>emit('update:order',value)})
const benchmarkName=computed(()=>props.index==='SP500'?'标普500（VOO）':'纳斯达克100（QQQM）')
const benchmarkReturn=computed(()=>props.data?.rows.find(row=>row.benchmark_cny_return_pct!==null)?.benchmark_cny_return_pct??null)
function periodLabel(p:string){return p.endsWith('Y')?`${p.slice(0,4)}年度`:`${p.slice(0,4)}年第${p.at(-1)}季度`}
</script>

<template>
  <section class="return-comparison" aria-label="基金收益对比">
    <p class="muted">比较基准：{{benchmarkName}}。采用该美国基金的 NAV 总回报（分红再投资），按同期汇率折算为人民币，与季报、年报披露的人民币净值增长率比较。</p>
    <div class="read-actions" role="group" aria-label="收益对比设置">
      <label>报告期 <select v-model="period" aria-label="收益对比报告期"><option value="">最新已入库期间</option><option v-for="p in data?.periods??[]" :key="p" :value="p">{{periodLabel(p)}}</option></select></label>
      <label>偏差排序 <select v-model="order" aria-label="偏差排序"><option value="DEFAULT">按原顺序 / 费率排序</option><option value="ABS">绝对偏差由小到大</option><option value="ASC">偏差值由小到大</option><option value="DESC">偏差值由大到小</option></select></label>
    </div>
    <template v-if="data">
      <p v-if="data.period">{{periodLabel(data.period)}} · {{data.bounds?.start}} 至 {{data.bounds?.end}} · 可比较 {{data.rows.filter(r=>r.status==='AVAILABLE').length}} / {{data.rows.length}} 份额</p>
      <p class="muted">本期基准人民币总回报：{{benchmarkReturn===null?'未提供':`${percent(benchmarkReturn)} %`}}。收益偏差＝基金人民币净值增长率－基准人民币总回报。</p>
    </template>
  </section>
</template>

<style scoped>
.return-comparison{margin-block:16px}
.read-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.read-actions label{display:flex;align-items:center;gap:8px}
.muted{color:var(--pam-muted)}
</style>
