<script setup lang="ts">
import { computed, reactive, ref, watch, onBeforeUnmount } from 'vue'
import { api, ApiError, draftMemory, unresolvedMutations } from '../../api/client'
import { useResource, problem } from '../read/resource'
import type { ReadTransport } from '../read/resource'
import { record, text, integer, bool, nullable, day, list, shape } from '../read/decode'

const props=withDefaults(defineProps<{transport:ReadTransport;section?:'assumptions'|'liabilities'}>(),{section:'liabilities'})
const emit=defineEmits<{saved:[]}>()
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date())
const debtDecoder=shape({id:text,name:text,principal_minor:nullable(integer),payment_minor:integer,first_due:day,count:integer,paid_count:integer})
const payloadDecoder=shape({as_of:day,liabilities_confirmed:bool,liabilities:list(debtDecoder),include_cash:bool,include_bonds:bool,
  salary_minor:nullable(integer),salary_day:nullable(integer),salary_in_balance:nullable(bool),salary_balance_month:value=>value===undefined?null:nullable(text)(value),monthly_dca_minor:nullable(integer),remaining_dca_minor:nullable(integer),remaining_dca_month:nullable(text)})
const decode=(value:unknown)=>{const row=record(value);return {id:text(row.id),payload:payloadDecoder(row.payload),content_hash:text(row.content_hash),base_generation:integer(row.base_generation)}}
const blank=()=>({as_of:today,liabilities_confirmed:false,liabilities:[] as ReturnType<typeof debtDecoder>[],include_cash:true,include_bonds:true,
 salary_minor:null as number|null,salary_day:null as number|null,salary_in_balance:null as boolean|null,salary_balance_month:null as string|null,monthly_dca_minor:null as number|null,remaining_dca_minor:null as number|null,remaining_dca_month:today.slice(0,7) as string|null})
type Intent={key:string;body:{payload:ReturnType<typeof payloadDecoder>;base_revision:string|null;base_generation:number}}
const memoryKey='finance-liabilities-pending'
let original=structuredClone(draftMemory.get(memoryKey)??null) as Intent|null
const draft=reactive(original?.body.payload??blank()),accepted=ref(false),dirty=ref(original!==null),busy=ref(false),message=ref(''),uncertain=ref(original!==null),conflict=ref(false)
let generation=original?.body.base_generation??0,base:string|null=original?.body.base_revision??null,key=original?.key??'',alive=true
if(original)unresolvedMutations.add(`finance-liabilities:${original.key}`)
const page=useResource(async()=>{const result=record(await props.transport.request('/api/v1/finance/state/'));return {row:result.data===null?null:decode(result.data),generation:integer(result.data_generation),budget:result.dca_budget,fixedExpense:result.monthly_fixed_expense_minor}})
const budgetText=computed(()=>{try{const budget=record(page.value.value?.budget),months=record(budget.months),row=record(months[today.slice(0,7)]);return `本月应计 ${displayMinor(nullable(integer)(row.accrued_minor))} 元；预计申请 ${displayMinor(nullable(integer)(row.application_minor))} 元；尚未扣除 ${displayMinor(nullable(integer)(row.remaining_minor))} 元`}catch{return '定投预算尚不可评估'}})
const fixedExpenseText=computed(()=>{try{const value=nullable(integer)(page.value.value?.fixedExpense);return value===null?'未设置':minor(value)+' 元 / 月'}catch{return '未设置'}})
watch(()=>page.value.value,value=>{if(!value||dirty.value)return;generation=value.generation;base=value.row?.id??null;Object.assign(draft,value.row?.payload??blank())})
watch(()=>api.state.sessionEpoch,()=>{if(original&&!draftMemory.has(memoryKey))unresolvedMutations.delete(`finance-liabilities:${original.key}`);original=null;Object.assign(draft,blank());dirty.value=false;accepted.value=false;base=null;key='';uncertain.value=false;message.value='登录状态已变化，请重新读取。'},{flush:'sync'})
onBeforeUnmount(()=>{alive=false})
const minor=(value:number|null)=>value===null?'':(BigInt(value)/100n).toString()+'.'+(BigInt(value)%100n).toString().padStart(2,'0')
const displayMinor=(value:number|null)=>value===null?'待核验':minor(value)
function money(event:Event,set:(v:number|null)=>void){const value=(event.target as HTMLInputElement).value.trim();if(!value){set(null);return}if(!/^\d+(\.\d{1,2})?$/.test(value)){message.value='金额最多两位小数';return}const [whole,fraction='']=value.split('.');const n=BigInt(whole!)*100n+BigInt(fraction.padEnd(2,'0'));if(n>BigInt(Number.MAX_SAFE_INTEGER)){message.value='金额超出页面输入范围';return}set(Number(n));dirty.value=true;accepted.value=false}
function add(){if(draft.liabilities.length>=50)return;draft.liabilities.push({id:crypto.randomUUID(),name:'',principal_minor:null,payment_minor:0,first_due:today,count:1,paid_count:0});dirty.value=true;accepted.value=false}
function normalized(value: unknown){const result=payloadDecoder(value);result.liabilities.sort((a,b)=>a.id.localeCompare(b.id));return result}
async function rebase(){
  if(original||busy.value)return
  const snapshot=structuredClone({as_of:draft.as_of,liabilities_confirmed:draft.liabilities_confirmed,
    liabilities:draft.liabilities.map(d=>({...d})),include_cash:draft.include_cash,include_bonds:draft.include_bonds})
  dirty.value=true;await page.refresh()
  const current=page.value.value
  if(!current||page.error.value){message.value='未能刷新版本，草稿保留；请稍后重试。';return}
  generation=current.generation;base=current.row?.id??null
  Object.assign(draft,current.row?.payload??blank(),snapshot);dirty.value=true;accepted.value=false;conflict.value=false
  uncertain.value=false;key='';message.value='已更新版本基线，输入草稿保留；请核对后重新确认。'
}
async function save(){
 if(!accepted.value||busy.value||uncertain.value||conflict.value)return
 let body:ReturnType<typeof normalized>
 try{body=normalized(structuredClone({...draft,liabilities:draft.liabilities.map(d=>({...d}))}))}
 catch{accepted.value=false;message.value='请检查负债、期数、金额和日期；草稿已保留，尚未发送。';return}
 key=key||crypto.randomUUID()
 await send({key,body:{payload:body,base_revision:base,base_generation:generation}})
}
async function send(intent:Intent){
 if(busy.value)return
 busy.value=true;message.value='';const epoch=api.state.sessionEpoch
 original=intent;uncertain.value=true
 draftMemory.set(memoryKey,structuredClone(intent));unresolvedMutations.add(`finance-liabilities:${intent.key}`)
 try{
  const result=record(await props.transport.request('/api/v1/finance/state/',{method:'POST',body:structuredClone(intent.body),idempotencyKey:intent.key}))
  if(!alive||epoch!==api.state.sessionEpoch)return
  const saved=decode(result.data)
  if(JSON.stringify(normalized(saved.payload))!==JSON.stringify(intent.body.payload))throw new Error('saved mismatch')
  base=saved.id;generation=integer(result.data_generation);Object.assign(draft,saved.payload)
  dirty.value=false;accepted.value=false;key='';original=null;uncertain.value=false;draftMemory.delete(memoryKey);unresolvedMutations.delete(`finance-liabilities:${intent.key}`);message.value='预测设置已保存；实际余额和持仓未改动。';emit('saved')
 }catch(cause){
  if(!alive||epoch!==api.state.sessionEpoch)return
  accepted.value=false
  if(cause instanceof ApiError&&cause.status>=400&&cause.status<500&&cause.code!=='INVALID_RESPONSE'&&cause.code!=='IDEMPOTENCY_CONFLICT'){
   original=null;draftMemory.delete(memoryKey);unresolvedMutations.delete(`finance-liabilities:${intent.key}`)
   uncertain.value=false;conflict.value=cause.status===409;key=''
   message.value=conflict.value?'资料版本已变化，未保存本次输入；请刷新基线并核对保留的草稿。':'输入未通过校验，草稿已保留。请检查负债、期数、金额、日期和明确确认项。'
  }else{uncertain.value=true;message.value=problem(cause)+' 保存结果待核对，原请求和草稿保留；请按原请求重试。'}
 }finally{busy.value=false}
}
async function retryOriginal(){if(original)await send(original)}
</script>
<template><section class="common-card"><h2>{{ section==='assumptions'?'收支预测假设':'负债与偿债预测设置' }}</h2>
 <p v-if="!page.value.value?.row">尚未设置；未知负债不会视为无负债。</p>
 <p class="read-note">这里只保存预测假设，不自动记工资、还款或投资流水。未偿本金用于净资产；每期应还额包含利息。已支付期数需要人工校对。</p>
 <p v-if="page.error.value" role="alert">{{ page.error.value }}</p><p role="status">{{ message }}</p>
 <fieldset :disabled="busy||uncertain||page.busy.value" @input="dirty=true;accepted=false;key=''">
 <label>资料日期 <input v-model="draft.as_of" type="date"></label>
 <template v-if="section==='liabilities'"><label><input v-model="draft.liabilities_confirmed" data-test="debts-confirmed" type="checkbox">已核对全部负债（无负债时也需明确勾选）</label>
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
 </template>
 <template v-if="section==='assumptions'">
 <label>预计月工资（元）<input :value="minor(draft.salary_minor)" @change="money($event,v=>draft.salary_minor=v)"></label>
 <label>每月发薪日 <input :value="draft.salary_day??''" type="number" min="1" max="31" @input="draft.salary_day=($event.target as HTMLInputElement).value===''?null:Number(($event.target as HTMLInputElement).value)"></label>
 <p class="read-note">本月工资是否已到账并包含在余额中，请在现金余额校对时明确选择；计划发薪日不代表实际到账。</p>
 <p>每月固定支出：{{ fixedExpenseText }}</p>
 <p data-derived-dca>按已启用定投计划与基金申购日历自动汇总：{{ budgetText }}</p>
 <p class="read-note">自然日应计与预计申请分别记录；关闭日累计至下一开放日。日历未知或资料不足时保留待核验，不以零预算替代。预算按实际计划派生。</p>
 </template>
 </fieldset>
 <label><input v-model="accepted" data-test="accept-finance" type="checkbox" :disabled="busy||uncertain">确认保存这些预测假设</label>
 <button data-test="save-finance" type="button" :disabled="!accepted||busy||uncertain||conflict||page.busy.value" @click="save">保存预测设置</button>
 <button v-if="conflict&&!uncertain" data-test="rebase-finance" type="button" :disabled="busy||page.busy.value" @click="rebase">刷新基线并保留草稿（需重新确认）</button>
 <button v-if="uncertain" data-test="retry-finance" type="button" :disabled="busy" @click="retryOriginal">按原请求重试</button>
</section></template>
