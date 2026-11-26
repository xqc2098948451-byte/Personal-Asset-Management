<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ApiError, api, draftMemory, unresolvedMutations } from '../../api/client'
import { day,integer,list,nullable,record,shape,text } from '../read/decode'
import type { ReadTransport } from '../read/resource'
import '../manual/manual.css'
import { expenseBudget,expenseItem,newState,readMinor,parseMinor,payloadDecoder,showMinor } from '../finance/contracts'
const props=defineProps<{transport:ReadTransport}>()
const emit=defineEmits<{saved:[]}>()
type Item={id:string;name:string;amount:string;expense_event_ids:string[];calibration_event_id:string|null;paid:string}
type StoredDraft={item:Item;base:string|null;generation:number}
type ExpenseItem=ReturnType<typeof expenseItem>
type ListedItem=Pick<ExpenseItem,'id'|'name'|'amount_minor'>
type Selection={kind:'add'} | {kind:'edit'|'delete';month:string;item:ListedItem}
type Intent={key:string;body:{base_revision:string|null;base_generation:number;payload:ReturnType<typeof payloadDecoder>}}
const receipt=shape({id:text,kind:text,date:day,label:nullable(text),amount_minor:readMinor})
const cache='monthly-expense-budget'
const pending=ref<Intent|null>((draftMemory.get(cache) as Intent|undefined)??null)
const open=ref(!!pending.value),busy=ref(false),ready=ref(false),conflict=ref(false)
const message=ref(pending.value?'保存结果待核对，请按原请求重试。':'')
const item=ref<Item|null>(null),receipts=ref<ReturnType<typeof receipt>[]>([]),month=ref('')
const dialog = ref<HTMLDialogElement | null>(null)
const edited = ref(false)
let startedOutside = false
const selection=ref<Selection>({kind:'add'})
const mode=computed(()=>selection.value.kind)
const draftKey=computed(()=>{
  const action=selection.value
  return `${cache}:draft:${month.value}:${action.kind==='add'?'new':action.item.id}`
})
const title=computed(()=>pending.value&&!ready.value?'保存当月固定支出':{
  add:'添加固定支出', edit:'编辑当月固定支出', delete:'删除当月固定支出',
}[mode.value])
const submitLabel=computed(()=>pending.value?'按原请求重试':mode.value==='delete'?'确认删除':'保存')
const removalTarget=computed(()=>selection.value.kind==='delete'?selection.value.item:null)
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
function dismissEditor() {
  if (busy.value || pending.value) return
  const draft = item.value
  if (draft && edited.value && epoch === api.state.sessionEpoch) {
    const previous = draftMemory.get(draftKey.value) as StoredDraft | undefined
    const basis = previous ? { base: previous.base, generation: previous.generation } : { base, generation }
    draftMemory.set(draftKey.value, { ...basis, item: { ...draft, expense_event_ids: [...draft.expense_event_ids] } })
  }
  closeEditor()
}
function cancelEditor() {
  if (busy.value || pending.value) return
  if (mode.value !== 'delete') draftMemory.delete(draftKey.value)
  closeEditor()
}
function markEdited() {
  edited.value = true
  if (!conflict.value) message.value = ''
}
function outside(event: MouseEvent) {
  if (!dialog.value || event.target !== dialog.value) return false
  const rect = dialog.value.getBoundingClientRect()
  return event.clientX < rect.left || event.clientX >= rect.right || event.clientY < rect.top || event.clientY >= rect.bottom
}
async function saveOnBackdrop(event: MouseEvent) {
  const startedHere = startedOutside || event.detail === 0
  startedOutside = false
  if (!startedHere || !outside(event) || busy.value) return
  if (pending.value) { closeEditor(); return }
  if (mode.value === 'delete' || !edited.value || !ready.value || message.value
      || !dialog.value?.querySelector('form')?.checkValidity()) {
    dismissEditor()
    return
  }
  if (await save() === 'invalid-draft') dismissEditor()
}
async function start(action: Selection) {
  if (open.value) return
  if (pending.value) {
    open.value = true
    await nextTick()
    showDialog()
    return
  }
  selection.value = action
  edited.value = false
  open.value = true
  const reading = load(true)
  await nextTick()
  showDialog()
  await reading
}
function edit(month:string,item:ListedItem) { return start({kind:'edit',month,item}) }
async function toggleRemoval(kind: 'edit' | 'delete') {
  const target = selection.value
  if (target.kind === 'add' || busy.value || pending.value || (kind === 'delete' && (!ready.value || conflict.value))) return
  selection.value = { ...target, kind }
  await nextTick()
  dialog.value?.querySelector<HTMLElement>(kind === 'delete' ? '[data-expense-back]' : '[data-expense-amount]')?.focus()
}
defineExpose({ edit })
let baseline:ReturnType<typeof payloadDecoder>,base:string|null=null,generation=0
let currentItems:ExpenseItem[]=[]
const epoch=api.state.sessionEpoch
let alive=true
onBeforeUnmount(()=>{alive=false})
async function load(restoreDraft=false){
  busy.value=true;ready.value=false;conflict.value=false;message.value=''
  item.value=null;receipts.value=[];month.value=''
  try{
    const r=record(await props.transport.request('/api/v1/finance/state/'))
    if(!alive||epoch!==api.state.sessionEpoch)return
    const today=day(r.business_date),row=r.data===null?null:record(r.data)
    month.value=today.slice(0,7);baseline=row?payloadDecoder(row.payload):newState(today)
    baseline.as_of=baseline.as_of>today?baseline.as_of:today
    generation=integer(r.data_generation);base=row?text(row.id):null
    receipts.value=list(receipt)(r.expense_evidence)
    currentItems=baseline.expense_budget?.month===month.value?baseline.expense_budget.items:[]
    const target=selection.value
    if(target.kind==='add'){
      item.value={id:crypto.randomUUID(),name:'',amount:'',paid:'0',expense_event_ids:[],calibration_event_id:null}
    }else{
      const current=currentItems.find(i=>i.id===target.item.id)
      if(target.month!==month.value||!current||current.name!==target.item.name||
        BigInt(current.amount_minor)!==BigInt(target.item.amount_minor)){
        message.value='该支出已变更。请返回列表重新读取。';return
      }
      item.value={id:current.id,name:current.name,amount:showMinor(current.amount_minor),paid:showMinor(current.calibrated_paid_minor),
        calibration_event_id:current.calibration_event_id,expense_event_ids:[...current.expense_event_ids]}
    }
    if(target.kind!=='delete'){
      const draft=restoreDraft ? draftMemory.get(draftKey.value) as StoredDraft|undefined : undefined
      if(draft){
        item.value={...draft.item,expense_event_ids:[...draft.item.expense_event_ids]}
        conflict.value=draft.base!==base||draft.generation!==generation
        if(conflict.value)message.value='资料版本已更新。请核对保留的草稿，刷新基线后重新录入。'
      }else if(!restoreDraft){draftMemory.delete(draftKey.value);edited.value=false}
    }
    ready.value=true
  }catch{message.value='读取月度支出版本失败，请重新读取。'}finally{busy.value=false}
  await nextTick()
  const focusTarget={add:'input[maxlength]',edit:'[data-expense-amount]',delete:'[data-expense-back]'}[mode.value]
  if(ready.value)dialog.value?.querySelector<HTMLElement>(focusTarget)?.focus()
}
async function save(){
  if(busy.value||epoch!==api.state.sessionEpoch)return
  try{
    if(!pending.value){
      if(!ready.value||conflict.value||!item.value)return
      const draft=item.value
      let items:ExpenseItem[]
      if(mode.value==='delete'){
        items=currentItems.filter(i=>i.id!==draft.id)
      }else{
        const updated={id:draft.id,name:draft.name.trim(),amount_minor:parseMinor(draft.amount),
          calibrated_paid_minor:draft.calibration_event_id?parseMinor(draft.paid):0,
          calibration_event_id:draft.calibration_event_id,expense_event_ids:draft.expense_event_ids}
        if(!updated.name||BigInt(updated.calibrated_paid_minor)>BigInt(updated.amount_minor))throw new Error()
        items=mode.value==='add'?[...currentItems,updated]:currentItems.map(i=>i.id===updated.id?updated:i)
      }
      const budget=expenseBudget({month:month.value,items})
      const intent={key:crypto.randomUUID(),body:{payload:{...baseline,expense_budget:budget},base_revision:base,base_generation:generation}}
      pending.value=intent;draftMemory.set(cache,JSON.parse(JSON.stringify(intent)));unresolvedMutations.add(intent.key)
      draftMemory.delete(draftKey.value)
    }
  }catch{message.value='请核对项目名称、金额和已扣支出的余额校对依据。';return 'invalid-draft'}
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
      message.value=conflict.value?'版本已变更。刷新基线后请重新录入。':'支出明细或付款依据未通过校验。'
    }else message.value='保存结果待核对，请按原请求重试。'
  }finally{busy.value=false}
}
</script>
<template><button type="button" @click="start({kind:'add'})">{{ pending ? '继续核对固定支出保存结果' : '＋ 添加支出' }}</button>
<dialog v-if="open" ref="dialog" class="asset-form-sheet budget-dialog" :aria-label="title" @mousedown="startedOutside = outside($event)" @click.self="saveOnBackdrop" @cancel.prevent="dismissEditor">
<p v-if="message" role="status">{{ message }}</p>
<form class="asset-form-panel" @submit.prevent="save" @input="markEdited" @change="markEdited">
  <p v-if="item&&removalTarget">删除 {{ month }} 的「{{ removalTarget.name }}」（{{ showMinor(removalTarget.amount_minor) }} 元）？<template v-if="currentItems.length===1">确认后该月固定支出合计为零。</template></p>
  <fieldset v-else-if="item" class="asset-form-fields" :disabled="busy||!!pending||!ready">
    <legend>{{ month }} 固定支出</legend>
    <label>支出项目<input v-model="item.name" placeholder="如 房租、水电" maxlength="80" required></label>
    <label>本月金额（元）<input v-model="item.amount" data-expense-amount placeholder="如 3500.00" inputmode="decimal" required></label>
    <details>
      <summary>已扣支出依据</summary>
      <label v-if="receipts.some(r=>r.kind==='EXPENSE')">已记账支出<select v-model="item.expense_event_ids" multiple>
        <option v-for="r in receipts.filter(v=>v.kind==='EXPENSE')" :key="r.id" :value="r.id">{{ r.date }} · {{ r.label||'支出' }} · {{ showMinor(r.amount_minor) }} 元</option>
      </select></label>
      <label>余额校对依据<select v-model="item.calibration_event_id"><option :value="null">未确认已扣</option>
        <option v-for="r in receipts.filter(v=>v.kind!=='EXPENSE')" :key="r.id" :value="r.id">{{ r.date }} · {{ showMinor(r.amount_minor) }} 元</option>
      </select></label>
      <label v-if="item.calibration_event_id">截至该次校对已扣合计（元）<input v-model="item.paid" placeholder="如 1500.00" inputmode="decimal"></label>
    </details>
  </fieldset>
<div class="asset-form-actions"><button class="manual-primary" type="submit" :disabled="busy||(!pending&&(!ready||conflict))">{{ submitLabel }}</button>
<button v-if="!pending && mode==='delete'" data-expense-back type="button" :disabled="busy" @click="toggleRemoval('edit')">返回编辑</button>
<button v-else-if="!pending" data-expense-cancel type="button" :disabled="busy" @click="cancelEditor">取消</button>
<button v-if="!pending && mode==='edit' && ready && !conflict" type="button" class="expense-remove" :disabled="busy" @click="toggleRemoval('delete')">删除支出</button>
<button v-if="!pending&&(conflict||!ready)" type="button" :disabled="busy" @click="load()">刷新基线</button></div>
</form></dialog><p v-if="message && !open" role="status">{{ message }}</p></template>
<style scoped>
.budget-dialog::backdrop { background: var(--asset-form-overlay); }
.budget-dialog legend { margin-bottom: 12px; }
.budget-dialog details { grid-column: 1 / -1; }
.budget-dialog details label { margin-block: 8px; }
.budget-dialog .expense-remove { margin-inline-start: auto; color: var(--pam-danger); }
</style>
