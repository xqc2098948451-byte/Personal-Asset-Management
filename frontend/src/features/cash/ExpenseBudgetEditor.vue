<script setup lang="ts">
import { computed, nextTick, onMounted, ref, useId } from 'vue'
import { copyDraft, editableRejection, sendCommand } from '../commands/intent'
import { useCommandSession } from '../commands/session'
import { api, draftMemory, unresolvedMutations } from '../../api/client'
import { day,integer,list,record,text } from '../read/decode'
import type { ReadTransport } from '../read/resource'
import { formatError } from '../read/error-messages'
import '../manual/manual.css'
import { financialStatePath,readFinancialState,type FinancialIntent as Intent,convertMinorToCny,expenseBudget,expensePeriod,expenseReceipt,fxRate,newState,parseMinor,payloadDecoder,showMinor } from '../finance/contracts'
import { expensePaymentStatus,expenseStatusLabel,parseMoneyInput } from './recurring-expenses'
import CashAccountSelect from './CashAccountSelect.vue'
import { useCashAccounts } from './accounts'
import PaymentConfirmation from '../finance/PaymentConfirmation.vue'
const props=defineProps<{transport:ReadTransport}>()
const emit=defineEmits<{saved:[generation?:number]}>()
type Item={id:string;name:string;amount:string;expense_event_ids:string[];calibration_event_id:string|null;paid:string;
  cadence:ExpenseItem['cadence'];currency:ExpenseItem['currency'];due_month:number|null;settled:boolean;updateReference:boolean;
  cash_position_id?:string|null}
type StoredDraft={item:Item;base:string|null;generation:number}
type ExpenseItem=ReturnType<typeof expenseBudget>['items'][number]
type SavedItem=NonNullable<ReturnType<typeof payloadDecoder>['expense_budget']>['items'][number]
type ListedItem=Pick<ExpenseItem,'id'|'name'|'amount_minor'> & Partial<Pick<ExpenseItem,'cadence'|'currency'|'due_month'|'original_amount_minor'>>
type Selection={kind:'add'} | {kind:'edit'|'delete';month:string;item:ListedItem}
const cache='monthly-expense-budget'
const pending=ref<Intent|null>((draftMemory.get(cache) as Intent|undefined)??null)
const open=ref(!!pending.value),busy=ref(false),ready=ref(false),conflict=ref(false)
const message=ref(pending.value?'保存结果待核对，请按原请求重试。':'')
const item=ref<Item|null>(null),receipts=ref<ReturnType<typeof expenseReceipt>[]>([]),month=ref('')
const accounts=useCashAccounts(props.transport,false),paymentActive=ref(false)
const businessDate=ref('')
const fx=ref<ReturnType<typeof fxRate>>(null)
const savedItem=ref<ExpenseItem|null>(null)
const paymentDefault=computed(()=>{
  const saved=savedItem.value
  if(!saved)return ''
  const active=currentPeriod(saved)
  if(active.expense_event_ids.length||active.calibration_event_id)return ''
  const converted=convertMinorToCny(saved.original_amount_minor,saved.currency,fx.value?.rate)
  return converted===null?'':showMinor(converted)
})
const evidencePeriod=computed(()=>item.value?expensePeriod(item.value.cadence,month.value):'')
const eligibleReceipts=computed(()=>receipts.value.filter(receipt=>receipt.date.startsWith(evidencePeriod.value)))
const annualStatus=computed(()=>{
  const draft=item.value
  if(!draft||draft.cadence!=='ANNUAL'||draft.due_month===null)return ''
  return expenseStatusLabel(draft,expensePaymentStatus(draft,month.value,draft.settled,0n))
})
const cnyPreview=computed(()=>{
  const draft=item.value, original=draft?parseMoneyInput(draft.amount):null
  return draft&&original!==null?convertMinorToCny(original,draft.currency,fx.value?.rate):null
})
const canUpdateReference=computed(()=>{
  const draft=item.value, actual=draft?parseMoneyInput(draft.paid):null
  return !!draft?.calibration_event_id && draft.currency==='CNY' && draft.settled &&
    actual!==null && actual>0n && cnyPreview.value!==null && actual!==cnyPreview.value
})
function changeCadence() {
  const draft=item.value
  if(!draft)return
  Object.assign(draft,{ due_month:null,settled:false,paid:'0',calibration_event_id:null,expense_event_ids:[],updateReference:false })
}
const editorId = useId()
const dialog = ref<HTMLDialogElement | null>(null)
const edited = ref(false)
const retainedDraft = ref(false)
let startedOutside = false
const selection=ref<Selection>({kind:'add'})
const mode=computed(()=>selection.value.kind)
const draftKey=computed(()=>{
  const action=selection.value
  return `${cache}:draft:${month.value}:${action.kind==='add'?'new':action.item.id}`
})
const title=computed(()=>pending.value&&!ready.value?'保存当月固定支出':{
  add:'添加固定支出', edit:'编辑固定支出', delete:'删除固定支出',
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
  open.value = paymentActive.value = false
}
function dismissEditor() {
  if (busy.value || pending.value) return
  const draft = item.value
  if (draft && edited.value && epoch === api.state.sessionEpoch) {
    const previous = draftMemory.get(draftKey.value) as StoredDraft | undefined
    const basis = previous ? { base: previous.base, generation: previous.generation } : { base:base.value, generation }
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
  if (paymentActive.value) { dismissEditor(); return }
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
let baseline:ReturnType<typeof payloadDecoder>,generation=0
const base=ref<string|null>(null)
const currentItems=ref<ExpenseItem[]>([])
let storedItems:SavedItem[]=[]
function currentPeriod(item: ExpenseItem) {
  if(item.paid_period===expensePeriod(item.cadence,month.value))return item
  return {...item,paid_period:null,settled:false,expense_event_ids:[],calibrated_paid_minor:0,calibration_event_id:null}
}
function saveFields({ paid_minor:_paid, remaining_minor:_remaining, status:_status, fx_missing:_missing, ...item }: ExpenseItem) {
  return item
}
const epoch=api.state.sessionEpoch
const currentSession = useCommandSession().capture(epoch)
async function load(restoreDraft=false){
  busy.value=true;ready.value=false;conflict.value=false;message.value=''
  retainedDraft.value=false
  item.value=null;savedItem.value=null;receipts.value=[];month.value='';fx.value=null
  try{
    const r=await readFinancialState(props.transport)
    if(!currentSession())return
    const today=day(r.business_date),row=r.data===null?null:record(r.data)
    businessDate.value=today
    month.value=today.slice(0,7);baseline=row?payloadDecoder(row.payload):newState(today)
    baseline.as_of=baseline.as_of>today?baseline.as_of:today
    generation=integer(r.data_generation);base.value=row?text(row.id):null
    receipts.value=r.expense_evidence===undefined?[]:list(expenseReceipt)(r.expense_evidence)
    fx.value=fxRate(r.fx_rate)
    const budget=baseline.expense_budget
    storedItems=budget&&budget.month<=month.value?budget.items:[]
    currentItems.value=budget&&budget.month<=month.value?expenseBudget(budget).items:[]
    const target=selection.value
    if(target.kind==='add'){
      item.value={id:crypto.randomUUID(),name:'',amount:'',paid:'0',expense_event_ids:[],calibration_event_id:null,
        cadence:'MONTHLY',currency:'CNY',due_month:null,settled:false,updateReference:false}
    }else{
      const current=currentItems.value.find(i=>i.id===target.item.id)
      if(target.month!==month.value||!current||current.name!==target.item.name||
        BigInt(current.amount_minor)!==BigInt(target.item.amount_minor)||
        (['cadence','currency','due_month'] as const).some(key=>key in target.item&&target.item[key]!==current[key])||
        (target.item.original_amount_minor!==undefined&&BigInt(current.original_amount_minor)!==BigInt(target.item.original_amount_minor))){
        message.value='该支出已变更。请返回列表重新读取。';return
      }
      savedItem.value=current
      const active=currentPeriod(current)
      item.value={id:active.id,name:active.name,amount:showMinor(active.original_amount_minor),paid:showMinor(active.calibrated_paid_minor),
        calibration_event_id:active.calibration_event_id,expense_event_ids:[...active.expense_event_ids],
        cadence:active.cadence,currency:active.currency,due_month:active.due_month,settled:active.settled,updateReference:false,
        cash_position_id:active.cash_position_id}
    }
    if(target.kind!=='delete'){
      const draft=restoreDraft ? draftMemory.get(draftKey.value) as StoredDraft|undefined : undefined
      if(draft){
        retainedDraft.value=true
        item.value={...draft.item,expense_event_ids:[...draft.item.expense_event_ids]}
        conflict.value=draft.base!==base.value||draft.generation!==generation
        if(conflict.value)message.value='资料版本已更新。请核对保留的草稿，刷新基线后重新录入。'
      }else if(!restoreDraft){draftMemory.delete(draftKey.value);edited.value=false}
    }
    ready.value=true
  }catch(cause){message.value=formatError(cause)}finally{busy.value=false}
  await nextTick()
  const focusTarget={add:'input[maxlength]',edit:'[data-expense-amount]',delete:'[data-expense-back]'}[mode.value]
  if(ready.value)dialog.value?.querySelector<HTMLElement>(focusTarget)?.focus()
}
async function save(){
  if(busy.value||paymentActive.value||epoch!==api.state.sessionEpoch)return
  try{
    if(!pending.value){
      if(!ready.value||conflict.value||!item.value)return
      const draft=item.value
      let items:SavedItem[]=currentItems.value.map((item,index)=>{
        const raw=storedItems[index]!
        return !('cadence' in raw)&&baseline.expense_budget?.month===month.value ? raw : saveFields(currentPeriod(item))
      })
      if(mode.value==='delete'){
        items=items.filter(i=>i.id!==draft.id)
      }else{
        const original=parseMinor(draft.amount.trim())
        const previous=savedItem.value
        const reference=cnyPreview.value??(previous?.currency==='USD'&&draft.currency==='USD'&&
          BigInt(original)===BigInt(previous.original_amount_minor)?BigInt(previous.amount_minor):null)
        if(reference===null){message.value='美元中间价尚未采集，暂无法保存新设或变更的美元金额。';return 'invalid-draft'}
        const paid=draft.calibration_event_id?parseMinor(draft.paid.trim()):0
        const finalReference=draft.updateReference&&canUpdateReference.value?BigInt(paid):reference
        const updated={id:draft.id,name:draft.name.trim(),cadence:draft.cadence,currency:draft.currency,
          due_month:draft.cadence==='ANNUAL'?draft.due_month:null,
          original_amount_minor:draft.currency==='CNY'?parseMinor(showMinor(finalReference)):original,
          amount_minor:parseMinor(showMinor(finalReference)),
          ...(draft.cash_position_id===undefined?{}:{cash_position_id:draft.cash_position_id}),
          settled:draft.settled,paid_period:draft.settled||draft.calibration_event_id||draft.expense_event_ids.length?evidencePeriod.value:null,
          calibrated_paid_minor:paid,calibration_event_id:draft.calibration_event_id,expense_event_ids:draft.expense_event_ids}
        if(!updated.name||(updated.cadence==='ANNUAL'&&(!updated.due_month||updated.due_month<1||updated.due_month>12)))throw new Error()
        items=mode.value==='add'?[...items,updated]:items.map(i=>i.id===updated.id?updated:i)
      }
      const payload=payloadDecoder({...baseline,expense_budget:{month:month.value,items}})
      const intent={key:crypto.randomUUID(),body:{payload,base_revision:base.value,base_generation:generation}}
      pending.value=intent;draftMemory.set(cache,copyDraft(intent));unresolvedMutations.add(intent.key)
      draftMemory.delete(draftKey.value)
    }
  }catch{message.value='请核对项目名称、金额和已扣支出的余额校对依据。';return 'invalid-draft'}
  busy.value=true
  const intent=pending.value!
  try{
    const r=record(await sendCommand(props.transport, financialStatePath, copyDraft(intent)))
    if(!currentSession())return
    const saved=payloadDecoder(record(r.data).payload)
    if(JSON.stringify(saved.expense_budget)!==JSON.stringify(payloadDecoder(intent.body.payload).expense_budget))throw new Error()
    pending.value=null;draftMemory.delete(cache);unresolvedMutations.delete(intent.key);closeEditor()
    message.value='已保存当月预算，下一估值批次发布后更新。';emit('saved')
  }catch(e){
    if(!currentSession())return
    if(editableRejection(e)){
      unresolvedMutations.delete(intent.key);draftMemory.delete(cache);pending.value=null;conflict.value=e.status===409
      message.value=formatError(e)
    }else message.value=formatError(e, '保存结果待核对，请按原请求重试')
  }finally{busy.value=false}
}
function paymentSaved(generation:number|undefined,status:string){
  closeEditor()
  message.value=status
  emit('saved',generation)
}
</script>
<template><button type="button" @click="start({kind:'add'})">{{ pending ? '继续核对固定支出保存结果' : '＋ 添加支出' }}</button>
<dialog v-if="open" ref="dialog" class="asset-form-modal budget-dialog pam-overlay pam-overlay--sm" :aria-label="title" @mousedown="startedOutside = outside($event)" @click.self="saveOnBackdrop" @cancel.prevent="dismissEditor">
<span class="pam-overlay__grabber" aria-hidden="true"></span>
<div class="pam-overlay__body">
<p v-if="message" role="status">{{ message }}</p>
<form :id="editorId" v-show="!paymentActive" class="asset-form-panel" @submit.prevent="save" @input="markEdited" @change="markEdited">
  <p v-if="item&&removalTarget">从固定支出中删除「{{ removalTarget.name }}」？<template v-if="currentItems.length===1">确认后固定支出列表为空。</template></p>
  <fieldset v-else-if="item" class="asset-form-fields pam-form-grid" :aria-label="month + ' 固定支出'" :disabled="busy||!!pending||!ready">
    <label>周期<select v-model="item.cadence" data-expense-cadence @change="changeCadence">
      <option value="MONTHLY">每月</option><option value="ANNUAL">每年</option>
    </select></label>
    <label>币种<select v-model="item.currency" data-expense-currency>
      <option value="CNY">人民币</option><option value="USD">美元</option>
    </select></label>
    <label v-if="item.cadence==='ANNUAL'" class="pam-field--full">预计支付月份<select v-model="item.due_month" data-expense-due-month required>
      <option :value="null" disabled>请选择</option><option v-for="n in 12" :key="n" :value="n">{{ n }} 月</option>
    </select></label>
    <label class="pam-field--full">支出项目<input v-model="item.name" placeholder="如 房租、水电" maxlength="80" required></label>
    <label>{{ item.currency==='USD'?'美元（USD）':'人民币（元）' }}
      <input v-model="item.amount" data-expense-amount placeholder="如 3500.00" inputmode="decimal" required>
      <small v-if="item.currency==='USD'" class="expense-hint" role="status">
        {{ fx ? (cnyPreview===null?'输入金额后显示折算参考':'CFETS 约合人民币 ¥'+showMinor(cnyPreview)) : 'CFETS 美元中间价尚未采集' }}
      </small>
    </label>
    <CashAccountSelect :model-value="item.cash_position_id ?? null" label="扣款现金账户" empty="不绑定现金账户"
      :accounts="accounts.value.value?.accounts ?? []" @update:model-value="item.cash_position_id=$event;markEdited()" @focusin="accounts.ensure" />
    <p v-if="accounts.error.value" role="status">现金账户读取失败。<button type="button" @click="accounts.refresh()">重试读取</button></p>
    <p v-if="annualStatus" class="expense-hint">{{ month.slice(0,4) }} 年付款状态 · {{ annualStatus }}</p>
    <details class="pam-disclosure">
      <summary>已扣支出依据</summary>
      <label class="expense-check"><input v-model="item.settled" type="checkbox" data-expense-settled>已结清</label>
      <label v-if="item.expense_event_ids.length||eligibleReceipts.some(r=>r.kind==='EXPENSE')">已记账支出<select v-model="item.expense_event_ids" multiple>
        <option v-for="id in item.expense_event_ids.filter(id=>!eligibleReceipts.some(r=>r.id===id))" :key="id" :value="id">已关联的早期支出凭证 · {{ id }}</option>
        <option v-for="r in eligibleReceipts.filter(v=>v.kind==='EXPENSE')" :key="r.id" :value="r.id">{{ r.date }} · {{ r.label||'支出' }} · {{ showMinor(r.amount_minor) }} 元</option>
      </select></label>
      <label>余额校对依据<select v-model="item.calibration_event_id"><option :value="null">未确认已扣</option>
        <option v-if="item.calibration_event_id&&!eligibleReceipts.some(r=>r.id===item?.calibration_event_id)" :value="item.calibration_event_id">已关联的早期余额校对</option>
        <option v-for="r in eligibleReceipts.filter(v=>v.kind!=='EXPENSE')" :key="r.id" :value="r.id">{{ r.date }} · {{ r.label||'余额校对' }} · {{ showMinor(r.amount_minor) }} 元</option>
      </select></label>
      <label v-if="item.calibration_event_id">截至该次校对实际已付（人民币元）<input v-model="item.paid" data-expense-paid placeholder="如 1500.00" inputmode="decimal" required></label>
      <small v-else-if="item.settled" class="expense-hint">选择余额校对依据后可登记实际人民币付款金额。</small>
      <label v-if="canUpdateReference" class="expense-check"><input v-model="item.updateReference" type="checkbox">同步更新为后续参考金额</label>
    </details>
  </fieldset>
</form>
<PaymentConfirmation v-if="mode==='edit' && ready && savedItem && base" :key="savedItem.id" :transport="transport"
  :payment="{ kind:'fixed', id:savedItem.id }" :base="base" :date="businessDate" :account="savedItem.cash_position_id ?? null"
  :suggested="paymentDefault" :subject="savedItem.name" :disabled="busy||!!pending||conflict||edited||retainedDraft||currentPeriod(savedItem).settled"
  @active="paymentActive=$event" @saved="paymentSaved" @reload="load()" />
</div>
<footer v-show="!paymentActive" class="pam-overlay__footer">
<p v-if="ready && !pending && !conflict && mode !== 'delete' && !message" class="pam-overlay__hint">修改有效支出后，点击遮罩或“保存”将自动保存。</p>
<div class="pam-overlay__actions"><button class="pam-btn" :class="mode==='delete' ? 'pam-btn--danger' : 'pam-btn--primary'" :form="editorId" type="submit" :disabled="busy||(!pending&&(!ready||conflict))">{{ submitLabel }}</button>
<button v-if="!pending && mode==='delete'" class="pam-btn" data-expense-back type="button" :disabled="busy" @click="toggleRemoval('edit')">返回编辑</button>
<button v-else-if="!pending" class="pam-btn" data-expense-cancel type="button" :disabled="busy" @click="cancelEditor">取消并关闭</button>
<button v-if="!pending && mode==='edit' && ready && !conflict" type="button" class="expense-remove pam-btn pam-btn--danger-ghost" :disabled="busy" @click="toggleRemoval('delete')">删除支出</button>
<button v-if="!pending&&(conflict||!ready)" type="button" :disabled="busy" @click="load()">刷新基线</button></div>
</footer>
</dialog><p v-if="message && !open" role="status">{{ message }}</p></template>
<style scoped>
.budget-dialog details label { margin-block: 8px; }
.budget-dialog .expense-check { display: flex; align-items: center; gap: 8px; }
.budget-dialog input[type=checkbox] { width: auto; min-height: 0; }
.expense-hint { color: var(--pam-muted); font-variant-numeric: tabular-nums; margin: 0; }
</style>
