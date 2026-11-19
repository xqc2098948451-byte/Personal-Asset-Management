<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { api, ApiError, draftMemory, unresolvedMutations } from '../../api/client'
import { useResource, problem } from '../read/resource'
import type { ReadTransport } from '../read/resource'
import { payloadDecoder, parseMinor, readMinor, showMinor } from './contracts'
import { record, text, integer, nullable, day } from '../read/decode'

const props=defineProps<{transport:ReadTransport}>()
const emit=defineEmits<{saved:[];assumptionStatus:[status:string]}>()
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date())
type Payload=ReturnType<typeof payloadDecoder>
type Input={asOf:string;salary:string;salaryDay:string}
type Intent={key:string;body:{payload:Payload;base_revision:string|null;base_generation:number}}
type Cache={input:Input;baseline:Payload;base:string|null;generation:number;original:Intent|null;conflict:boolean;review:boolean;message:string}
const copy=<T,>(value:T):T=>JSON.parse(JSON.stringify(value))
const minor=(value:number|string|null)=>value===null?'':showMinor(value)
const blank=():Payload=>({as_of:today,liabilities_confirmed:false,liabilities:[],include_cash:true,include_bonds:true,
  salary_minor:null,salary_day:null,salary_in_balance:null,salary_balance_month:null,monthly_dca_minor:null,remaining_dca_minor:null,remaining_dca_month:today.slice(0,7)})
const inputFor=(value:Payload):Input=>({asOf:value.as_of,salary:minor(value.salary_minor),salaryDay:value.salary_day===null?'':String(value.salary_day)})
const decode=(value:unknown)=>{const row=record(value);return {id:text(row.id),payload:payloadDecoder(row.payload),content_hash:text(row.content_hash)}}
const memoryKey='finance-income-draft'
const mountedEpoch=api.state.sessionEpoch
const restored=copy(draftMemory.get(memoryKey)??null) as Cache|null
let baseline=restored?.baseline??blank(),base=restored?.base??null,generation=restored?.generation??0
let original=restored?.original??null,alive=true,timer:ReturnType<typeof setTimeout>|undefined
const input=reactive(restored?.input??inputFor(baseline))
const baselineDate=ref(baseline.as_of)
const ready=ref(false),dirty=ref(restored!==null),busy=ref(false),uncertain=ref(original!==null),conflict=ref(restored?.conflict??false),review=ref(restored?.review??false),saved=ref(false),message=ref(restored?.message??'')
if(original)unresolvedMutations.add(`finance-income:${original.key}`)
const page=useResource(async()=>{
  const result=record(await props.transport.request('/api/v1/finance/state/'))
  return {row:result.data===null?null:decode(result.data),generation:integer(result.data_generation),budget:result.dca_budget,
    published:result.published_budget?record(result.published_budget):null,fixedExpense:result.monthly_fixed_expense_minor}
})
const validation=computed(()=>{
  try{day(input.asOf)}catch{return '请填写有效资料日期；草稿已保留，尚未保存。'}
  if(input.asOf<baselineDate.value)return '资料日期不能早于当前设置；草稿已保留，尚未保存。'
  const amount=input.salary.trim()
  if(amount&&!/^\d+(\.\d{1,2})?$/.test(amount))return '金额最多两位小数，且不能为负数；草稿已保留，尚未保存。'
  if(amount){try{parseMinor(amount)}catch{return '金额超出输入范围，草稿已保留。'}}
  if(input.salaryDay!==''&&!/^(?:[1-9]|[12]\d|3[01])$/.test(input.salaryDay))return '每月发薪日须为 1–31；草稿已保留，尚未保存。'
  return ''
})
const status=computed(()=>busy.value?'收入假设保存中…':uncertain.value?'收入假设保存结果待确认':!ready.value?'收入假设尚未读取':conflict.value?'收入假设版本已变化，草稿已保留':validation.value&&dirty.value?'收入假设需检查输入':review.value?'收入假设草稿待核对后重试':dirty.value?'收入假设尚未保存':saved.value?'收入假设已自动保存':'收入假设已读取')
watch(status,value=>{if(alive)emit('assumptionStatus',value)},{immediate:true})
const published=computed(()=>page.value.value?.published?.month===today.slice(0,7)?page.value.value.published:null)
const budgetText=computed(()=>{try{const row=published.value;if(!row)return '当前月份尚无已发布估值'
  const display=(v:unknown)=>showMinor(nullable(readMinor)(v))
  return `本月应计 ${display(row.accrued_dca_minor)} 元，预计申请 ${display(row.application_dca_minor)} 元，尚未扣除 ${display(row.remaining_dca_minor)} 元`
}catch{return '定投预算尚不可评估'}})
const fixedExpenseText=computed(()=>{try{const value=nullable(readMinor)(page.value.value?.fixedExpense);return value===null?'待核验':showMinor(value)+' 元 / 月'}catch{return '待核验'}})
const plannedSurplus=computed(()=>{
  const row=published.value
  if(!row||!input.salary.trim()||row.total_minor==null||row.application_dca_minor==null)return '待核验'
  try{return showMinor(BigInt(parseMinor(input.salary.trim()))-BigInt(readMinor(row.total_minor))-BigInt(readMinor(row.application_dca_minor)))+' 元'}
  catch{return '待核验'}
})
function persist(){
  if(api.state.sessionEpoch!==mountedEpoch)return
  if(!dirty.value&&!original){draftMemory.delete(memoryKey);return}
  draftMemory.set(memoryKey,copy({input:{...input},baseline,base,generation,original,conflict:conflict.value,review:review.value,message:message.value} satisfies Cache))
}
function schedule(){
  clearTimeout(timer)
  if(alive&&ready.value&&dirty.value&&!busy.value&&!uncertain.value&&!conflict.value&&!review.value&&!validation.value&&!page.error.value)timer=setTimeout(save,900)
}
function changed(){dirty.value=true;saved.value=false;message.value='';persist();schedule()}
watch(()=>page.value.value,value=>{
  if(!value)return
  ready.value=true
  if(!dirty.value){baseline=copy(value.row?.payload??blank());baselineDate.value=baseline.as_of;base=value.row?.id??null;generation=value.generation;Object.assign(input,inputFor(baseline))}
  else if(!original){
    if(base!==(value.row?.id??null))conflict.value=true
    else{baseline=copy(value.row?.payload??blank());baselineDate.value=baseline.as_of;generation=value.generation}
    persist();schedule()
  }
})
watch(()=>api.state.sessionEpoch,()=>{
  clearTimeout(timer)
  if(original&&!draftMemory.has(memoryKey))unresolvedMutations.delete(`finance-income:${original.key}`)
  original=null;ready.value=false;dirty.value=false;uncertain.value=false;conflict.value=false;review.value=false;saved.value=false
  Object.assign(input,inputFor(blank()));message.value='登录状态已变化，请离开本页后重新读取。'
},{flush:'sync'})
onBeforeUnmount(()=>{alive=false;clearTimeout(timer);persist()})
function normalized(value:Payload){const result=payloadDecoder(value);result.liabilities.sort((a,b)=>a.id.localeCompare(b.id));return result}
function candidate():Payload{
  return normalized({...copy(baseline),as_of:input.asOf,salary_minor:input.salary.trim()===''?null:parseMinor(input.salary.trim()),salary_day:input.salaryDay===''?null:Number(input.salaryDay)})
}
async function send(intent:Intent){
  if(busy.value||!alive)return
  busy.value=true;message.value='';original=intent;uncertain.value=true
  const epoch=api.state.sessionEpoch
  unresolvedMutations.add(`finance-income:${intent.key}`);persist()
  try{
    const result=record(await props.transport.request('/api/v1/finance/state/',{method:'POST',body:copy(intent.body),idempotencyKey:intent.key}))
    if(!alive||epoch!==api.state.sessionEpoch)return
    const resultRow=decode(result.data),nextGeneration=integer(result.data_generation)
    if(JSON.stringify(normalized(resultRow.payload))!==JSON.stringify(intent.body.payload))throw new Error('saved mismatch')
    baseline=copy(resultRow.payload);baselineDate.value=baseline.as_of;base=resultRow.id;generation=nextGeneration;Object.assign(input,inputFor(baseline))
    original=null;dirty.value=false;uncertain.value=false;conflict.value=false;review.value=false;saved.value=true
    unresolvedMutations.delete(`finance-income:${intent.key}`);persist()
    message.value='收入假设已自动保存；实际余额和持仓未改动。';emit('saved')
  }catch(cause){
    if(!alive||epoch!==api.state.sessionEpoch)return
    if(cause instanceof ApiError&&cause.status>=400&&cause.status<500&&cause.code!=='INVALID_RESPONSE'&&cause.code!=='IDEMPOTENCY_CONFLICT'){
      original=null;uncertain.value=false;unresolvedMutations.delete(`finance-income:${intent.key}`)
      conflict.value=cause.status===409;review.value=!conflict.value
      message.value=conflict.value?'资料版本已变化，草稿已保留；请刷新基线并核对后重试。':'输入未通过服务端校验，草稿已保留；请检查后重试。'
    }else{uncertain.value=true;message.value=problem(cause)+' 保存结果待确认，原请求和草稿已保留；请按原请求重试。'}
    persist()
  }finally{busy.value=false}
}
async function save(){
  if(!ready.value||!dirty.value||busy.value||uncertain.value||conflict.value||review.value||validation.value)return
  await send({key:crypto.randomUUID(),body:{payload:candidate(),base_revision:base,base_generation:generation}})
}
async function retry(){
  if(original){await send(original);return}
  review.value=false;await save()
}
async function rebase(){
  if(original||busy.value)return
  clearTimeout(timer);await page.refresh()
  const current=page.value.value
  if(!current||page.error.value){message.value='未能刷新版本，草稿已保留；请稍后重试。';return}
  // Income owns only its three visible fields. All debt and cash status fields come from the latest revision.
  baseline=copy(current.row?.payload??blank());baselineDate.value=baseline.as_of;base=current.row?.id??null;generation=current.generation
  conflict.value=false;review.value=true;message.value='已更新版本基线，收入草稿已保留；请核对收入和资料日期后重试。';persist()
}
</script>

<template>
  <section class="common-card income-assumptions">
    <h2>收支预测假设</h2>
    <p class="read-note">这里只保存预测假设，不自动记工资、还款或投资流水。有效输入修改后自动保存；离页后可恢复本标签中的未保存草稿。</p>
    <p v-if="page.error.value" role="alert">{{ page.error.value }}</p>
    <p role="status" data-income-status>{{ status }}</p>
    <p v-if="message" :role="uncertain||conflict?'alert':undefined">{{ message }}</p>
    <fieldset :disabled="!ready||busy||uncertain||page.busy.value">
      <label>资料日期 <input v-model="input.asOf" type="date" @input="changed"></label>
      <label>预计月工资（元）<input v-model="input.salary" inputmode="decimal" :aria-invalid="dirty&&!!validation" aria-describedby="income-input-error" @input="changed"></label>
      <label>每月发薪日 <input v-model="input.salaryDay" type="number" min="1" max="31" :aria-invalid="dirty&&!!validation" aria-describedby="income-input-error" @input="changed"></label>
      <p v-if="dirty&&validation" id="income-input-error" role="alert">{{ validation }}</p>
      <p class="read-note">本月工资是否已到账并包含在余额中，请在现金余额校对时明确选择；计划发薪日不代表实际到账。</p>
      <p>本月工资 {{ published?.salary_in_balance===true?'已到账并计入余额':published?.salary_in_balance===false?'预计，尚未到账':'到账状态待核验' }}<span v-if="input.salary"> · 预计月工资 {{ input.salary }} 元</span></p>
      <p>当月固定支出：{{ fixedExpenseText }} · <a href="/cash?tab=accounts#fixed-expenses">查看现金明细</a></p>
      <p>预计工资扣除当月固定支出与计划申购后的结余 <strong>{{ plannedSurplus }}</strong></p>
      <p data-derived-dca>按已启用定投计划与基金申购日历自动汇总：{{ budgetText }}</p>
      <p class="read-note">自然日应计与预计申请分别记录；关闭日累计至下一开放日。日历未知或资料不足时保留待核验，不以零预算替代。预算按实际计划派生。</p>
    </fieldset>
    <button v-if="conflict&&!uncertain" data-test="rebase-finance" type="button" :disabled="busy||page.busy.value" @click="rebase">刷新基线并保留收入草稿</button>
    <button v-if="uncertain||review" data-test="retry-income" type="button" :disabled="busy||page.busy.value||(!uncertain&&!!validation)" @click="retry">{{ uncertain?'按原请求重试':'已核对，重试保存收入草稿' }}</button>
  </section>
</template>

<style scoped>
.income-assumptions{min-width:0}.income-assumptions fieldset{border:0;padding:0;min-width:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}.income-assumptions label{display:flex;flex-direction:column;gap:7px;min-width:0;color:var(--pam-muted);font-size:12px}.income-assumptions input{box-sizing:border-box;min-width:0;width:100%;border:1px solid var(--pam-border);background:var(--pam-surface);color:var(--pam-text);padding:8px 10px;border-radius:4px;font-size:14px}.income-assumptions p{overflow-wrap:anywhere}.income-assumptions fieldset p{grid-column:1/-1;margin:0}@media(max-width:600px){.income-assumptions fieldset{grid-template-columns:minmax(0,1fr)}}
</style>
