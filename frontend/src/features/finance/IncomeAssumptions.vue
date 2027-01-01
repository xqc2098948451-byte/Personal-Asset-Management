<script setup lang="ts">
import { privacyMode, useAmountReveal } from '../theme/privacy'
import { routerKey } from 'vue-router'
import { computed, inject, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { copyDraft as copy, editableRejection, sendCommand } from '../commands/intent'
import { useCommandSession } from '../commands/session'
import { api, draftMemory, unresolvedMutations } from '../../api/client'
import { useResource, problem } from '../read/resource'
import type { ReadTransport } from '../read/resource'
import { financialRevision as decode, financialStatePath, newState, normalizedFinancialPayload, readFinancialState, verifySavedFinancialPayload, payloadDecoder, type FinancialIntent as Intent, parseMinor, readMinor, showMinor } from './contracts'
import { record, integer, nullable, day } from '../read/decode'
import { chinaToday } from '../read/format'
import CashAccountSelect from '../cash/CashAccountSelect.vue'
import { useCashAccounts } from '../cash/accounts'
import PaymentConfirmation from './PaymentConfirmation.vue'

const router = inject(routerKey, null)
const expensePath = '/cash?tab=accounts#fixed-expenses'
function openExpense(event: MouseEvent) {
  if (!router || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button !== 0) return
  event.preventDefault()
  void router.push(expensePath)
}
const { masked, revealed, hide, leave, displayMoney } = useAmountReveal()
const props=defineProps<{transport:ReadTransport}>()
const emit=defineEmits<{saved:[generation?:number];assumptionStatus:[status:string]}>()
const today=chinaToday()
type Payload=ReturnType<typeof payloadDecoder>
type Input={asOf:string;salary:string;salaryDay:string;salaryAccount:string|null}
type Cache={input:Input;baseline:Payload;base:string|null;generation:number;original:Intent|null;conflict:boolean;review:boolean;message:string}
const minor=(value:number|string|null)=>value===null?'':showMinor(value)
const inputFor=(value:Payload):Input=>({asOf:value.as_of,salary:minor(value.salary_minor),
  salaryDay:value.salary_day===null?'':String(value.salary_day),salaryAccount:value.salary_cash_position_id??null})
const memoryKey='finance-income-draft'
const mountedEpoch=api.state.sessionEpoch
const restored=copy(draftMemory.get(memoryKey)??null) as Cache|null
const baseline=shallowRef(restored?.baseline??newState(today)),base=ref(restored?.base??null)
let generation=restored?.generation??0
const { alive, capture } = useCommandSession()
let original=restored?.original??null,timer:ReturnType<typeof setTimeout>|undefined
const input=reactive({...inputFor(baseline.value),...restored?.input})
const baselineDate=computed(()=>baseline.value.as_of)
const accounts=useCashAccounts(props.transport,false),paymentActive=ref(false)
const ready=ref(false),dirty=ref(restored!==null),busy=ref(false),uncertain=ref(original!==null),conflict=ref(restored?.conflict??false),review=ref(restored?.review??false),saved=ref(false),message=ref(restored?.message??'')
if(original)unresolvedMutations.add(`finance-income:${original.key}`)
const page=useResource(async()=>{
  const result=await readFinancialState(props.transport)
  return {row:result.data===null?null:decode(result.data),generation:integer(result.data_generation),businessDate:result.business_date == null ? today : day(result.business_date),
    published:result.published_budget?record(result.published_budget):null,fixedExpense:result.monthly_fixed_expense_minor}
})
const businessDate=computed(()=>page.value.value?.businessDate??today)
const salaryIncluded=computed(()=>baseline.value.salary_in_balance===true&&baseline.value.salary_balance_month===businessDate.value.slice(0,7))
const salaryAccountName=computed(()=>accounts.value.value?.accounts.find(row=>row.id===baseline.value.salary_cash_position_id)?.name)
const validation=computed(()=>{
  try{day(input.asOf)}catch{return '请填写有效资料日期；草稿已保留，尚未保存。'}
  if(input.asOf>today)return '资料日期不能晚于北京时间今天。'
  if(baselineDate.value<=today&&input.asOf<baselineDate.value)return '资料日期不能早于当前设置；草稿已保留，尚未保存。'
  const amount=input.salary.trim()
  if(amount&&!/^\d+(\.\d{1,2})?$/.test(amount))return '金额最多两位小数，且不能为负数；草稿已保留，尚未保存。'
  if(amount){try{parseMinor(amount)}catch{return '金额超出输入范围，草稿已保留。'}}
  if(input.salaryDay!==''&&!/^(?:[1-9]|[12]\d|3[01])$/.test(input.salaryDay))return '每月发薪日须为 1–31；草稿已保留，尚未保存。'
  return ''
})
const status=computed(()=>busy.value?'收入假设保存中…':uncertain.value?'收入假设保存结果待确认':!ready.value?'收入假设尚未读取':conflict.value?'收入假设版本已变化，草稿已保留':validation.value&&dirty.value?'收入假设需检查输入':review.value?'收入假设草稿待核对后重试':dirty.value?'收入假设尚未保存':saved.value?'收入假设已自动保存':'收入假设已读取')
watch(status,value=>{if(alive())emit('assumptionStatus',value)},{immediate:true})
const published=computed(()=>{
  const result=page.value.value
  return result && result.published?.month === result.businessDate.slice(0,7) ? result.published : null
})
const payday = computed(() => {
  const date = page.value.value?.businessDate
  const dayOfMonth = Number(input.salaryDay)
  if (!date || !Number.isInteger(dayOfMonth) || dayOfMonth < 1 || dayOfMonth > 31) return '待核验'
  const year=Number(date.slice(0,4)), month=Number(date.slice(5,7))
  return month+' 月 '+Math.min(dayOfMonth,new Date(year,month,0).getDate())+' 日'
})
const fixedExpenseText=computed(()=>{try{const value=nullable(readMinor)(page.value.value?.fixedExpense);return value===null?'待核验':displayMoney(showMinor(value))+' 元 / 月'}catch{return '待核验'}})
function publishedMoney(key: string) {
  try {
    const value = nullable(readMinor)(published.value?.[key])
    return value === null ? '待核验' : displayMoney(showMinor(value)) + ' 元'
  } catch { return '待核验' }
}
const plannedSurplus=computed(()=>{
  const row=published.value
  if(!row||!input.salary.trim()||row.total_minor==null||row.remaining_dca_minor==null)return '待核验'
  try{return displayMoney(showMinor(BigInt(parseMinor(input.salary.trim()))-BigInt(readMinor(row.total_minor))-BigInt(readMinor(row.remaining_dca_minor))))+' 元'}
  catch{return '待核验'}
})
function persist(){
  if(api.state.sessionEpoch!==mountedEpoch)return
  if(!dirty.value&&!original){draftMemory.delete(memoryKey);return}
  draftMemory.set(memoryKey,copy({input:{...input},baseline:baseline.value,base:base.value,generation,original,conflict:conflict.value,review:review.value,message:message.value} satisfies Cache))
}
function schedule(){
  clearTimeout(timer)
  if(alive()&&ready.value&&dirty.value&&!busy.value&&!uncertain.value&&!conflict.value&&!review.value&&!validation.value&&!page.error.value)timer=setTimeout(save,900)
}
function changed(){dirty.value=true;saved.value=false;message.value='';persist();schedule()}
watch(()=>page.value.value,value=>{
  if(!value)return
  ready.value=true
  if(!dirty.value){
    // A kept-alive page has just read the current revision again.
    if(saved.value){saved.value=false;message.value=''}
    baseline.value=copy(value.row?.payload??newState(today))
    base.value=value.row?.id??null
    generation=value.generation
    Object.assign(input,inputFor(baseline.value))
  }
  else if(!original){
    if(base.value!==(value.row?.id??null))conflict.value=true
    else{baseline.value=copy(value.row?.payload??newState(today));generation=value.generation}
    persist();schedule()
  }
})
watch(()=>api.state.sessionEpoch,()=>{
  hide()
  clearTimeout(timer)
  if(original&&!draftMemory.has(memoryKey))unresolvedMutations.delete(`finance-income:${original.key}`)
  original=null;ready.value=false;dirty.value=false;uncertain.value=false;conflict.value=false;review.value=false;saved.value=false
  baseline.value=newState(today);base.value=null
  Object.assign(input,inputFor(newState(today)));message.value='登录状态已变化，请离开本页后重新读取。'
},{flush:'sync'})
onBeforeUnmount(()=>{clearTimeout(timer);persist()})
function candidate():Payload{
  return normalizedFinancialPayload({...copy(baseline.value),as_of:input.asOf,salary_minor:input.salary.trim()===''?null:parseMinor(input.salary.trim()),salary_day:input.salaryDay===''?null:Number(input.salaryDay),
    ...(input.salaryAccount!==null||baseline.value.salary_cash_position_id!==undefined?{salary_cash_position_id:input.salaryAccount}:{})})
}
async function send(intent:Intent){
  if(busy.value||!alive())return
  hide()
  busy.value=true;message.value='';original=intent;uncertain.value=true
  const current = capture()
  unresolvedMutations.add(`finance-income:${intent.key}`);persist()
  try{
    const result=record(await sendCommand(props.transport, financialStatePath, { key: intent.key, body: copy(intent.body) }))
    if(!current())return
    const resultRow=decode(result.data),nextGeneration=integer(result.data_generation)
    await verifySavedFinancialPayload(intent.body.payload, resultRow, () => props.transport.request(financialStatePath))
    if(!current())return
    baseline.value=copy(resultRow.payload);base.value=resultRow.id;generation=nextGeneration;Object.assign(input,inputFor(baseline.value))
    original=null;dirty.value=false;uncertain.value=false;conflict.value=false;review.value=false;saved.value=true
    unresolvedMutations.delete(`finance-income:${intent.key}`);persist()
    message.value='收入假设已自动保存；实际余额和持仓未改动。';emit('saved')
  }catch(cause){
    if(!current())return
    if(editableRejection(cause)){
      original=null;uncertain.value=false;unresolvedMutations.delete(`finance-income:${intent.key}`)
      conflict.value=cause.status===409;review.value=!conflict.value
      message.value=conflict.value?'资料版本已变化，草稿已保留；请刷新基线并核对后重试。':'输入未通过服务端校验，草稿已保留；请检查后重试。'
    }else{uncertain.value=true;message.value=problem(cause)+' 保存结果待确认，原请求和草稿已保留；请按原请求重试。'}
    persist()
  }finally{busy.value=false}
}
async function save(){
  if(!ready.value||!dirty.value||busy.value||uncertain.value||conflict.value||review.value||validation.value)return
  await send({key:crypto.randomUUID(),body:{payload:candidate(),base_revision:base.value,base_generation:generation}})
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
  baseline.value=copy(current.row?.payload??newState(today));base.value=current.row?.id??null;generation=current.generation
  conflict.value=false;review.value=true;message.value='已更新版本基线，收入草稿已保留；请核对收入和资料日期后重试。';persist()
}
watch(paymentActive, active => { if (!active) hide() })
function paymentSaved(generation?:number){
  hide()
  message.value=''
  emit('saved',generation)
  void page.refresh()
}
</script>

<template>
  <section class="common-card income-assumptions" @focusout="leave">
    <h2>收支预测假设</h2>
    <button v-if="privacyMode" type="button" :aria-pressed="revealed" @click="revealed=!revealed">{{ revealed ? '隐藏金额' : '临时显示金额' }}</button>
    <p v-if="page.error.value" role="alert">{{ page.error.value }}</p>
    <p role="status" data-income-status class="visually-hidden">{{ status }}</p>
    <p v-if="message" :role="uncertain||conflict?'alert':undefined">{{ message }}</p>
    <div class="income-scenario">
      <fieldset :disabled="!ready||busy||uncertain||page.busy.value||paymentActive">
        <div class="income-fields">
          <label>预计月工资（元）<span v-if="masked">****</span><input v-else v-model="input.salary" inputmode="decimal" :aria-invalid="dirty&&!!validation" aria-describedby="income-input-error" @input="changed"></label>
          <label>每月发薪日 <input v-model="input.salaryDay" type="number" min="1" max="31" :aria-invalid="dirty&&!!validation" aria-describedby="income-input-error" @input="changed"></label>
          <label>资料日期 <input v-model="input.asOf" type="date" :max="today" @input="changed"></label>
          <CashAccountSelect v-model="input.salaryAccount" label="入账现金账户" empty="不绑定现金账户"
            :accounts="accounts.value.value?.accounts ?? []" @update:model-value="changed" @focusin="accounts.ensure" />
        </div>
        <p v-if="accounts.error.value" role="status">现金账户读取失败。<button type="button" @click="accounts.refresh()">重试读取</button></p>
        <p v-if="dirty&&validation" id="income-input-error" role="alert">{{ validation }}</p>
        <div class="expense-source">本月固定生活开支 <strong>{{ fixedExpenseText }}</strong> <a :href="expensePath" @click="openExpense">查看固定支出明细</a></div>
      </fieldset>
      <section class="income-summary" aria-label="本月收支预测"><h3>本月收支预测</h3><dl>
        <div><dt>计划发薪日</dt><dd>{{ payday }} · {{ published?.salary_in_balance===true?'已到账并计入余额':published?.salary_in_balance===false?'预计，尚未到账':'到账状态待核验' }}</dd></div>
        <div><dt>预计工资</dt><dd>{{ input.salary ? displayMoney(input.salary) + ' 元' : '待核验' }}</dd></div>
        <div><dt>月初预留生活开支</dt><dd>{{ publishedMoney('total_minor') }}</dd></div>
        <div><dt>剩余计划定投</dt><dd>{{ publishedMoney('remaining_dca_minor') }}</dd></div>
        <div><dt>预计本月收支结余</dt><dd>{{ plannedSurplus }}</dd></div>
      </dl><small>预计工资减月初固定生活开支及剩余计划定投。</small></section>
    </div>
    <KeepAlive>
    <PaymentConfirmation v-if="base && !masked" :payment="{ kind:'salary' }" :transport="transport" :base="base" :date="businessDate"
      :account="baseline.salary_cash_position_id ?? null" :suggested="minor(baseline.salary_minor)"
      :disabled="!baseline.salary_cash_position_id||salaryIncluded||dirty||busy||uncertain||page.busy.value||!!page.error.value"
      @saved="paymentSaved" @reload="page.refresh" @active="paymentActive=$event" />
    </KeepAlive>
    <p v-if="salaryIncluded" role="status">本月工资已计入余额<template v-if="salaryAccountName"> · {{ salaryAccountName }}</template>。</p>
    <small v-else-if="base && !baseline.salary_cash_position_id && !dirty">确认工资入账前，请先设置入账现金账户。</small>
    <button v-if="conflict&&!uncertain" data-test="rebase-finance" type="button" :disabled="busy||page.busy.value" @click="rebase">刷新基线并保留收入草稿</button>
    <button v-if="uncertain||review" data-test="retry-income" type="button" :disabled="busy||page.busy.value||(!uncertain&&!!validation)" @click="retry">{{ uncertain?'按原请求重试':'已核对，重试保存收入草稿' }}</button>
  </section>
</template>

<style scoped>
.income-assumptions { min-width:0; background:var(--pam-glass-inset); border:1px solid var(--pam-border-soft); border-radius:var(--pam-radius); box-shadow:var(--pam-glass-rim); padding:clamp(12px, 2vw, 18px); }
.income-assumptions h2,.income-summary h3 { margin:0;font-size:16px; }
.income-summary h3 {font-size:14px;}
.income-scenario {display:grid;grid-template-columns:minmax(0,1.1fr) minmax(200px,1fr);gap:20px;margin-top:13px;align-items:start;}
.income-assumptions fieldset {border:0;padding:0;min-width:0;margin:0;}
.income-fields {display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,150px),1fr));gap:10px;}
.income-fields label {display:grid;gap:5px;color:var(--pam-muted);font-size:12px;min-width:0;}
.income-fields input,.income-fields :deep(select) {box-sizing:border-box;min-width:0;width:100%;min-height:40px;border:1px solid var(--pam-glass-border);border-radius:var(--pam-control-radius);padding:7px 8px;background:var(--pam-input-bg);color:var(--pam-ink);font-size:14px;font-variant-numeric:tabular-nums;}
.income-fields input:focus {border-color:var(--pam-focus);outline:2px solid var(--pam-focus);outline-offset:2px;}
.income-fields input[aria-invalid=true] {border-color:var(--pam-danger);}
.income-assumptions button[data-test="retry-income"]:enabled {background:var(--pam-accent);color:var(--pam-on-accent);border-color:var(--pam-accent);}
.expense-source {display:flex;flex-wrap:wrap;align-items:baseline;gap:5px 12px;border-top:1px solid var(--pam-border);padding-top:10px;margin-top:12px;font-size:12px;}
.expense-source a {margin-left:auto;color:var(--pam-link);}
.income-summary {min-width:0;border:1px solid var(--pam-border-soft);border-radius:var(--pam-control-radius);background:var(--pam-glass-inset);padding:11px 14px;}
.income-summary dl {margin:8px 0 0;}.income-summary dl>div {display:flex;justify-content:space-between;gap:10px;padding:6px 0;border-bottom:1px solid var(--pam-border-soft);}
.income-summary dd {margin:0;text-align:right;font-variant-numeric:tabular-nums;}
@media(max-width:800px){.income-scenario{grid-template-columns:minmax(0,1fr)}}
@media (pointer: coarse) { .income-fields input, .income-fields :deep(select) { min-height: 44px; } }
@media (max-width: 650px) { .income-fields input, .income-fields :deep(select) { min-height: 44px; font-size: 16px; } }
</style>
