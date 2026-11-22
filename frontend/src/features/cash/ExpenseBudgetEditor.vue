<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ApiError, api, draftMemory, unresolvedMutations } from '../../api/client'
import { day,integer,list,nullable,record,shape,text } from '../read/decode'
import type { ReadTransport } from '../read/resource'
import { expenseBudget,newState,readMinor,parseMinor,payloadDecoder,showMinor } from '../finance/contracts'
const props=defineProps<{transport:ReadTransport}>()
const emit=defineEmits<{saved:[]}>()
type Item={id:string;name:string;amount:string;expense_event_ids:string[];calibration_event_id:string|null;paid:string}
type Intent={key:string;body:{base_revision:string|null;base_generation:number;payload:ReturnType<typeof payloadDecoder>}}
const receipt=shape({id:text,kind:text,date:day,label:nullable(text),amount_minor:readMinor})
const cache='monthly-expense-budget'
const pending=ref<Intent|null>((draftMemory.get(cache) as Intent|undefined)??null)
const open=ref(!!pending.value),busy=ref(false),ready=ref(false),conflict=ref(false),message=ref('')
const items=ref<Item[]>([]),receipts=ref<ReturnType<typeof receipt>[]>([]),month=ref('')
const dialog = ref<HTMLDialogElement | null>(null)
const mode = ref<'add' | 'edit'>('edit')
function showDialog() {
  if (!dialog.value || dialog.value.open) return
  if (typeof dialog.value.showModal === 'function') dialog.value.showModal()
  else dialog.value.open = true
}
onMounted(() => { if (pending.value) showDialog() })
function closeEditor() {
  if (dialog.value?.open && typeof dialog.value.close === 'function') dialog.value.close()
  open.value = false
}
async function start(action: 'add' | 'edit') {
  if (open.value) return
  mode.value = action
  items.value = []
  receipts.value = []
  month.value = ''
  conflict.value = false
  ready.value = false
  open.value = true
  await nextTick()
  showDialog()
  await load()
}
function edit() { return start('edit') }
defineExpose({ edit })
let baseline:ReturnType<typeof payloadDecoder>,base:string|null=null,generation=0
const epoch=api.state.sessionEpoch
let alive=true
onBeforeUnmount(()=>{alive=false})
function add(){items.value.push({id:crypto.randomUUID(),name:'',amount:'',paid:'0',expense_event_ids:[],calibration_event_id:null})}
async function load(keep=false){
  open.value=true;busy.value=true;message.value=''
  try{
    const r=record(await props.transport.request('/api/v1/finance/state/'))
    if(!alive||epoch!==api.state.sessionEpoch)return
    const today=day(r.business_date),row=r.data===null?null:record(r.data)
    const budgetMonth=today.slice(0,7)
    if(keep&&month.value!==budgetMonth)throw new Error()
    month.value=budgetMonth;baseline=row?payloadDecoder(row.payload):newState(today)
    baseline.as_of=baseline.as_of>today?baseline.as_of:today
    generation=integer(r.data_generation);base=row?text(row.id):null
    receipts.value=list(receipt)(r.expense_evidence)
    if(!keep)items.value=(baseline.expense_budget?.month===month.value?baseline.expense_budget.items:[]).map(i=>({
      id:i.id,name:i.name,amount:showMinor(i.amount_minor),paid:showMinor(i.calibrated_paid_minor),
      calibration_event_id:i.calibration_event_id,expense_event_ids:[...i.expense_event_ids]}))
    if (!keep && mode.value === 'add') add()
    conflict.value=false;ready.value=true
  }catch{message.value='读取月度支出版本失败，请重新读取。'}finally{busy.value=false}
  await nextTick()
  if (ready.value && !keep) {
    const fields = dialog.value?.querySelectorAll<HTMLInputElement>('input[maxlength]')
    if (fields?.length) fields[mode.value === 'add' ? fields.length - 1 : 0]?.focus()
  }
}
async function save(){
  if(busy.value||epoch!==api.state.sessionEpoch)return
  try{
    if(!pending.value){
      if(!ready.value||conflict.value)return
      const budget=expenseBudget({month:month.value,items:items.value.map(i=>({
        id:i.id,name:i.name.trim(),amount_minor:parseMinor(i.amount),calibrated_paid_minor:i.calibration_event_id?parseMinor(i.paid):0,
        calibration_event_id:i.calibration_event_id,expense_event_ids:i.expense_event_ids}))})
      if(budget.items.some(i=>!i.name||BigInt(i.calibrated_paid_minor)>BigInt(i.amount_minor)||(BigInt(i.calibrated_paid_minor)>0n&&!i.calibration_event_id)))throw new Error()
      const intent={key:crypto.randomUUID(),body:{payload:{...baseline,expense_budget:budget},base_revision:base,base_generation:generation}}
      pending.value=intent;draftMemory.set(cache,JSON.parse(JSON.stringify(intent)));unresolvedMutations.add(intent.key)
    }
  }catch{message.value='请核对项目名称、金额和已扣支出的余额校对依据。';return}
  busy.value=true
  const intent=pending.value!
  try{
    const r=record(await props.transport.request('/api/v1/finance/state/',{method:'POST',body:JSON.parse(JSON.stringify(intent.body)),idempotencyKey:intent.key}))
    if(!alive||epoch!==api.state.sessionEpoch)return
    const saved=payloadDecoder(record(r.data).payload)
    if(JSON.stringify(saved.expense_budget)!==JSON.stringify(intent.body.payload.expense_budget))throw new Error()
    pending.value=null;draftMemory.delete(cache);unresolvedMutations.delete(intent.key);closeEditor()
    message.value='已保存当月预算，下一估值批次发布后更新。';emit('saved')
  }catch(e){
    if(!alive||epoch!==api.state.sessionEpoch)return
    if(e instanceof ApiError&&e.status>=400&&e.status<500&&!['IDEMPOTENCY_CONFLICT','INVALID_RESPONSE'].includes(e.code)){
      unresolvedMutations.delete(intent.key);draftMemory.delete(cache);pending.value=null;conflict.value=e.status===409
      message.value=conflict.value?'版本已变更，请刷新基线并核对草稿。':'支出明细或付款依据未通过校验。'
    }else message.value='保存结果待核对，请按原请求重试。'
  }finally{busy.value=false}
}
</script>
<template><button type="button" @click="start('add')">＋ 添加支出</button>
<dialog v-if="open" ref="dialog" class="budget-dialog" aria-labelledby="budget-dialog-title" @cancel="busy || pending ? $event.preventDefault() : closeEditor()">
<h2 id="budget-dialog-title">{{ mode === 'add' ? '添加固定支出' : '编辑当月固定支出' }}</h2>
<p v-if="message" role="status">{{ message }}</p>
<form @submit.prevent="save"><fieldset :disabled="busy||!!pending||!ready">
  <legend>{{ month }} 固定支出明细</legend>
  <div v-for="(item,index) in items" :key="item.id" class="common-card">
    <label>支出项目<input v-model="item.name" maxlength="80" required></label>
    <label>本月金额（元）<input v-model="item.amount" inputmode="decimal" required></label>
    <label v-if="receipts.some(r=>r.kind==='EXPENSE')">已记账支出<select v-model="item.expense_event_ids" multiple>
      <option v-for="r in receipts.filter(v=>v.kind==='EXPENSE')" :key="r.id" :value="r.id">{{ r.date }} · {{ r.label||'支出' }} · {{ showMinor(r.amount_minor) }} 元</option>
    </select></label>
    <label>余额校对依据<select v-model="item.calibration_event_id"><option :value="null">未确认已扣</option>
      <option v-for="r in receipts.filter(v=>v.kind!=='EXPENSE')" :key="r.id" :value="r.id">{{ r.date }} · {{ showMinor(r.amount_minor) }} 元</option>
    </select></label>
    <label v-if="item.calibration_event_id">截至该次校对已扣合计（元）<input v-model="item.paid" inputmode="decimal"></label>
    <button type="button" @click="items.splice(index,1)">移除项目</button>
  </div><button type="button" @click="add">添加固定支出</button>
</fieldset>
<p v-if="!items.length&&!pending">确认空明细将把该月固定支出记为零。</p>
<button type="submit" :disabled="busy||(!pending&&(!ready||conflict))">{{ pending?'按原请求重试':'确认当月明细' }}</button>
<button v-if="!pending" type="button" :disabled="busy" @click="closeEditor">取消</button>
<button v-if="!pending&&(conflict||!ready)" type="button" :disabled="busy" @click="load(ready)">刷新基线</button>
</form></dialog><p v-if="message && !open" role="status">{{ message }}</p></template>
<style scoped>
.budget-dialog { box-sizing:border-box; margin:0 0 0 auto; width:min(100%,490px); max-width:none; height:100dvh; max-height:none; padding:26px; overflow:auto; background:var(--pam-surface); color:var(--pam-text); border:0; border-left:1px solid var(--pam-border); border-radius:0; }
.budget-dialog::backdrop { background: rgb(30 38 32 / 32%); }
.budget-dialog h2 { margin: 0 0 14px; font-size: 18px; }
.budget-dialog fieldset { min-width: 0; border: 0; margin: 0 0 12px; padding: 0; }
.budget-dialog label { display: grid; gap: 4px; }
.budget-dialog .common-card { display: grid; gap: 8px; margin: 10px 0; }
.budget-dialog :is(input, select) { width: 100%; min-width: 0; }
.budget-dialog button { margin: 3px; }
</style>
