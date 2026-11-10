import { mount,flushPromises } from '@vue/test-utils'
import { defineComponent,effectScope,ref } from 'vue'
import { it,expect,vi,afterEach } from 'vitest'
import CashCalibration from './CashCalibration.vue'
import { api,draftMemory,unresolvedMutations } from '../../api/client'
import { usePendingReceipts } from '../read/pending-receipts'
afterEach(()=>{draftMemory.clear();unresolvedMutations.clear();api.state.sessionEpoch++;document.body.replaceChildren()})
const response={schema_version:'cash-calibration-context-v1',data_generation:4,data:{today:'2026-11-09',last_calibration_date:'2026-11-01',salary_day:15,salary_in_balance:null,salary_balance_month:null,cash_positions:[{position_id:'p',revision_id:'r',cash_kind:'INVESTMENT',storage_label:'合成账户',as_of_date:'2026-11-01',amount:{value:'100',unit:'CNY',scale:2}}]}}
it('requires explicit payroll status and retains date/account draft until an atomic save',async()=>{
 const request=vi.fn().mockResolvedValue(response)
 const w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 expect(w.get<HTMLInputElement>('input[type="date"]').element.value).toBe('2026-11-09')
 expect(w.get('[data-save-calibration]').attributes('disabled')).toBeDefined()
 expect(w.text()).toContain('预计发薪日前')
 await w.get('[data-salary-status="arrived"]').setValue(true)
 await w.get('[data-account-amount]').setValue('123.45')
 request.mockResolvedValueOnce({schema_version:'cash-calibration-v1',data:{confirmation_id:'saved',generation:5,balance_minor:12345,as_of_date:'2026-11-09',salary_in_balance:true},data_generation:5})
 await w.get('form').trigger('submit');await flushPromises()
 expect(request.mock.calls[1]?.[1].body).toMatchObject({as_of_date:'2026-11-09',salary_in_balance:true,base_generation:4,accounts:[{position_id:'p',revision_id:'r',amount:{value:'123.45',unit:'CNY',scale:2}}]})
 expect(w.emitted('saved')).toHaveLength(1)
 w.unmount()
})

it('retains an uncertain atomic request across unmount and retries its original generation',async()=>{
 const request=vi.fn().mockResolvedValue(response)
 let w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 await w.get('[data-salary-status="not-arrived"]').setValue(true);await w.get('[data-account-amount]').setValue('222.22')
 request.mockRejectedValueOnce(new Error('lost response'));await w.get('form').trigger('submit');await flushPromises()
 const first=request.mock.calls[1]?.[1];w.unmount()
 request.mockResolvedValueOnce({...response,data_generation:9})
 w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 expect(w.get<HTMLInputElement>('[data-account-amount]').element.value).toBe('222.22')
 request.mockResolvedValueOnce({schema_version:'cash-calibration-v1',data:{confirmation_id:'saved',as_of_date:'2026-11-09',salary_in_balance:false},data_generation:5})
 await w.get('form').trigger('submit');await flushPromises()
 expect(request.mock.calls.at(-1)?.[1]).toEqual(first)
 w.unmount()
})
import { ApiError } from '../../api/client'
it('rebases a rejected generation without replacing edited account amounts',async()=>{
 const request=vi.fn().mockResolvedValue(response)
 const w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 await w.get('[data-salary-status="arrived"]').setValue(true);await w.get('[data-account-amount]').setValue('321.09')
 request.mockRejectedValueOnce(new ApiError(409,'STALE_GENERATION'));await w.get('form').trigger('submit');await flushPromises()
 request.mockResolvedValueOnce({...response,data_generation:8,data:{...response.data,cash_positions:[{...response.data.cash_positions[0]!,revision_id:'r2'}]}})
 await w.get('[data-rebase-calibration]').trigger('click');await flushPromises()
 expect(w.get<HTMLInputElement>('[data-account-amount]').element.value).toBe('321.09')
 request.mockResolvedValueOnce({schema_version:'cash-calibration-v1',data:{confirmation_id:'saved',as_of_date:'2026-11-09',salary_in_balance:true},data_generation:9});await w.get('form').trigger('submit');await flushPromises()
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
 const close=w.get<HTMLButtonElement>('[data-close-calibration]')
 close.element.focus();await close.trigger('keydown',{key:'Tab',shiftKey:true})
 expect(document.activeElement).toBe(w.get('[data-account-amount]').element)
 await w.get('[data-account-amount]').trigger('keydown',{key:'Tab'})
 expect(document.activeElement).toBe(close.element)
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
 expect(w.get('[data-save-calibration]').attributes('disabled')).toBeUndefined()
 w.unmount()
})

it('keeps Escape and close blocked while sending or awaiting the original uncertain request',async()=>{
 const request=vi.fn().mockResolvedValue(response)
 const w=mount(CashCalibration,{attachTo:document.body,props:{transport:{request}}});await flushPromises()
 await w.get('[data-salary-status="not-arrived"]').setValue(true);await w.get('[data-account-amount]').setValue('222.22')
 let rejectPost!:(reason:unknown)=>void
 request.mockImplementationOnce(()=>new Promise((_resolve,reject)=>{rejectPost=reject}))
 await w.get('form').trigger('submit')
 await w.get('[role="dialog"]').trigger('keydown',{key:'Escape'})
 expect(w.emitted('close')).toBeUndefined();expect(w.get('[data-close-calibration]').attributes('disabled')).toBeDefined()
 const original=request.mock.calls[1]?.[1]
 rejectPost(new Error('lost response'));await flushPromises()
 await w.get('[role="dialog"]').trigger('keydown',{key:'Escape'})
 expect(w.emitted('close')).toBeUndefined();expect(w.get('[data-close-calibration]').attributes('disabled')).toBeDefined()
 expect(w.get<HTMLInputElement>('[data-account-amount]').element.value).toBe('222.22')
 request.mockResolvedValueOnce({schema_version:'cash-calibration-v1',data:{confirmation_id:'saved',as_of_date:'2026-11-09',salary_in_balance:false},data_generation:5})
 await w.get('form').trigger('submit');await flushPromises()
 expect(request.mock.calls.at(-1)?.[1]).toEqual(original)
 await w.get('[role="dialog"]').trigger('keydown',{key:'Escape'})
 expect(w.emitted('close')).toHaveLength(1)
 w.unmount()
})

it('keeps a validated calibration receipt until an assessment captures its published generation',async()=>{
 const scope=effectScope(),capture=ref<{run_id:string;data_generation:number}|null>({run_id:'old-run',data_generation:4})
 const receipts=scope.run(()=>usePendingReceipts(()=>'cash',()=>capture.value))!
 const request=vi.fn().mockResolvedValue(response)
 const w=mount(CashCalibration,{props:{transport:{request}}});await flushPromises()
 await w.get('[data-salary-status="arrived"]').setValue(true)
 request.mockResolvedValueOnce({schema_version:'cash-calibration-v1',data:{confirmation_id:'cal-saved',as_of_date:'2026-11-09',salary_in_balance:true,generation:5},data_generation:5})
 await w.get('form').trigger('submit');await flushPromises();w.unmount()
 expect(receipts.value).toEqual([{id:'cal-saved',module:'cash',period:'2026-11',as_of_date:'2026-11-09',published_generation:5,description:'余额校对'}])
 capture.value={run_id:'new-run',data_generation:5};await flushPromises()
 expect(receipts.value).toEqual([])
 scope.stop()
})
