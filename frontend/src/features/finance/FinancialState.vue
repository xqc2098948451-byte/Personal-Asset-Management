<script setup lang="ts">
import { reactive, ref, watch, onBeforeUnmount } from 'vue'
import { api } from '../../api/client'
import { useResource, problem } from '../read/resource'
import type { ReadTransport } from '../read/resource'
import { record, text, integer, bool, nullable, day, list, shape } from '../read/decode'

const props=defineProps<{transport:ReadTransport}>()
const emit=defineEmits<{saved:[]}>()
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date())
const debtDecoder=shape({id:text,name:text,principal_minor:nullable(integer),payment_minor:integer,first_due:day,count:integer,paid_count:integer})
const payloadDecoder=shape({as_of:day,liabilities_confirmed:bool,liabilities:list(debtDecoder),include_cash:bool,include_bonds:bool,
  salary_minor:nullable(integer),salary_day:nullable(integer),salary_in_balance:bool,monthly_dca_minor:nullable(integer),remaining_dca_minor:nullable(integer),remaining_dca_month:nullable(text)})
const decode=(value:unknown)=>{const row=record(value);return {id:text(row.id),payload:payloadDecoder(row.payload),content_hash:text(row.content_hash),base_generation:integer(row.base_generation)}}
const blank=()=>({as_of:today,liabilities_confirmed:false,liabilities:[] as ReturnType<typeof debtDecoder>[],include_cash:true,include_bonds:true,
 salary_minor:null as number|null,salary_day:null as number|null,salary_in_balance:false,monthly_dca_minor:null as number|null,remaining_dca_minor:null as number|null,remaining_dca_month:today.slice(0,7) as string|null})
const draft=reactive(blank()),accepted=ref(false),dirty=ref(false),busy=ref(false),message=ref(''),uncertain=ref(false)
let generation=0,base:string|null=null,key='',alive=true
const page=useResource(async()=>{const result=record(await props.transport.request('/api/v1/finance/state/'));return {row:result.data===null?null:decode(result.data),generation:integer(result.data_generation)}})
watch(()=>page.value.value,value=>{if(!value||dirty.value)return;generation=value.generation;base=value.row?.id??null;Object.assign(draft,value.row?.payload??blank())})
watch(()=>api.state.sessionEpoch,()=>{Object.assign(draft,blank());dirty.value=false;accepted.value=false;base=null;key='';uncertain.value=false;message.value='登录状态已变化，请重新读取。'},{flush:'sync'})
onBeforeUnmount(()=>{alive=false})
const minor=(value:number|null)=>value===null?'':(BigInt(value)/100n).toString()+'.'+(BigInt(value)%100n).toString().padStart(2,'0')
function money(event:Event,set:(v:number|null)=>void){const value=(event.target as HTMLInputElement).value.trim();if(!value){set(null);return}if(!/^\d+(\.\d{1,2})?$/.test(value)){message.value='金额最多两位小数';return}const [whole,fraction='']=value.split('.');const n=BigInt(whole!)*100n+BigInt(fraction.padEnd(2,'0'));if(n>BigInt(Number.MAX_SAFE_INTEGER)){message.value='金额超出页面输入范围';return}set(Number(n));dirty.value=true;accepted.value=false}
function add(){if(draft.liabilities.length>=50)return;draft.liabilities.push({id:crypto.randomUUID(),name:'',principal_minor:null,payment_minor:0,first_due:today,count:1,paid_count:0});dirty.value=true;accepted.value=false}
async function save(){if(!accepted.value||busy.value||uncertain.value)return;busy.value=true;message.value='';const epoch=api.state.sessionEpoch;key=key||crypto.randomUUID();const body=structuredClone({...draft,liabilities:draft.liabilities.map(d=>({...d}))});try{const result=record(await props.transport.request('/api/v1/finance/state/',{method:'POST',body:{payload:body,base_revision:base,base_generation:generation},idempotencyKey:key}));if(!alive||epoch!==api.state.sessionEpoch)return;const saved=decode(result.data);if(JSON.stringify(saved.payload)!==JSON.stringify(payloadDecoder(body)))throw new Error('saved mismatch');base=saved.id;generation=integer(result.data_generation);dirty.value=false;accepted.value=false;key='';message.value='预测设置已保存；实际余额和持仓未改动。';emit('saved')}catch(cause){if(!alive||epoch!==api.state.sessionEpoch)return;uncertain.value=true;message.value=problem(cause)+' 保存结果待核对，请重新读取，勿重复新增。'}finally{busy.value=false}}
</script>
<template><details class="common-card"><summary>负债与偿债预测设置</summary>
 <p v-if="!page.value.value?.row">尚未设置；未知负债不会视为无负债。</p>
 <p class="read-note">这里只保存预测假设，不自动记工资、还款或投资流水。未偿本金用于净资产；每期应还额包含利息。已支付期数需要人工校对。</p>
 <p v-if="page.error.value" role="alert">{{ page.error.value }}</p><p role="status">{{ message }}</p>
 <fieldset :disabled="busy||uncertain||page.busy.value" @input="dirty=true;accepted=false;key=''">
 <label>资料日期 <input v-model="draft.as_of" type="date"></label>
 <label><input v-model="draft.liabilities_confirmed" data-test="debts-confirmed" type="checkbox">已核对全部负债（无负债时也需明确勾选）</label>
 <button type="button" @click="add">添加负债</button>
 <div v-for="(debt,index) in draft.liabilities" :key="debt.id" class="common-card">
  <label>名称 <input v-model="debt.name" maxlength="80"></label>
  <label>未偿本金（元）<input :value="minor(debt.principal_minor)" inputmode="decimal" @change="money($event,v=>debt.principal_minor=v)"></label>
  <label>每期应还本息（元）<input :value="minor(debt.payment_minor)" inputmode="decimal" @change="money($event,v=>debt.payment_minor=v??0)"></label>
  <label>首期应还日期 <input v-model="debt.first_due" type="date"></label>
  <label>总期数（按月，单笔填1）<input v-model.number="debt.count" type="number" min="1" max="600"></label>
  <label>已支付期数 <input v-model.number="debt.paid_count" type="number" min="0" :max="debt.count"></label>
  <button type="button" @click="draft.liabilities.splice(index,1);dirty=true">移除本次设置中的负债</button>
 </div>
 <label><input v-model="draft.include_cash" type="checkbox">使用现金余额与预计工资</label>
 <label><input v-model="draft.include_bonds" type="checkbox">使用债券自然票息与到期回款</label>
 <p>股票和黄金不计入偿债资金。债券按未调整合同日期估算，实际到账可能顺延；同日先还款后收款。</p>
 <label>预计月工资（元）<input :value="minor(draft.salary_minor)" @change="money($event,v=>draft.salary_minor=v)"></label>
 <label>每月发薪日 <input v-model.number="draft.salary_day" type="number" min="1" max="31"></label>
 <label><input v-model="draft.salary_in_balance" type="checkbox">当前余额已包含本月工资</label>
 <label>常规月定投预算（元）<input :value="minor(draft.monthly_dca_minor)" @change="money($event,v=>draft.monthly_dca_minor=v)"></label>
 <label>剩余定投预算所属月份 <input v-model="draft.remaining_dca_month" type="month"></label>
 <label>该月尚未扣除的定投预算（元）<input :value="minor(draft.remaining_dca_minor)" @change="money($event,v=>draft.remaining_dca_minor=v)"></label>
 <p class="read-note">固定生活费沿用现金页设置；本月按整月保守预占，后续月初扣生活费和月定投。跨月后须校对剩余定投预算。</p>
 </fieldset>
 <label><input v-model="accepted" data-test="accept-finance" type="checkbox" :disabled="busy||uncertain">确认保存这些预测假设</label>
 <button data-test="save-finance" type="button" :disabled="!accepted||busy||uncertain||page.busy.value" @click="save">保存预测设置</button>
 <button v-if="uncertain" type="button" @click="dirty=false;uncertain=false;page.refresh()">核对当前已保存设置</button>
</details></template>
