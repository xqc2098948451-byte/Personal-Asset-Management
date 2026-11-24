import { mount,flushPromises } from '@vue/test-utils'
import { defineComponent,effectScope,ref } from 'vue'
import { it,expect,vi,afterEach } from 'vitest'
import CashCalibration from './CashCalibration.vue'
import { api,draftMemory,unresolvedMutations } from '../../api/client'
import { usePendingReceipts } from '../read/pending-receipts'
afterEach(()=>{draftMemory.clear();unresolvedMutations.clear();api.state.sessionEpoch++;document.body.replaceChildren()})
const response={schema_version:'cash-calibration-context-v1',data_generation:4,data:{today:'2026-11-09',last_calibration_date:'2026-11-01',salary_day:15,salary_in_balance:null,salary_balance_month:null,cash_positions:[{position_id:'p',revision_id:'r',cash_kind:'INVESTMENT',storage_label:'合成账户',as_of_date:'2026-11-01',amount:{value:'100',unit:'CNY',scale:2}}]}}
it('saves a complete balance correction on backdrop click and closes after the receipt', async () => {
 const request=vi.fn().mockResolvedValue(response)
 let w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 expect(w.find('[data-close-calibration]').exists()).toBe(false)
 await w.get('[data-account-amount]').setValue('123.45')
 await w.get('.calibration-backdrop').trigger('click')
 expect(request).toHaveBeenCalledTimes(1)
 expect(w.emitted('close')).toHaveLength(1)
 w.unmount()
 w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 expect(w.get<HTMLInputElement>('[data-account-amount]').element.value).toBe('123.45')
 await w.get('[data-salary-status="arrived"]').setValue(true)
 request.mockResolvedValueOnce({
  schema_version:'cash-calibration-v1',data_generation:5,data:{confirmation_id:'saved',as_of_date:'2026-11-09',salary_in_balance:true},
 })
 await w.get('.calibration-backdrop').trigger('click')
 await flushPromises()
 expect(request).toHaveBeenCalledTimes(3)
 expect(w.emitted('saved')).toHaveLength(1)
 expect(w.emitted('close')).toHaveLength(1)
 w.unmount()
})
it('requires explicit payroll status and retains date/account draft until an atomic save',async()=>{
 const request=vi.fn().mockResolvedValue(response)
 const w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 expect(w.get<HTMLInputElement>('input[type="date"]').element.value).toBe('2026-11-09')
 expect(w.get('[data-save-calibration]').attributes('disabled')).toBeDefined()
 expect(w.text()).toContain('预计发薪日前')
 await w.get('[data-salary-status="arrived"]').setValue(true)
 await w.get('[data-account-amount]').setValue('123.45')
 request.mockResolvedValueOnce({schema_version:'cash-calibration-v1',data:{confirmation_id:'saved',generation:5,balance_minor:12345,as_of_date:'2026-11-09',salary_in_balance:true},data_generation:5})
 await w.get('form').trigger('submit');await w.get('[data-save-calibration]').trigger('click');await flushPromises()
 expect(request.mock.calls[1]?.[1].body).toMatchObject({as_of_date:'2026-11-09',salary_in_balance:true,base_generation:4,accounts:[{position_id:'p',revision_id:'r',amount:{value:'123.45',unit:'CNY',scale:2}}]})
 expect(w.emitted('saved')).toHaveLength(1)
 w.unmount()
})

it('previews exact account amounts against matching reserves and invalidates edited or older dates',async()=>{
 const request=vi.fn().mockResolvedValue(response)
 const w=mount(CashCalibration,{props:{transport:{request},valuationDate:'2026-11-09',valuationGeneration:4,budget:{
   month:'2026-11',basis:'CONFIRMED',items:[],total_minor:6000,remaining_fixed_minor:4000,remaining_dca_minor:500,balance_minor:10000,available_minor:5500}}})
 await flushPromises();await w.get('[data-salary-status="arrived"]').setValue(true)
 expect(w.get('table[aria-label="逐账户余额校对"] tbody tr').text()).toContain('100')
 await w.get('[data-account-amount]').setValue('150.25');await w.get('form').trigger('submit')
 expect(w.get('[data-calibration-preview]').text()).toContain('150.25 元 · 可用现金 105.25 元')
 expect(request).toHaveBeenCalledTimes(1)
 await w.get('[data-account-amount]').setValue('200')
 expect(w.find('[data-calibration-preview]').exists()).toBe(false)
 expect(w.get('[data-save-calibration]').attributes('disabled')).toBeDefined()
 await w.get('input[type="date"]').setValue('2026-11-08');await w.get('form').trigger('submit')
 expect(w.get('[data-calibration-preview]').text()).toContain('待同日估值核实')
 w.unmount()
})

it('shows each signed current difference even if two accounts offset above the safe integer limit',async()=>{
 const first=response.data.cash_positions[0]!
 const source={...response,data:{...response.data,cash_positions:[
   {...first,amount:{...first.amount,value:'90071992547409.93'}},
   {...first,position_id:'other',revision_id:'other-revision',storage_label:'合成备用账户',amount:{...first.amount,value:'2.50'}},
 ]}}
 const request=vi.fn().mockResolvedValue(source)
 const w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 await w.get('[data-salary-status="arrived"]').setValue(true)
 const inputs=w.findAll('[data-account-amount]')
 await inputs[0]!.setValue('90071992547409.94');await inputs[1]!.setValue('2.49')
 await w.get('form').trigger('submit')
 expect(w.findAll('[data-calibration-difference]').map(el=>el.text())).toEqual(['本次差额 +0.01 元','本次差额 -0.01 元'])
 expect(w.get('[data-calibration-preview]').text()).toContain('90071992547412.43 元')
 expect(request).toHaveBeenCalledTimes(1)
 await inputs[1]!.setValue('');await w.get('form').trigger('submit')
 expect(w.find('[data-calibration-difference]').exists()).toBe(false)
 expect(w.find('[data-calibration-preview]').exists()).toBe(false)
 expect(w.get('[data-save-calibration]').attributes('disabled')).toBeDefined()
 w.unmount()
})

it('blocks a cent above the aggregate int64 limit and blocks expenses above their own budget',async()=>{
 const first=response.data.cash_positions[0]!, second={...first,position_id:'second',revision_id:'second-revision'}
 const source={...response,data:{...response.data,cash_positions:[first,second],
   fixed_expense_items:[{id:'item',name:'合成开支',amount_minor:'10000'}]}}
 const request=vi.fn().mockResolvedValue(source)
 const w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 await w.get('[data-salary-status="arrived"]').setValue(true)
 const inputs=w.findAll('[data-account-amount]'),paid=w.get('[placeholder="未核实请留空"]')
 await inputs[0]!.setValue('92233720368547758.06');await inputs[1]!.setValue('0.01');await paid.setValue('100.00')
 await w.get('form').trigger('submit')
 expect(w.get('[data-calibration-preview]').text()).toContain('92233720368547758.07 元')
 await inputs[1]!.setValue('0.02')
 expect(w.get('[role="alert"]').text()).toContain('账户余额合计不能超过')
 expect(w.get('[data-preview-calibration]').attributes('disabled')).toBeDefined()
 expect(w.get('[data-save-calibration]').attributes('disabled')).toBeDefined()
 await inputs[1]!.setValue('0.01');await paid.setValue('100.01')
 expect(w.get('[role="alert"]').text()).toContain('已扣合计不能超过本项预算 100.00 元')
 expect(paid.attributes('aria-invalid')).toBe('true')
 expect(w.get('[data-preview-calibration]').attributes('disabled')).toBeDefined()
 expect(w.get('[data-save-calibration]').attributes('disabled')).toBeDefined()
 expect(request).toHaveBeenCalledTimes(1)
 w.unmount()
})

it('retains an uncertain atomic request across unmount and retries its original generation',async()=>{
 const request=vi.fn().mockResolvedValue(response)
 let w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 await w.get('[data-salary-status="not-arrived"]').setValue(true);await w.get('[data-account-amount]').setValue('222.22')
 request.mockRejectedValueOnce(new Error('lost response'));await w.get('form').trigger('submit');await w.get('[data-save-calibration]').trigger('click');await flushPromises()
 const first=request.mock.calls[1]?.[1];w.unmount()
 request.mockResolvedValueOnce({...response,data_generation:9})
 w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 expect(w.get<HTMLInputElement>('[data-account-amount]').element.value).toBe('222.22')
 request.mockResolvedValueOnce({schema_version:'cash-calibration-v1',data:{confirmation_id:'saved',as_of_date:'2026-11-09',salary_in_balance:false},data_generation:5})
 await w.get('form').trigger('submit');await w.get('[data-save-calibration]').trigger('click');await flushPromises()
 expect(request.mock.calls.at(-1)?.[1]).toEqual(first)
 w.unmount()
})
import { ApiError } from '../../api/client'
it('rebases a rejected generation without replacing edited account amounts',async()=>{
 const request=vi.fn().mockResolvedValue(response)
 const w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 await w.get('[data-salary-status="arrived"]').setValue(true);await w.get('[data-account-amount]').setValue('321.09')
 request.mockRejectedValueOnce(new ApiError(409,'STALE_GENERATION'));await w.get('form').trigger('submit');await w.get('[data-save-calibration]').trigger('click');await flushPromises()
 request.mockResolvedValueOnce({...response,data_generation:8,data:{...response.data,cash_positions:[{...response.data.cash_positions[0]!,revision_id:'r2'}]}})
 await w.get('[data-rebase-calibration]').trigger('click');await flushPromises()
 expect(w.get<HTMLInputElement>('[data-account-amount]').element.value).toBe('321.09')
 request.mockResolvedValueOnce({schema_version:'cash-calibration-v1',data:{confirmation_id:'saved',as_of_date:'2026-11-09',salary_in_balance:true},data_generation:9});await w.get('form').trigger('submit');await w.get('[data-save-calibration]').trigger('click');await flushPromises()
 expect(request.mock.calls.at(-1)?.[1].body).toMatchObject({base_generation:8,accounts:[{revision_id:'r2',amount:{value:'321.09'}}]})
 w.unmount()
})

it('takes initial focus, traps both Tab directions, isolates the background and returns focus after Escape',async()=>{
 const request=vi.fn().mockResolvedValue(response)
 const Host=defineComponent({components:{CashCalibration},setup(){return {open:ref(false),transport:{request}}},template:'<main><button data-entry @click="open=true">余额校对</button><CashCalibration v-if="open" :transport="transport" @close="open=false" /></main>'})
 const w=mount(Host,{attachTo:document.body})
 const entry=w.get<HTMLButtonElement>('[data-entry]');entry.element.focus();await entry.trigger('click');await flushPromises()
 const dialog=w.get('[role="dialog"]'),date=w.get<HTMLInputElement>('input[type="date"]')
 expect(document.activeElement).toBe(date.element)
 expect(entry.element.closest('[inert]')).not.toBeNull()
 await date.trigger('keydown',{key:'Tab',shiftKey:true})
 expect(document.activeElement).toBe(w.get('[data-salary-status="arrived"]').element)
 await w.get('[data-salary-status="arrived"]').trigger('keydown',{key:'Tab'})
 expect(document.activeElement).toBe(date.element)
 entry.element.focus()
 expect(dialog.element.contains(document.activeElement)).toBe(true)
 await dialog.trigger('keydown',{key:'Escape'});await flushPromises()
 expect(w.find('[role="dialog"]').exists()).toBe(false)
 expect(entry.element.closest('[inert]')).toBeNull()
 expect(document.activeElement).toBe(entry.element)
 w.unmount()
})

it.each([
 ['-1','不能为负数'],
 ['1.234','最多保留两位小数'],
 ['','请填写'],
 ['1e2','有效金额'],
])('explains the invalid raw amount %j through the amount field',async(raw,reason)=>{
 const w=mount(CashCalibration,{props:{transport:{request:vi.fn().mockResolvedValue(response)}}})
 await flushPromises();await w.get('[data-account-amount]').setValue(raw)
 const amount=w.get<HTMLInputElement>('[data-account-amount]')
 expect(amount.element.value).toBe(raw)
 expect(amount.attributes('aria-invalid')).toBe('true')
 const errorId=amount.attributes('aria-describedby')
 expect(errorId).toBeTruthy();expect(w.get(`[id="${errorId}"]`).text()).toContain(reason)
 expect(w.get('[data-save-calibration]').attributes('disabled')).toBeDefined()
 await amount.setValue('0.01')
 expect(amount.attributes('aria-invalid')).toBe('false')
 w.unmount()
})

it('associates required payroll and invalid date errors with their fields',async()=>{
 const w=mount(CashCalibration,{props:{transport:{request:vi.fn().mockResolvedValue(response)}}})
 await flushPromises()
 const salary=w.get('[data-salary-status="arrived"]')
 expect(salary.attributes('aria-invalid')).toBe('true')
 expect(w.get(`[id="${salary.attributes('aria-describedby')}"]`).text()).toContain('请选择工资实际到账状态')
 const date=w.get<HTMLInputElement>('input[type="date"]')
 for(const [raw,reason] of [['','请选择'],['2026-10-31','不能早于'],['2026-11-10','不能晚于']]){
  await date.setValue(raw)
  expect(date.attributes('aria-invalid')).toBe('true')
  const descriptions=date.attributes('aria-describedby')?.split(' ').map(id=>w.get(`[id="${id}"]`).text()).join(' ')
  expect(descriptions).toContain(reason)
 }
 await date.setValue('2026-11-09');await salary.setValue(true)
 expect(date.attributes('aria-invalid')).toBe('false');expect(salary.attributes('aria-invalid')).toBe('false')
 expect(w.get('[data-save-calibration]').attributes('disabled')).toBeDefined()
 await w.get('form').trigger('submit')
 expect(w.get('[data-save-calibration]').attributes('disabled')).toBeUndefined()
 w.unmount()
})

it('keeps dismissal blocked while sending and dismisses a recoverable uncertain request from the backdrop',async()=>{
 const request=vi.fn().mockResolvedValue(response)
 const w=mount(CashCalibration,{attachTo:document.body,props:{transport:{request}}});await flushPromises()
 await w.get('[data-salary-status="not-arrived"]').setValue(true);await w.get('[data-account-amount]').setValue('222.22')
 let rejectPost!:(reason:unknown)=>void
 request.mockImplementationOnce(()=>new Promise((_resolve,reject)=>{rejectPost=reject}))
 await w.get('form').trigger('submit');await w.get('[data-save-calibration]').trigger('click')
 await w.get('[role="dialog"]').trigger('keydown',{key:'Escape'})
 await w.get('.calibration-backdrop').trigger('click')
 expect(w.emitted('close')).toBeUndefined()
 const original=request.mock.calls[1]?.[1]
 rejectPost(new Error('lost response'));await flushPromises()
 await w.get('[role="dialog"]').trigger('keydown',{key:'Escape'})
 expect(w.emitted('close')).toBeUndefined()
 await w.get('.calibration-backdrop').trigger('click')
 expect(w.emitted('close')).toHaveLength(1)
 expect(w.get<HTMLInputElement>('[data-account-amount]').element.value).toBe('222.22')
 request.mockResolvedValueOnce({schema_version:'cash-calibration-v1',data:{confirmation_id:'saved',as_of_date:'2026-11-09',salary_in_balance:false},data_generation:5})
 await w.get('form').trigger('submit');await w.get('[data-save-calibration]').trigger('click');await flushPromises()
 expect(request.mock.calls.at(-1)?.[1]).toEqual(original)
 await w.get('[role="dialog"]').trigger('keydown',{key:'Escape'})
 expect(w.emitted('close')).toHaveLength(2)
 w.unmount()
})

it('keeps a validated calibration receipt until an assessment captures its published generation',async()=>{
 const scope=effectScope(),capture=ref<{run_id:string;data_generation:number}|null>({run_id:'old-run',data_generation:4})
 const receipts=scope.run(()=>usePendingReceipts(()=>'cash',()=>capture.value))!
 const request=vi.fn().mockResolvedValue(response)
 const w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 await w.get('[data-salary-status="arrived"]').setValue(true)
 request.mockResolvedValueOnce({schema_version:'cash-calibration-v1',data:{confirmation_id:'cal-saved',as_of_date:'2026-11-09',salary_in_balance:true,generation:5},data_generation:5})
 await w.get('form').trigger('submit');await w.get('[data-save-calibration]').trigger('click');await flushPromises();w.unmount()
 expect(receipts.value).toEqual([{id:'cal-saved',module:'cash',period:'2026-11',as_of_date:'2026-11-09',published_generation:5,description:'余额校对'}])
 capture.value={run_id:'new-run',data_generation:5};await flushPromises()
 expect(receipts.value).toEqual([])
 scope.stop()
})
