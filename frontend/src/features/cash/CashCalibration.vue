<script setup lang="ts">
import { isAndroid } from '../mobile/android'
import { privacyMode, useAmountReveal } from '../theme/privacy'
import { computed,nextTick,reactive,ref,toRef,watch,useId } from 'vue'
import { editableRejection, sendCommand } from '../commands/intent'
import { useCommandSession } from '../commands/session'
import CommandDrawer from '../commands/CommandDrawer.vue'
import TableHead from '../../components/TableHead.vue'
import { api,ApiError,draftMemory,unresolvedMutations } from '../../api/client'
import type { ReadTransport } from '../read/resource'
import { useResource } from '../read/resource'
import { formatError } from '../read/error-messages'
import { record,text,integer,day } from '../read/decode'
import { fixedDecimal } from '../read/format'
import { parseMinor, showMinor } from '../finance/contracts'
import CashCutoffNotice from '../manual/CashCutoffNotice.vue'
import { calibrationContext } from './contracts'
import { calibrationBasis, type ImportedBalances } from './scheme-a-sync'
import { calibrationKey as memoryKey } from './capture-session'
import { expenseAmountLabel, expensePaymentStatus, expenseStatusLabel, parseMoneyInput, referenceAmount } from './recurring-expenses'
import { rememberReceipt } from '../read/pending-receipts'
import { snapshotCurrent, useSnapshotClock } from '../read/display-snapshot'
import type { DisplaySnapshot } from '../read/display-snapshot'
import '../manual/manual.css'
type Minor = number | string
type Budget = { month:string; remaining_fixed_minor:Minor|null; remaining_dca_minor:Minor|null }
const { masked, revealed, hide, leave, displayMoney } = useAmountReveal()
const props=defineProps<{entry?:string; transport:ReadTransport; budget?: Budget|null; budgetSnapshot?: DisplaySnapshot | null;
 valuationDate?: string | null; valuationGeneration?: number; importedBalances?: ImportedBalances;
 currentDca?: { date:string; generation:number; remainingDca:Minor|null|undefined }|null}>()
const budgetClock = useSnapshotClock(() => [props.budgetSnapshot])
const emit=defineEmits<{saved:[];close:[];rebased:[];capture:[]}>()
const page=useResource(async()=>{
 const result=record(await props.transport.request('/api/v1/cash/calibration-context/'))
 return {data:calibrationContext(result.data),generation:integer(result.data_generation)}
})
type Expense = ReturnType<typeof calibrationContext>['fixed_expense_items'][number]
type PaymentMode = 'unpaid'|'settled'|'partial'
type Payment = { mode:PaymentMode; amount:string; updateReference:boolean }
type Stored={imported?:boolean;paid?:Record<string,string>;payments?:Record<string,Record<string,Payment>>;
 form:{date:string;salary:boolean|null;accounts:{position_id:string;revision_id:string;label:string;amount:string}[]};
 dirty:boolean;needsRebase:boolean;generation:number;pending:{key:string;body:Record<string,unknown>}|null}
const stored=reactive((draftMemory.get(memoryKey) as Stored|undefined)??{form:{date:'',salary:null,accounts:[]},dirty:false,needsRebase:false,generation:0,pending:null})
draftMemory.set(memoryKey,stored)
const form=stored.form,dirty=toRef(stored,'dirty'),pending=toRef(stored,'pending')
stored.payments ??= {}
const payments=stored.payments
if(stored.paid && form.date){
 payments[form.date.slice(0,7)] ??= Object.fromEntries(Object.entries(stored.paid).filter(([,amount])=>amount.trim())
  .map(([id,amount])=>[id,{mode:'partial',amount,updateReference:false}]))
 delete stored.paid
}
const month=computed(()=>form.date.slice(0,7))
const currentMonth=computed(()=>page.value.value?.data.today.slice(0,7))
const expenses=computed(()=>month.value===currentMonth.value?page.value.value?.data.fixed_expense_items??[]:[])
const fx=computed(()=>page.value.value?.data.fx_rate)
const todayDca=computed(()=>page.value.value?.data.today_dca_deductions)
const reference=(item:Expense)=>referenceAmount(item,fx.value?.rate)
function initialPayment(item:Expense):Payment{
 const paid=BigInt(item.paid_minor??0)
 const mode=item.status==='PAID'||item.settled?'settled':paid>0n||item.status==='PARTIAL'?'partial':'unpaid'
 return {mode,amount:mode==='unpaid'?'':showMinor(mode==='settled'&&paid===0n?reference(item):paid),updateReference:false}
}
function payment(item:Expense){return payments[month.value]?.[item.id]??initialPayment(item)}
function setPayment(item:Expense,change:Partial<Payment>){
 const current=payment(item)
 const group=payments[month.value]??={}
 group[item.id]={...current,...change}
 edit()
}
function setPaymentMode(item:Expense,mode:PaymentMode){
 if(mode===payment(item).mode)return
 const initial=initialPayment(item)
 const amount=mode===initial.mode?initial.amount:mode==='settled'?showMinor(reference(item)):
  mode==='partial'&&initial.mode==='settled'?initial.amount:''
 setPayment(item,{mode,amount,updateReference:false})
}
function setPaidAmount(item:Expense,value:string){
 setPayment(item,{amount:value,updateReference:false})
}
function canUpdateReference(item:Expense){
 const value=payment(item),actual=parseMoneyInput(value.amount)
 return item.currency==='CNY'&&value.mode==='settled'&&actual!==null&&actual>0n&&actual!==reference(item)
}
const expenseGroups=computed(()=>{
 const monthly=expenses.value.filter(item=>item.cadence==='MONTHLY')
 const annual=expenses.value.filter(item=>item.cadence==='ANNUAL')
 const isUpcoming=(item:Expense)=>(item.status??expensePaymentStatus(item,month.value,item.settled,0n))==='UPCOMING'&&
  BigInt(item.paid_minor??0)===0n
 return [
  {title:'本月固定支出',items:monthly,collapsed:false},
  {title:'本月到期年度支出',items:annual.filter(item=>!isUpcoming(item)),collapsed:false},
  {title:'提前支付的年度支出',items:annual.filter(isUpcoming),collapsed:true},
 ].filter(group=>group.items.length)
})
const paymentOptions:{value:PaymentMode;label:string}[]=[
 {value:'unpaid',label:'未付'},{value:'settled',label:'已结清'},{value:'partial',label:'部分已付'},
]
const expenseAmounts=computed(()=>Object.fromEntries(expenses.value.flatMap(item=>{
 const draft=payments[month.value]?.[item.id],initial=initialPayment(item)
 if(!draft)return []
 const amount=draft.mode==='unpaid'?0n:parseMoneyInput(draft.amount)
 const initialAmount=initial.mode==='unpaid'?0n:parseMoneyInput(initial.amount)
 const updateReference=draft.updateReference&&canUpdateReference(item)
 if(amount===null||(!updateReference&&draft.mode===initial.mode&&amount===initialAmount))return []
 return [[item.id,{amount:{value:showMinor(amount),unit:'CNY',scale:2},settled:draft.mode==='settled',
  ...(updateReference?{update_reference:true}:{})}]]
})))
const busy=ref(false),message=ref(pending.value?'上次余额校对结果待核对，请重试原请求。':''),saved=ref(false)
const { capture } = useCommandSession()
const epoch=api.state.sessionEpoch, currentSession=capture(epoch)
const fieldId = useId()
const calibrationColumns = ['现有账户', '账面余额（元）', '实际余额（元）', '本次差额（元）'].map(label => ({ label }))
function close(){hide();if(!busy.value)emit('close')}
function edit(){
 dirty.value=true
 if(!stored.needsRebase)message.value=''
}
watch(month,()=>{form.salary=null},{flush:'sync'})
watch(()=>page.value.value,value=>{
 if(!value||pending.value||epoch!==api.state.sessionEpoch)return
 if(dirty.value){
  if(stored.generation!==value.generation){stored.needsRebase=true;message.value='资料版本已更新，请刷新基线并核对保留的草稿。'}
  return
 }
 stored.generation=value.generation;form.date=value.data.today
 form.salary=value.data.salary_balance_month===month.value?value.data.salary_in_balance:null
 form.accounts=value.data.cash_positions.filter(r=>r.cash_kind!=='FIXED_EXPENSE')
  .map(r=>({position_id:r.position_id,revision_id:r.revision_id,label:r.storage_label||'未命名存放位置',amount:r.amount.value}))
})
let handledImport: string | undefined
watch([() => props.importedBalances, page.value], ([incoming, current]) => {
 if (!incoming || !current || incoming.revisionKey === handledImport || !currentSession()) return
 handledImport = incoming.revisionKey
 if (pending.value || stored.needsRebase || busy.value || saved.value) return
 if (incoming.basis && incoming.basis !== calibrationBasis(current.generation, current.data.cash_positions)) {
  message.value = '账户版本已变化，未填入采数。请关闭后重新核对。'
  if (!dirty.value) for (const row of form.accounts) row.amount = ''
  form.salary = null
  return
 }
 for (const row of form.accounts) {
  row.amount = Object.hasOwn(incoming.amounts, row.position_id) ? incoming.amounts[row.position_id] : ''
 }
 form.date = current.data.today
 form.salary = null
 stored.imported = true
 dirty.value = true
 message.value = '已填入手机采数，请逐项核对余额并选择工资实际到账状态。'
 void nextTick(() => jumpTo('[data-account-amount][aria-invalid=true], .account-actual .field-error'))
})
const payrollContext=computed(()=>{const salary=page.value.value?.data.salary_day;if(!salary||!form.date)return '尚未设置计划发薪日';const selected=Number(form.date.slice(8)),days=new Date(Number(form.date.slice(0,4)),Number(form.date.slice(5,7)),0).getDate(),expected=Math.min(salary,days);return `计划发薪日 ${salary} 日；当前在预计发薪日${selected<expected?'前':selected===expected?'当日':'后'}。计划日期不代表实际到账。`})
const dateError=computed(()=>{
 const current=page.value.value?.data
 if(!current)return ''
 if(!form.date)return '请选择余额对应日期。'
 try{day(form.date)}catch{return '请选择有效的余额对应日期。'}
 if(form.date>current.today)return `余额对应日期不能晚于今天（${current.today}）。`
 if(current.last_calibration_date&&form.date<current.last_calibration_date)return `余额对应日期不能早于上次校对（${current.last_calibration_date}）。`
 return ''
})
const salaryError=computed(()=>page.value.value&&form.salary===null?'请选择工资实际到账状态；计划日期不代表实际到账。':'')
const amountErrors=computed(()=>form.accounts.map(row=>{
 if(!row.amount)return '请填写实际可用余额。'
 if(/^-/.test(row.amount))return '金额不能为负数，请输入 0 或正数。'
 if(/^(?:0|[1-9]\d*)\.\d{3,}$/.test(row.amount))return '金额最多保留两位小数。'
 if(!/^(?:0|[1-9]\d*)(?:\.\d{1,2})?$/.test(row.amount))return '请输入有效金额（0 或正数，最多两位小数）。'
 try { parseMinor(row.amount); return '' } catch { return '该账户余额超出可保存的金额范围。' }
}))
const accountTotal = computed(() => amountErrors.value.some(Boolean) ? null :
 form.accounts.reduce((sum, row) => sum + BigInt(parseMinor(row.amount)), 0n))
const totalError = computed(() => accountTotal.value !== null && accountTotal.value > 9223372036854775807n
 ? '账户余额合计不能超过 92,233,720,368,547,758.07 元。' : '')
const expenseErrors = computed(() => {
 const errors: Record<string,string> = {}
 for (const item of expenses.value) {
   const draft=payments[month.value]?.[item.id]
   if(!draft||draft.mode==='unpaid')continue
   const actual=parseMoneyInput(draft.amount)
   if(actual===null||(draft.mode==='partial'&&actual===0n))errors[item.id]='请填写有效的实际付款金额，部分已付须大于零。'
   else if(draft.mode==='partial'&&actual>reference(item))errors[item.id]='已扣合计不能超过本项预算 '+displayMoney(showMinor(reference(item)))+' 元。'
 }
 return errors
})
const valid = computed(() => !!page.value.value && !page.error.value && epoch===api.state.sessionEpoch && !dateError.value && !salaryError.value && form.accounts.length > 0 &&
 accountTotal.value !== null && !totalError.value && !Object.keys(expenseErrors.value).length)
const recorded = computed(() => new Map(page.value.value?.data.cash_positions.filter(row => row.amount.unit === 'CNY' && row.amount.scale === 2).map(row => [row.revision_id, row.amount.value])))
function recordedBalance(revisionId: string) {
 const value = recorded.value.get(revisionId)
 return value == null ? '—' : displayMoney(fixedDecimal(value,2).replace(/\B(?=(\d{3})+\.)/g, ','))
}
const signedAmount=(amount:bigint)=>displayMoney((amount>0n?'+':'')+showMinor(amount))
const differences=computed(()=>form.accounts.map((account,index)=>{
 const before=recorded.value.get(account.revision_id)
 if(before===undefined||amountErrors.value[index])return null
 const negative=before.startsWith('-'),prior=parseMoneyInput(negative?before.slice(1):before)
 return prior===null?null:BigInt(parseMinor(account.amount))-(negative?-prior:prior)
}))
const differenceLabels=computed(()=>differences.value.map(value=>value===null?'—':signedAmount(value)))
const netChange=computed(()=>{
 const rows=differences.value
 return rows.every((row):row is bigint=>row!==null)?rows.reduce((sum,row)=>sum+row,0n):null
})
const matchingBudget=computed(()=>{
 const budget=props.budget
 return snapshotCurrent(props.budgetSnapshot??null,budgetClock.value)&&props.valuationDate===form.date&&
  props.valuationGeneration===stored.generation&&budget?.month===month.value?budget:null
})
const remainingFixed=computed(()=>{
 if(!expenses.value.length)return matchingBudget.value?.remaining_fixed_minor??null
 let total=0n
 for(const item of expenses.value){
  if(item.cadence==='ANNUAL'&&item.due_month!==Number(month.value.slice(5)))continue
  const draft=payment(item)
  if(draft.mode==='settled')continue
  const paid=draft.mode==='partial'?parseMoneyInput(draft.amount):0n
  if(paid===null)return null
  const remaining=reference(item)-paid
  if(remaining>0n)total+=remaining
 }
 return total
})
const projected=computed(()=>{
 const total=accountTotal.value
 if(total===null||!form.accounts.length||totalError.value)return null
 const live=props.currentDca
 const dca=live?.date===form.date&&live.generation===stored.generation&&live.remainingDca!==undefined
  ?live.remainingDca:matchingBudget.value?.remaining_dca_minor
 const fixed=remainingFixed.value
 const available=!page.error.value&&!dateError.value&&!stored.needsRebase&&!Object.keys(expenseErrors.value).length&&fixed!=null&&dca!=null
  ?showMinor(total-BigInt(fixed)-BigInt(dca)):null
 return {total:showMinor(total),available}
})
const calibrationForm = ref<HTMLFormElement>()
function jumpTo(selector: string) {
 const target = calibrationForm.value?.querySelector<HTMLElement>(selector)
 if (!target) return
 const group = target.closest('details')
 if (group) group.open = true
 if (target.tabIndex < 0) target.tabIndex = -1
 target.focus({ preventScroll: true })
 target.scrollIntoView?.({ block: 'center' })
}
function firstError() {
 jumpTo('input[aria-invalid="true"], .field-error')
}
async function save(){
 if (!pending.value && !valid.value) return firstError()
 hide()
 if(epoch!==api.state.sessionEpoch||busy.value||saved.value||stored.needsRebase||(!pending.value&&!valid.value))return
 if(!pending.value){const key=`calibration:${crypto.randomUUID()}`;pending.value={key,body:{as_of_date:form.date,salary_in_balance:form.salary,accounts:form.accounts.map(r=>({position_id:r.position_id,revision_id:r.revision_id,amount:{value:r.amount,unit:'CNY',scale:2}})),...(Object.keys(expenseAmounts.value).length?{fixed_expense_paid:expenseAmounts.value}:{}),base_generation:stored.generation,idempotency_key:key}};unresolvedMutations.add(key)}
 const request=pending.value;busy.value=true;message.value=''
 try{const result=record(await sendCommand(props.transport, '/api/v1/cash/calibration/', request));if(!currentSession())return;const row=record(result.data);if(result.schema_version!=='cash-calibration-v1'||row.as_of_date!==request.body.as_of_date||row.salary_in_balance!==request.body.salary_in_balance)throw new ApiError(0,'INVALID_RESPONSE');const id=text(row.confirmation_id),generation=integer(result.data_generation),asOf=day(row.as_of_date);rememberReceipt({id,module:'cash',period:asOf.slice(0,7),as_of_date:asOf,published_generation:generation,description:'余额校对'},epoch);unresolvedMutations.delete(request.key);pending.value=null;saved.value=true;draftMemory.delete(memoryKey);message.value='已保存各账户余额与本月工资状态；汇总将在新数据发布后更新。';emit('saved')}
 catch(cause){
  if(!currentSession())return
  if(editableRejection(cause)){
   unresolvedMutations.delete(request.key);pending.value=null;stored.needsRebase=cause.status===409
   message.value=formatError(cause)
  }else message.value=formatError(cause, '保存结果待核对，请重试原请求')
 }finally{busy.value=false}
}
async function rebase(){
 await page.refresh()
 if(!currentSession())return
 const current=page.value.value
 if(!current||page.error.value){message.value='未能读取当前资料，金额草稿保留。';return}
 const amounts=new Map(form.accounts.map(r=>[r.position_id,r.amount]))
 form.accounts=current.data.cash_positions.filter(r=>r.cash_kind!=='FIXED_EXPENSE').map(r=>({position_id:r.position_id,revision_id:r.revision_id,label:r.storage_label||'未命名存放位置',amount:amounts.get(r.position_id)??(stored.imported?'':r.amount.value)}))
 stored.generation=current.generation;stored.needsRebase=false;message.value='已更新资料基线，金额草稿保留；请逐项核对后再确认校对。'
 emit('rebased')
}
watch(()=>api.state.sessionEpoch, ()=>{
 hide()
 if(stored.imported && pending.value) { emit('close'); return }
 form.accounts=[];form.salary=null
 for(const key of Object.keys(payments))delete payments[key]
 pending.value=null;message.value='登录状态已变化，请关闭后重新读取。'
},{flush:'sync'})
</script>
<template><CommandDrawer mode="sheet" backdrop-class="calibration-backdrop" title="余额校对" :busy="busy" :initial-focus="entry==='salary'?'.salary-field':entry==='event'?'.payment-entry':'input[type=date]'" class="asset-form-sheet calibration-dialog pam-overlay--cal" @close="close">
    <span class="pam-overlay__grabber" aria-hidden="true"></span>
 <div class="pam-overlay__body">
 <p v-if="page.error.value" role="alert">{{ page.error.value }}
  <button v-if="importedBalances" type="button" :disabled="page.busy.value" @click="page.refresh()">重试读取校对资料</button>
 </p>
 <form ref="calibrationForm" class="asset-form-panel" :autocomplete="stored.imported ? 'off' : undefined" @submit.self.prevent="save" @focusout="leave">
 <button v-if="privacyMode" type="button" :aria-pressed="revealed" @click="revealed=!revealed">{{ revealed ? '隐藏金额' : '临时显示金额' }}</button>
 <fieldset class="asset-form-fields" :disabled="busy||!!pending||saved" @input="edit">
 <div v-if="isAndroid()" class="sync-strip">
   <button type="button" :disabled="stored.needsRebase" @click="emit('capture')">手机自动采数一键填入</button>
   <small>打开招行前，请先在采数面板关闭无障碍。</small>
 </div>
 <div class="calibration-field ledger-blk"><label>校对业务日<input v-model="form.date" type="date" :max="page.value.value?.data.today" :min="page.value.value?.data.last_calibration_date??undefined" :aria-invalid="!!dateError" :aria-describedby="dateError?`${fieldId}-date-error`:undefined" required></label>
 <p v-if="dateError" :id="`${fieldId}-date-error`" class="field-error">{{ dateError }}</p></div>
 <nav class="read-actions" aria-label="校对分区">
   <button type="button" @click="jumpTo('.account-check')">账户余额</button>
   <button type="button" @click="jumpTo('.salary-field')">工资状态</button>
   <button v-if="expenseGroups.length" type="button" @click="jumpTo('.calibration-expenses')">固定支出</button>
 </nav>
 <CashCutoffNotice />
 <p v-if="todayDca?.count" class="read-notice calibration-dca" role="status">今日已触发 {{ todayDca.count }} 笔定投扣款，合计 {{ displayMoney(showMinor(todayDca.total_minor)) }} 元。请以校对时刻银行实际余额为准，系统不会重复扣减校对前已发生的定投。</p>
 <div v-if="form.accounts.length" class="account-check ledger-blk"><table role="table" aria-label="逐账户余额校对"><TableHead explicit-roles :columns="calibrationColumns" /><tbody role="rowgroup">
   <tr class="acc-row" v-for="(row,index) in form.accounts" :key="row.position_id" role="row">
     <th scope="row" role="rowheader">{{ row.label }}</th>
     <td role="cell"><span class="account-mobile-label" aria-hidden="true">账面余额（元）</span>{{ recordedBalance(row.revision_id) }}</td>
     <td class="account-actual" role="cell"><label class="account-mobile-label" aria-hidden="true" :for="`${fieldId}-amount-${index}`">实际余额（元）</label>
     <span v-if="masked">****</span><input v-else :id="`${fieldId}-amount-${index}`" v-model="row.amount" :aria-label="row.label + '实际余额（元）'" data-account-amount inputmode="decimal" :aria-invalid="!!amountErrors[index]" :aria-describedby="amountErrors[index]?`${fieldId}-amount-${index}-error`:undefined" required>
     <p v-if="amountErrors[index]" :id="`${fieldId}-amount-${index}-error`" class="field-error">{{ amountErrors[index] }}</p></td>
     <td class="account-difference" role="cell"><span class="account-mobile-label" aria-hidden="true">本次差额（元）</span><span data-calibration-difference>{{ differenceLabels[index] }}</span></td>
   </tr>
 </tbody><tfoot role="rowgroup"><tr role="row"><th scope="row" role="rowheader" colspan="2">账户余额合计</th><td role="cell">{{ accountTotal === null ? '—' : displayMoney(showMinor(accountTotal)) }}</td>
   <td class="account-net-change" role="cell"><span class="net-change-label">全部账户净变化合计</span> <strong data-net-change>{{ netChange === null ? '—' : signedAmount(netChange) }}</strong></td>
 </tr></tfoot></table></div><p v-if="totalError" role="alert" class="field-error">{{ totalError }}</p>
 <div class="salary-field ledger-blk" :tabindex="entry==='salary'?0:undefined">
   <strong :id="`${fieldId}-salary-label`">{{ month }} 工资实际到账状态（必选）</strong>
   <div class="segmented-options" role="radiogroup" :aria-labelledby="`${fieldId}-salary-label`" :aria-invalid="!!salaryError" :aria-describedby="salaryError?`${fieldId}-salary-error`:undefined">
     <label><input v-model="form.salary" data-salary-status="not-arrived" type="radio" :value="false" :name="`${fieldId}-salary`" :aria-invalid="!!salaryError" :aria-describedby="salaryError?`${fieldId}-salary-error`:undefined"><span>未到账</span></label>
     <label><input v-model="form.salary" data-salary-status="arrived" type="radio" :value="true" :name="`${fieldId}-salary`" :aria-invalid="!!salaryError" :aria-describedby="salaryError?`${fieldId}-salary-error`:undefined"><span>已到账，包含在余额中</span></label>
   </div>
   <p class="calibration-caption">{{ payrollContext }}</p>
   <p v-if="salaryError" :id="`${fieldId}-salary-error`" class="field-error">{{ salaryError }}</p>
 </div>
 <p v-if="entry==='event'" class="payment-entry" tabindex="0">固定支出付款校对{{ !page.value.value?' · 正在读取':expenseGroups.length?' · 请选择实际付款状态':' · 当前没有可校对的支出' }}</p>
 <section v-if="expenseGroups.length" class="calibration-expenses ledger-blk" aria-label="固定支出付款状态">
   <p class="calibration-caption">仅当款项已从上方现金账户实际扣出时勾选已付（信用卡未还款请待还款后再勾）。</p>
   <component :is="group.collapsed?'details':'section'" v-for="group in expenseGroups" :key="group.title" class="calibration-expense-group">
     <summary v-if="group.collapsed">{{ group.title }}</summary><h3 v-else>{{ group.title }}</h3>
     <div v-for="item in group.items" :key="item.id" :data-expense-payment="item.id" class="calibration-expense exp-row">
       <div class="calibration-expense-title">
         <strong :id="`${fieldId}-expense-${item.id}`">{{ item.name }}</strong>
         <small v-if="item.cadence==='ANNUAL' && item.due_month">{{ item.due_month }} 月 · {{ expenseStatusLabel(item, item.status ?? expensePaymentStatus(item,month,item.settled,0n)) }}</small>
         <small>{{ displayMoney(expenseAmountLabel({...item,amount_minor:reference(item).toString()},item.currency==='USD'&&!fx)) }}</small>
       </div>
       <div class="segmented-options" role="radiogroup" :aria-labelledby="`${fieldId}-expense-${item.id}`">
         <label v-for="option in paymentOptions" :key="option.value">
           <input type="radio" :name="`${fieldId}-payment-${item.id}`" :value="option.value" :checked="payment(item).mode===option.value" @change="setPaymentMode(item,option.value)">
           <span>{{ option.label }}</span>
         </label>
       </div>
       <label v-if="payment(item).mode!=='unpaid'" class="calibration-paid-amount">实际已付（人民币元）
         <span v-if="masked">****</span><input v-else :value="payment(item).amount" data-actual-paid inputmode="decimal" :aria-invalid="!!expenseErrors[item.id]"
           :aria-describedby="expenseErrors[item.id]?`${fieldId}-paid-${item.id}`:undefined" @input="setPaidAmount(item,($event.target as HTMLInputElement).value)">
       </label>
       <label v-if="canUpdateReference(item)" class="calibration-reference">
         <input type="checkbox" :checked="payment(item).updateReference" @change="setPayment(item,{updateReference:($event.target as HTMLInputElement).checked})">
         同步更新为后续参考金额
       </label>
       <p v-if="expenseErrors[item.id]" :id="`${fieldId}-paid-${item.id}`" role="alert" class="field-error">{{ expenseErrors[item.id] }}</p>
     </div>
   </component>
 </section>
 <p v-if="!form.accounts.length&&!page.busy.value">请先添加至少一个现金账户 / 存放位置。</p>
 </fieldset>
 <div class="asset-form-actions pam-overlay__footer pam-overlay__actions">
 <p v-if="projected && !saved && !pending" role="status" data-preview-calibration data-calibration-preview class="calibration-preview">账户余额合计 {{ displayMoney(projected.total) }} 元 · 可用现金 {{ projected.available === null ? '待同日估值核实' : displayMoney(projected.available) + ' 元' }}</p>
   <button v-if="!valid && !pending && !saved && form.accounts.length && !stored.needsRebase" type="button" @click="firstError">定位首个错误</button>
   <button data-save-calibration class="manual-primary pam-btn pam-btn--primary" type="submit" :disabled="busy||saved||stored.needsRebase||(!pending&&!valid)">{{ pending?'重试原请求':'确认校对' }}</button>
   <button data-cancel-calibration class="pam-btn" type="button" :disabled="busy" @click="close">取消</button>
   <button v-if="stored.needsRebase" data-rebase-calibration type="button" :disabled="busy||page.busy.value" @click="rebase">刷新基线并保留金额草稿</button>
 </div><p role="status">{{ message }}</p></form>
 <details v-if="page.value.value?.data.last_account_check"><summary>{{ page.value.value.data.last_account_check.date }} 已确认的逐账户差额</summary>
  <table class="account-check-history"><thead><tr><th>账户</th><th>校对前（元）</th><th>实际（元）</th><th>差额（元）</th></tr></thead><tbody>
   <tr v-for="row in page.value.value.data.last_account_check.rows" :key="row.position_id"><td>{{ row.name }}</td><td>{{ displayMoney(showMinor(row.before_minor)) }}</td><td>{{ displayMoney(showMinor(row.actual_minor)) }}</td><td>{{ signedAmount(BigInt(row.difference_minor)) }}</td></tr>
  </tbody></table></details>
</div>
</CommandDrawer></template>
<style scoped>
.calibration-backdrop :deep(.calibration-dialog) fieldset{grid-template-columns:minmax(0,1fr)}
.calibration-backdrop :deep(.calibration-dialog) input[aria-invalid=true]{border-color:var(--pam-danger,#b42318)}
.calibration-field label{max-width:190px}
.field-error{color:var(--pam-danger,#b42318);margin:6px 0 0;font-size:13px}
.calibration-caption,.net-change-label{color:var(--pam-muted);font-size:12px;margin:4px 0 0}
.calibration-preview{flex-basis:100%}
.calibration-dca,.calibration-preview{padding:8px 10px;background:var(--pam-inset);border:1px solid var(--pam-border);margin:0;font-variant-numeric:tabular-nums}
.account-check table{width:100%;min-width:0;border-collapse:collapse;margin:0;table-layout:fixed}
.account-check thead th{background:transparent}
.account-check :is(th,td){text-align:right;padding:8px 4px;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;vertical-align:middle}
.account-check tr>:first-child{text-align:left}
.account-check input{width:100%;box-sizing:border-box;text-align:right;padding-inline:5px}
.account-check tfoot{border-top:1px solid var(--pam-border)}
.net-change-label{display:block;white-space:nowrap}
.account-difference{color:var(--pam-muted)}
.account-mobile-label{display:none}
.account-check-history{min-width:0;table-layout:fixed;overflow-wrap:anywhere}
.segmented-options{display:flex;flex-wrap:wrap;gap:3px;margin-top:4px}
.segmented-options label{position:relative;display:inline-grid;gap:0}
.segmented-options input{position:absolute;width:1px;height:1px;clip-path:inset(50%)}
.segmented-options span{display:grid;align-items:center;min-height:32px;padding-inline:8px;border:1px solid var(--pam-border);border-radius:var(--pam-control-radius);cursor:pointer}
.segmented-options input:checked + span{background:var(--pam-inset);border-color:var(--pam-accent-border);color:var(--pam-link);font-weight:600}
.segmented-options input:focus-visible + span{outline:2px solid var(--pam-link);outline-offset:1px}
.segmented-options input:disabled + span{cursor:default}
.calibration-expense-group{margin-top:10px}
.calibration-expense-group :is(h3,summary){font-size:14px;font-weight:600;margin:0 0 4px}
.calibration-expense-group summary{cursor:pointer}
.calibration-expense{border-top:1px solid var(--pam-border);padding-block:7px}
.calibration-expense-title{display:flex;align-items:baseline;flex-wrap:wrap;gap:3px 8px}
.calibration-expense-title small{color:var(--pam-muted);font-variant-numeric:tabular-nums}
.calibration-paid-amount{max-width:220px;margin-top:5px}
.calibration-backdrop :deep(.calibration-dialog) .calibration-reference{display:flex;align-items:center;gap:6px;margin-top:4px}
@media(max-width:650px){
 .calibration-field label{max-width:none}
 .account-check :is(table,tbody,tfoot){display:block}
 .account-check thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
 .account-check tbody tr{
  display:grid;grid-template-columns:repeat(2,minmax(0,1fr));align-items:center;gap:6px 10px;
  margin-bottom:6px;padding:8px;font-size:12.5px;border:1px solid var(--pam-border);border-radius:var(--pam-control-radius);
 }
 .account-check :is(th,td){padding:0;border:0}
 .account-check .account-actual{grid-column:1 / -1;text-align:left}
 .account-mobile-label{display:block;color:var(--pam-muted);font-size:12px}
 .account-actual .account-mobile-label{margin-bottom:4px}
 .account-check .account-difference,.account-check .account-net-change{grid-column:1 / -1;display:flex;justify-content:space-between;gap:8px}
 .account-check tfoot tr{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 8px;padding-top:8px}
 .account-net-change .net-change-label{margin:0}
 .account-check-history :is(th,td){padding:6px 3px;white-space:normal}
}

.ledger-blk { padding:10px 2px; border-bottom:1px solid var(--pam-border-soft); }
.sync-strip { padding:9px; background:var(--pam-inset); display:grid; gap:6px; }
.sync-strip small { font-size:12px; color:var(--pam-warning); }
.account-check tbody .acc-row { border:0; border-bottom:1px dashed var(--pam-border); border-radius:0; padding-inline:2px; margin:0; }
.account-check .acc-row :is(td,input) { font-family:var(--pam-numeric-font); font-variant-numeric:tabular-nums; }
.exp-row { display:flex; align-items:center; flex-wrap:wrap; gap:6px 10px; border-top:1px dashed var(--pam-border-soft); }
.exp-row .calibration-expense-title { flex:1 1 150px; }
.exp-row :is(.field-error,.calibration-reference) { flex-basis:100%; }
.ledger-blk .segmented-options { display:inline-flex; flex-wrap:wrap; background:var(--pam-inset); border-radius:20px; gap:2px; padding:3px; }
.ledger-blk .segmented-options span { background:transparent; border:0; border-radius:20px; padding:6px 10px; font-size:13px; }
.ledger-blk .segmented-options input:checked + span { background:var(--pam-surface); color:var(--pam-accent); }
</style>
