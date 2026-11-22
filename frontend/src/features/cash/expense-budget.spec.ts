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
  await w.findAll('button').find(b=>b.text()==='＋ 添加支出')!.trigger('click');await flushPromises()
  expect(w.findAll('input[maxlength]')).toHaveLength(1)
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

it('loads the current budget for editing and appends a new blank only when adding', async () => {
  const date='2026-11-19', original={id:'old',name:'合成旧项目',amount_minor:801,expense_event_ids:[],calibration_event_id:null,calibrated_paid_minor:0}
  const payload={...newState(date),expense_budget:{month:date.slice(0,7),items:[original]}}
  const request=vi.fn().mockResolvedValue({business_date:date,data_generation:3,data:{id:'baseline',payload},expense_evidence:[]})
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  await w.vm.edit();await flushPromises()
  expect(w.findAll('input[maxlength]').map(i=>(i.element as HTMLInputElement).value)).toEqual(['合成旧项目'])
  await w.findAll('button').find(b=>b.text()==='取消')!.trigger('click')
  await w.findAll('button').find(b=>b.text()==='＋ 添加支出')!.trigger('click');await flushPromises()
  expect(w.findAll('input[maxlength]').map(i=>(i.element as HTMLInputElement).value)).toEqual(['合成旧项目',''])
  expect(request.mock.calls.every(call=>call.length===1)).toBe(true)
  w.unmount()
})

it('starts with a fresh empty read on reopening and restores the add intent after a failed baseline',async()=>{
  const date='2026-11-19', current={data_generation:4,business_date:date,data:null,expense_evidence:[]}
  const request=vi.fn().mockResolvedValueOnce(current)
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  await w.get('button').trigger('click');await flushPromises()
  await w.get('input[maxlength]').setValue('已取消的草稿')
  await w.findAll('button').find(b=>b.text()==='取消')!.trigger('click')
  request.mockRejectedValueOnce(new Error('unavailable'))
  await w.get('button').trigger('click');await flushPromises()
  expect(w.find('input[maxlength]').exists()).toBe(false)
  expect(w.get('button[type=submit]').attributes('disabled')).toBeDefined()
  request.mockResolvedValueOnce(current)
  await w.findAll('button').find(b=>b.text()==='刷新基线')!.trigger('click');await flushPromises()
  expect(w.findAll('input[maxlength]').map(i=>(i.element as HTMLInputElement).value)).toEqual([''])
  w.unmount()
})
