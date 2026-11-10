<script setup lang="ts">
import { computed } from 'vue'
import MetricValue from '../../components/MetricValue.vue'
import ResourceFeedback from '../read/ResourceFeedback.vue'
import type { ReadTransport } from '../read/resource'
import { useResource } from '../read/resource'
import { useAutoRefresh } from '../read/auto-refresh'
import { readEnvelope, metric } from '../read/contracts'
import { shape, list, text, day, integer, bool, nullable, record, invalid } from '../read/decode'
const props=defineProps<{transport:ReadTransport}>()
const signed=(v:unknown)=>typeof v==='number'&&Number.isSafeInteger(v)?v:invalid()
const payment=shape({id:text,name:text,date:day,overdue:bool,amount_minor:integer,available_before_minor:signed,shortfall_minor:integer,same_day_total_minor:integer,same_day_count:integer})
const decoder=shape({net_assets:metric,forecast:(value:unknown)=>{const row=record(value);return {state:text(row.state),reason:nullable(text)(row.reason),payments:list(payment)(row.payments)}}})
const page=useResource(async()=>readEnvelope(await props.transport.request('/api/v1/finance/coverage/'),'asset-read-v1',decoder), { key: 'finance:coverage', transport: props.transport })
useAutoRefresh(page.refresh,()=>page.busy.value)
const data=computed(()=>page.value.value?.data)
function money(n:number){const sign=n<0?'-':'';const a=BigInt(n<0?-n:n);return sign+(a/100n).toString()+'.'+(a%100n).toString().padStart(2,'0')+' 元'}
</script>
<template><section class="common-card"><h2>净资产与偿债覆盖</h2>
 <ResourceFeedback :busy="page.busy.value" :error="page.error.value" :has-value="!!data" :received-at="page.receivedAt.value" @retry="page.refresh" />
 <template v-if="data"><MetricValue label="净资产（扣除未偿本金）" :metric="data.net_assets" />
 <p v-if="data.forecast.reason==='CURRENT_MONTH_SALARY_ARRIVAL_UNCONFIRMED'">请先在余额校对中明确选择本月工资实际到账状态，再评估偿债覆盖。</p>
 <p v-else-if="data.forecast.state!=='READY'">偿债预测尚不能评估：请核对现金余额、固定生活费、负债、工资、定投计划与日历和债券资料；新设置须等待下一估值批次。</p>
 <p v-else-if="!data.forecast.payments.length">已明确无待偿还期数。</p>
 <div v-else class="table-scroll"><table><thead><tr><th>负债 / 到期日</th><th>应还本息</th><th>还款前可用</th><th>当日共同缺口（不指定优先偿还）</th></tr></thead><tbody><tr v-for="(row,index) in data.forecast.payments" :key="index"><td>{{ row.name }} · {{ row.date }} {{ row.overdue?'（逾期未结清）':'' }}</td><td>{{ money(row.amount_minor) }}</td><td>{{ money(row.available_before_minor) }}</td><td>{{ money(row.shortfall_minor) }}<span v-if="row.same_day_count>1"> · 当日{{ row.same_day_count }}笔合计{{ money(row.same_day_total_minor) }}</span></td></tr></tbody></table></div>
 </template><p class="read-note">仅所选现金与债券自然回款；月初预占固定生活费和定投，同日先还后收。合同日期未调整，到账可能顺延；预测不等于实际扣款或偿债保证。</p>
</section></template>
