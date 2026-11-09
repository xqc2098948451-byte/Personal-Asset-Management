import { mount,flushPromises } from '@vue/test-utils'
import { it,expect,vi,afterEach } from 'vitest'
import CashCalibration from './CashCalibration.vue'
import { draftMemory,unresolvedMutations } from '../../api/client'
afterEach(()=>{draftMemory.clear();unresolvedMutations.clear()})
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
