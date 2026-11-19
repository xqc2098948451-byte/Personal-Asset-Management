<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { record } from '../read/decode'
import type { ReadTransport } from '../read/resource'
import { installmentSchedule, parseMinor, showMinor, type Debt } from './contracts'
const props=defineProps<{debt:Debt;transport:ReadTransport}>()
const emit=defineEmits<{schedule:[value:Debt['schedule']];pending:[value:boolean]}>()
const rule=ref<string>(props.debt.schedule?.rule??'FIXED'),rate=ref(props.debt.schedule?.annual_rate??'0')
const opening=ref(props.debt.schedule?showMinor(props.debt.schedule.opening_principal_minor):'')
const rows=reactive<{date:string;principal:string;interest:string}[]>([])
const frozen=ref(props.debt.schedule),busy=ref(false),message=ref('')
let generation=0
function invalidate(){generation++;frozen.value=undefined;emit('pending',rule.value!=='FIXED')}
function copyRows(){rows.splice(0,rows.length,...(props.debt.schedule?.rows??[]).map(r=>({date:r.date,principal:showMinor(r.principal_minor),interest:showMinor(r.interest_minor)})))}
function resize(){if(rule.value!=='CONTRACT')return
  const n=props.debt.count
  if(!Number.isInteger(n)||n<1||n>600)return
  rows.splice(n)
  while(rows.length<n)rows.push({date:rows.length?'':props.debt.first_due,principal:'',interest:'0'})
}
copyRows()
watch(rule,()=>{invalidate();if(rule.value==='FIXED'){emit('schedule',undefined);return}
  if(!opening.value&&props.debt.principal_minor!==null)opening.value=showMinor(props.debt.principal_minor)
  if(rule.value==='CONTRACT'){copyRows();resize()}})
watch(()=>[props.debt.first_due,props.debt.count],()=>{invalidate();resize()})
async function preview(){
  invalidate();const requestGeneration=generation
  busy.value=true;message.value=''
  try{
    const body={rule:rule.value,opening_principal_minor:parseMinor(opening.value),annual_rate:rule.value==='CONTRACT'?null:rate.value,
      first_due:props.debt.first_due,count:props.debt.count,rows:rule.value==='CONTRACT'?rows.map(r=>({date:r.date,principal_minor:parseMinor(r.principal),interest_minor:parseMinor(r.interest)})):null}
    const response=record(await props.transport.request('/api/v1/finance/installments/preview/',{method:'POST',body}))
    if(requestGeneration!==generation)return
    frozen.value=installmentSchedule(response.data);emit('schedule',frozen.value);emit('pending',false)
  }catch{message.value='请核对日期、期数、金额和年利率后重新预览。'}finally{busy.value=false}
}
</script>
<template><div class="installments">
  <label>还款方式<select v-model="rule" data-installment-rule>
    <option value="FIXED">一次性 / 固定每期本息</option><option value="LEVEL_PAYMENT">等额本息</option>
    <option value="LEVEL_PRINCIPAL">等额本金</option><option value="INTEREST_ONLY">按月付息到期还本</option>
    <option value="CONTRACT">合同逐期填写</option></select></label>
  <template v-if="rule!=='FIXED'">
    <label>计划起始本金（元）<input v-model="opening" inputmode="decimal" @input="invalidate"></label>
    <label v-if="rule!=='CONTRACT'">合同名义年利率（%）<input v-model="rate" inputmode="decimal" @input="invalidate"></label>
    <div v-else v-for="(row,index) in rows" :key="index">
      <label>第 {{ index+1 }} 期到期日<input v-model="row.date" type="date" @input="invalidate"></label>
      <label>本金（元）<input v-model="row.principal" inputmode="decimal" @input="invalidate"></label>
      <label>利息（元）<input v-model="row.interest" inputmode="decimal" @input="invalidate"></label>
    </div>
    <button data-installment-preview type="button" :disabled="busy" @click="preview">预览逐期本息</button>
    <p v-if="message" role="alert">{{ message }}</p>
    <div v-if="frozen" class="table-scroll" tabindex="0"><table><thead><tr><th>到期日</th><th>本金（元）</th><th>利息（元）</th><th>应还（元）</th></tr></thead><tbody>
      <tr v-for="row in frozen.rows" :key="row.date"><td>{{ row.date }}</td><td>{{ showMinor(row.principal_minor) }}</td><td>{{ showMinor(row.interest_minor) }}</td><td>{{ showMinor(BigInt(row.principal_minor)+BigInt(row.interest_minor)) }}</td></tr>
    </tbody></table></div>
  </template>
</div></template>
