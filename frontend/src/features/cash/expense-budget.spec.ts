import { mount,flushPromises } from '@vue/test-utils'
import { expect,it,vi } from 'vitest'
import { draftMemory,unresolvedMutations } from '../../api/client'
import { newState } from '../finance/contracts'
import ExpenseBudgetEditor from './ExpenseBudgetEditor.vue'

it('retains salary and retries the exact monthly budget including selected paid evidence',async()=>{
  draftMemory.clear();unresolvedMutations.clear()
  const date='2026-11-19',payload={...newState(date),salary_minor:12345}
  const request=vi.fn().mockResolvedValueOnce({data_generation:4,business_date:date,
    data:{id:'baseline',payload},expense_evidence:[{id:'expense-1',kind:'EXPENSE',date,label:'水费',amount_minor:500}]})
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  await w.get('button').trigger('click');await flushPromises()
  await w.findAll('button').find(b=>b.text()==='添加固定支出')!.trigger('click')
  await w.get('input[maxlength]').setValue('水费')
  await w.get('input[inputmode="decimal"]').setValue('8.27')
  await w.get('select[multiple]').setValue(['expense-1'])
  request.mockRejectedValueOnce(new Error('lost receipt'))
  await w.get('form').trigger('submit');await flushPromises()
  const submitted=request.mock.calls[1]![1]
  expect(submitted.body).toMatchObject({base_generation:4,base_revision:'baseline',payload:{salary_minor:12345,
    expense_budget:{month:'2026-11',items:[{name:'水费',amount_minor:827,expense_event_ids:['expense-1']}]}}})
  expect(w.text()).toContain('按原请求重试')
  request.mockResolvedValueOnce({data:{payload:submitted.body.payload},data_generation:5})
  await w.get('form').trigger('submit');await flushPromises()
  expect(request.mock.calls[2]![1]).toEqual(submitted)
  expect(w.text()).toContain('已保存当月预算')
  w.unmount()
})
