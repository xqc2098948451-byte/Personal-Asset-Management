<script setup lang="ts">
import { computed,reactive,ref,toRef,watch,onMounted,onBeforeUnmount,nextTick,useId } from 'vue'
import { api,ApiError,draftMemory,unresolvedMutations } from '../../api/client'
import type { ReadTransport } from '../read/resource'
import { useResource,problem } from '../read/resource'
import { record,text,integer,nullable,day,list,shape,bool } from '../read/decode'
import { rememberReceipt } from '../read/pending-receipts'
const props=defineProps<{transport:ReadTransport}>()
const emit=defineEmits<{saved:[];close:[]}>()
const position=shape({position_id:text,revision_id:text,cash_kind:text,storage_label:nullable(text),as_of_date:day,amount:shape({value:text,unit:text,scale:integer})})
const delta=shape({name:text,before_minor:text,actual_minor:text,difference_minor:text,position_id:text})
const decode=shape({today:day,last_calibration_date:nullable(day),salary_day:nullable(integer),salary_in_balance:nullable(bool),salary_balance_month:nullable(text),cash_positions:list(position),
 last_account_check:v=>v==null?null:shape({date:day,rows:list(delta)})(v),
 fixed_expense_items:v=>v==null?[]:list(shape({id:text,name:text,amount_minor:text}))(v)})
const minorText=(v:string)=>{const n=BigInt(v),a=n<0n?-n:n;return (n<0n?'-':'')+String(a/100n)+'.'+String(a%100n).padStart(2,'0')}
const page=useResource(async()=>{const result=record(await props.transport.request('/api/v1/cash/calibration-context/'));return {data:decode(result.data),generation:integer(result.data_generation)}})
type Stored={form:{date:string;salary:boolean|null;accounts:{position_id:string;revision_id:string;label:string;amount:string}[]};dirty:boolean;needsRebase:boolean;generation:number;pending:{key:string;body:Record<string,unknown>}|null}
const memoryKey='cash-calibration-v1'
const stored=reactive((draftMemory.get(memoryKey) as Stored|undefined)??{form:{date:'',salary:null,accounts:[]},dirty:false,needsRebase:false,generation:0,pending:null})
draftMemory.set(memoryKey,stored)
const form=stored.form,dirty=toRef(stored,'dirty'),pending=toRef(stored,'pending')
const paid=reactive<Record<string,string>>({})
const expenses=computed(()=>form.date.slice(0,7)===page.value.value?.data.today.slice(0,7)?page.value.value?.data.fixed_expense_items??[]:[])
const expenseAmounts=computed(()=>Object.fromEntries(expenses.value.filter(i=>paid[i.id]?.trim()).map(i=>[i.id,{value:paid[i.id]!.trim(),unit:'CNY',scale:2}])))
const busy=ref(false),message=ref(''),saved=ref(false)
let alive=true
const dialog=ref<HTMLElement|null>(null),backdrop=ref<HTMLElement|null>(null),fieldId=useId()
let returnFocus:HTMLElement|null=null
const background=new Map<HTMLElement,string|null>()
function focusable(){return Array.from(dialog.value?.querySelectorAll<HTMLElement>('button,input,select,textarea,a[href],[tabindex]')??[]).filter(element=>element.tabIndex>=0&&!element.matches(':disabled')&&!element.closest('[inert],[hidden]')&&element.getAttribute('type')!=='hidden')}
function focusInside(initial=false){
 const fields=focusable(),date=dialog.value?.querySelector<HTMLElement>('input[type=date]')
 const target=initial&&date&&fields.includes(date)?date:fields[0]??dialog.value
 target?.focus()
}
function close(){if(!busy.value&&!pending.value)emit('close')}
function trapFocus(event:FocusEvent){if(dialog.value?.isConnected&&!dialog.value.contains(event.target as Node))focusInside()}
function handleKey(event:KeyboardEvent){
 if(!dialog.value?.isConnected)return
 if(event.key==='Escape'){event.preventDefault();event.stopPropagation();close();return}
 if(event.key!=='Tab')return
 const fields=focusable(),first=fields[0],last=fields.at(-1),active=document.activeElement
 if(!first){event.preventDefault();dialog.value.focus()}
 else if(event.shiftKey&&(active===first||!fields.includes(active as HTMLElement))){event.preventDefault();last?.focus()}
 else if(!event.shiftKey&&(active===last||!fields.includes(active as HTMLElement))){event.preventDefault();first.focus()}
}
onMounted(()=>{
 returnFocus=document.activeElement instanceof HTMLElement?document.activeElement:null
 // Inert siblings along the complete ancestor path, without hiding the dialog itself.
 for(let branch:HTMLElement|null=backdrop.value;branch?.parentElement;branch=branch.parentElement){
  for(const sibling of branch.parentElement.children)if(sibling!==branch&&sibling instanceof HTMLElement){background.set(sibling,sibling.getAttribute('inert'));sibling.setAttribute('inert','')}
  if(branch.parentElement===document.body)break
 }
 document.addEventListener('keydown',handleKey,true);document.addEventListener('focusin',trapFocus,true)
 void nextTick(()=>{if(alive)focusInside(true)})
})
watch(()=>page.value.value,value=>{if(!value||dirty.value||pending.value)return;stored.generation=value.generation;form.date=value.data.today;form.salary=value.data.salary_in_balance;form.accounts=value.data.cash_positions.filter(r=>r.cash_kind!=='FIXED_EXPENSE').map(r=>({position_id:r.position_id,revision_id:r.revision_id,label:r.storage_label||'未命名存放位置',amount:r.amount.value}))})
watch(()=>form.date,(value,old)=>{if(old&&value.slice(0,7)!==old.slice(0,7))form.salary=null})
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
 return /^(?:0|[1-9]\d*)(?:\.\d{1,2})?$/.test(row.amount)?'':'请输入有效金额（0 或正数，最多两位小数）。'
}))
const valid=computed(()=>!!page.value.value&&!dateError.value&&!salaryError.value&&form.accounts.length>0&&amountErrors.value.every(error=>!error))
async function save(){
 if(busy.value||saved.value||stored.needsRebase||(!pending.value&&!valid.value))return
 if(!pending.value){const key=`calibration:${crypto.randomUUID()}`;pending.value={key,body:{as_of_date:form.date,salary_in_balance:form.salary,accounts:form.accounts.map(r=>({position_id:r.position_id,revision_id:r.revision_id,amount:{value:r.amount,unit:'CNY',scale:2}})),...(Object.keys(expenseAmounts.value).length?{fixed_expense_paid:expenseAmounts.value}:{}),base_generation:stored.generation,idempotency_key:key}};unresolvedMutations.add(key)}
 const request=pending.value,epoch=api.state.sessionEpoch;busy.value=true;message.value=''
 try{const result=record(await props.transport.request('/api/v1/cash/calibration/',{method:'POST',body:request.body,idempotencyKey:request.key}));if(!alive||epoch!==api.state.sessionEpoch)return;const row=record(result.data);if(result.schema_version!=='cash-calibration-v1'||row.as_of_date!==request.body.as_of_date||row.salary_in_balance!==request.body.salary_in_balance)throw new ApiError(0,'INVALID_RESPONSE');const id=text(row.confirmation_id),generation=integer(result.data_generation),asOf=day(row.as_of_date);rememberReceipt({id,module:'cash',period:asOf.slice(0,7),as_of_date:asOf,published_generation:generation,description:'余额校对'},epoch);unresolvedMutations.delete(request.key);pending.value=null;saved.value=true;draftMemory.delete(memoryKey);message.value='已保存各账户余额与本月工资状态；汇总将在新数据发布后更新。';emit('saved')}
 catch(cause){if(!alive||epoch!==api.state.sessionEpoch)return;if(cause instanceof ApiError&&cause.status>=400&&cause.status<500){unresolvedMutations.delete(request.key);pending.value=null;stored.needsRebase=cause.status===409;message.value=cause.code==='CASH_PENDING_RECONCILIATION_REQUIRED'?'请先关联实际投资或撤销待确认模拟，再校对余额。':'校对未保存，资料版本或日期已变化。请刷新基线并核对保留的金额草稿。'}else message.value=problem(cause)+' 保存结果待核对，请重试原请求。'}finally{busy.value=false}
}
async function rebase(){
 await page.refresh()
 const current=page.value.value
 if(!current||page.error.value){message.value='未能读取当前资料，金额草稿保留。';return}
 const amounts=new Map(form.accounts.map(r=>[r.position_id,r.amount]))
 form.accounts=current.data.cash_positions.filter(r=>r.cash_kind!=='FIXED_EXPENSE').map(r=>({position_id:r.position_id,revision_id:r.revision_id,label:r.storage_label||'未命名存放位置',amount:amounts.get(r.position_id)??r.amount.value}))
 stored.generation=current.generation;stored.needsRebase=false;message.value='已更新资料基线，金额草稿保留；请逐项核对后再确认校对。'
}
watch(()=>api.state.sessionEpoch,()=>{form.accounts=[];form.salary=null;pending.value=null;message.value='登录状态已变化，请关闭后重新读取。'},{flush:'sync'})
onBeforeUnmount(()=>{
 alive=false
 document.removeEventListener('keydown',handleKey,true);document.removeEventListener('focusin',trapFocus,true)
 for(const [element,value] of background)if(value===null)element.removeAttribute('inert');else element.setAttribute('inert',value)
 if(returnFocus?.isConnected)returnFocus.focus()
})
</script>
<template><div ref="backdrop" class="calibration-backdrop"><section ref="dialog" role="dialog" aria-modal="true" :aria-labelledby="`${fieldId}-title`" tabindex="-1" class="calibration-dialog common-card">
 <div class="section-heading"><h2 :id="`${fieldId}-title`">余额校对</h2><button data-close-calibration type="button" :disabled="busy||!!pending" @click="close">关闭</button></div>
 <p class="read-note">逐个填写存放位置的实际可用余额，固定支出保持原值。校对不推断真实收支流水。</p>
 <p v-if="page.error.value" role="alert">{{ page.error.value }}</p>
 <form @submit.prevent="save"><fieldset :disabled="busy||!!pending||saved" @input="dirty=true">
 <div class="calibration-field"><label>余额对应日期<input v-model="form.date" type="date" :max="page.value.value?.data.today" :min="page.value.value?.data.last_calibration_date??undefined" :aria-invalid="!!dateError" :aria-describedby="dateError?`${fieldId}-date-error`:undefined" required></label>
 <p v-if="dateError" :id="`${fieldId}-date-error`" class="field-error">{{ dateError }}</p></div>
 <p>{{ payrollContext }}</p>
 <div class="salary-options" role="radiogroup" :aria-labelledby="`${fieldId}-salary-label`" :aria-invalid="!!salaryError" :aria-describedby="salaryError?`${fieldId}-salary-error`:undefined"><span :id="`${fieldId}-salary-label`">{{ form.date.slice(0,7) }} 工资实际到账状态（必选）</span>
 <label><input v-model="form.salary" data-salary-status="not-arrived" type="radio" :value="false" name="salary-arrival" :aria-invalid="!!salaryError" :aria-describedby="salaryError?`${fieldId}-salary-error`:undefined">未到账</label>
 <label><input v-model="form.salary" data-salary-status="arrived" type="radio" :value="true" name="salary-arrival" :aria-invalid="!!salaryError" :aria-describedby="salaryError?`${fieldId}-salary-error`:undefined">已到账，包含在余额中</label>
 <p v-if="salaryError" :id="`${fieldId}-salary-error`" class="field-error">{{ salaryError }}</p></div>
 <div v-for="(row,index) in form.accounts" :key="row.position_id" class="calibration-field"><label>{{ row.label }}（元）<input v-model="row.amount" data-account-amount inputmode="decimal" :aria-invalid="!!amountErrors[index]" :aria-describedby="amountErrors[index]?`${fieldId}-amount-${index}-error`:undefined" required></label>
 <p v-if="amountErrors[index]" :id="`${fieldId}-amount-${index}-error`" class="field-error">{{ amountErrors[index] }}</p></div>
 <div v-for="item in expenses" :key="item.id"><label>{{ item.name }} · 截至本次余额校对的已扣合计（元）
   <input v-model="paid[item.id]" inputmode="decimal" pattern="[0-9]+(\.[0-9]{1,2})?" placeholder="未核实请留空"></label></div>
 <p v-if="!form.accounts.length&&!page.busy.value">请先添加至少一个现金账户 / 存放位置。</p>
 </fieldset><button data-save-calibration type="submit" :disabled="busy||saved||stored.needsRebase||(!pending&&!valid)">{{ pending?'重试原请求':'确认校对' }}</button><button v-if="stored.needsRebase" data-rebase-calibration type="button" :disabled="busy||page.busy.value" @click="rebase">刷新基线并保留金额草稿</button><p role="status">{{ message }}</p></form>
 <details v-if="page.value.value?.data.last_account_check"><summary>{{ page.value.value.data.last_account_check.date }} 已确认的逐账户差额</summary>
  <table><thead><tr><th>账户</th><th>校对前（元）</th><th>实际（元）</th><th>差额（元）</th></tr></thead><tbody>
   <tr v-for="row in page.value.value.data.last_account_check.rows" :key="row.position_id"><td>{{ row.name }}</td><td>{{ minorText(row.before_minor) }}</td><td>{{ minorText(row.actual_minor) }}</td><td>{{ minorText(row.difference_minor) }}</td></tr>
  </tbody></table></details>
</section></div></template>
<style scoped>.calibration-backdrop{position:fixed;inset:0;z-index:100;background:#1116;display:flex;align-items:center;justify-content:center;padding:16px}.calibration-dialog{width:min(620px,100%);max-height:90vh;overflow:auto}.calibration-dialog fieldset{border:0;padding:0;display:grid;gap:16px}.calibration-dialog label{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.calibration-dialog input:not([type=radio]){min-width:0;max-width:100%;flex:1;padding:10px;border:1px solid #ddd;border-radius:8px}.calibration-dialog input[aria-invalid=true]{border-color:var(--pam-danger,#b42318)}.field-error{color:var(--pam-danger,#b42318);margin:6px 0 0;font-size:13px}.salary-options{display:grid;gap:10px}.calibration-dialog button[type=submit]{margin-top:16px}</style>
