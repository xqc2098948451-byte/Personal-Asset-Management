import { mount,flushPromises } from '@vue/test-utils'
import { expect,it,vi } from 'vitest'
import { ApiError,draftMemory,unresolvedMutations } from '../../api/client'
import { newState } from '../finance/contracts'
import ExpenseBudgetEditor from './ExpenseBudgetEditor.vue'

const date='2026-11-19', month='2026-11'
type ExpenseItem={id:string;name:string;amount_minor:number;expense_event_ids:string[];calibration_event_id:string|null;calibrated_paid_minor:number}
const old: ExpenseItem={id:'old',name:'合成旧项目',amount_minor:801,expense_event_ids:['expense-1'],
  calibration_event_id:'check-1',calibrated_paid_minor:100}
const other={...old,id:'other',name:'合成其他项目',amount_minor:302,expense_event_ids:['expense-2'],
  calibration_event_id:null,calibrated_paid_minor:0}
const evidence=[{id:'expense-1',kind:'EXPENSE',date,label:'合成旧项目',amount_minor:50},
  {id:'expense-2',kind:'EXPENSE',date,label:'合成其他项目',amount_minor:20},
  {id:'check-1',kind:'BALANCE_CHECK',date,label:null,amount_minor:1000}]
const version=(items: ExpenseItem[], id='baseline', data_generation=3)=>({business_date:date,data_generation,
  data:{id,payload:{...newState(date),salary_minor:12345,expense_budget:{month,items}}},expense_evidence:evidence})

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
  await w.get('dialog').trigger('click', {clientX:-1})
  expect(w.find('dialog').exists()).toBe(false)
  await w.findAll('button').find(button=>button.text()==='继续核对固定支出保存结果')!.trigger('click')
  expect(request).toHaveBeenCalledTimes(2)
  request.mockResolvedValueOnce({data:{payload:submitted.body.payload},data_generation:5})
  await w.get('form').trigger('submit');await flushPromises()
  expect(request.mock.calls[2]![1]).toEqual(submitted)
  expect(w.text()).toContain('已保存当月预算')
  w.unmount()
})

it('edits only the selected project and keeps other items and paid evidence intact', async () => {
  const request=vi.fn().mockResolvedValueOnce(version([old,other]))
  const w=mount(ExpenseBudgetEditor,{attachTo:document.body,props:{transport:{request}}})
  await w.vm.edit(month, old);await flushPromises()
  expect(document.activeElement).toBe(w.get('input[inputmode="decimal"]').element)
  expect(w.findAll('input[maxlength]').map(i=>(i.element as HTMLInputElement).value)).toEqual(['合成旧项目'])
  await w.get('input[maxlength]').setValue('改名后的项目')
  await w.get('input[inputmode="decimal"]').setValue('9.01')
  request.mockImplementationOnce((_path, options) => Promise.resolve({ data: { payload: options.body.payload } }))
  await w.get('form').trigger('submit');await flushPromises()
  expect(request.mock.calls[1]![1].body.payload.expense_budget.items).toEqual([
    {...old,name:'改名后的项目',amount_minor:901,cadence:'MONTHLY',currency:'CNY',due_month:null,
      original_amount_minor:901,settled:false,paid_period:month},other,
  ])
  expect(w.emitted('saved')).toHaveLength(1)
  w.unmount()
})

it('shows only the new item when adding and preserves the existing items', async () => {
  const request=vi.fn().mockResolvedValueOnce(version([old,other]))
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  await w.get('button').trigger('click');await flushPromises()
  expect(w.findAll('input[maxlength]').map(i=>(i.element as HTMLInputElement).value)).toEqual([''])
  await w.get('input[maxlength]').setValue('新项目')
  await w.get('input[inputmode="decimal"]').setValue('7.00')
  request.mockImplementationOnce((_path, options) => Promise.resolve({ data: { payload: options.body.payload } }))
  await w.get('form').trigger('submit');await flushPromises()
  expect(request.mock.calls[1]![1].body.payload.expense_budget.items).toEqual([
    old,other,expect.objectContaining({name:'新项目',amount_minor:700,expense_event_ids:[]}),
  ])
  w.unmount()
})

it('only deletes the selected project after explicit confirmation', async () => {
  const request=vi.fn().mockResolvedValueOnce(version([old,other]))
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  await w.vm.edit(month, old);await flushPromises()
  await w.get('button.expense-remove').trigger('click')
  expect(w.findAll('input[maxlength]')).toHaveLength(0)
  expect(w.get('dialog').text()).toContain(old.name)
  expect(request.mock.calls).toEqual([['/api/v1/finance/state/']])
  await w.get('dialog').trigger('click', {clientX:-1})
  expect(w.find('dialog').exists()).toBe(false)
  expect(request).toHaveBeenCalledTimes(1)
  request.mockResolvedValueOnce(version([old,other]))
  await w.vm.edit(month, old);await flushPromises()
  await w.get('button.expense-remove').trigger('click')
  request.mockImplementationOnce((_path, options) => Promise.resolve({ data: { payload: options.body.payload } }))
  await w.get('form').trigger('submit');await flushPromises()
  expect(request.mock.calls[2]![1].body.payload.expense_budget.items).toEqual([other])
  w.unmount()
})

it('dismisses an incomplete expense draft and restores its fields before a valid backdrop save', async () => {
  const request=vi.fn().mockResolvedValue(version([old,other]))
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  await w.get('button').trigger('click');await flushPromises()
  await w.get('input[maxlength]').setValue('合成新项目')
  await w.get('dialog').trigger('click', {clientX:-1})
  expect(w.find('dialog').exists()).toBe(false)
  expect(request).toHaveBeenCalledTimes(1)
  await w.get('button').trigger('click');await flushPromises()
  expect(w.get<HTMLInputElement>('input[maxlength]').element.value).toBe('合成新项目')
  await w.get('input[inputmode="decimal"]').setValue('9.12')
  request.mockImplementationOnce((_path, options) => Promise.resolve({ data: { payload: options.body.payload } }))
  await w.get('dialog').trigger('click', {clientX:-1});await flushPromises()
  expect(w.find('dialog').exists()).toBe(false)
  expect(request.mock.calls[2]![1].body.payload.expense_budget.items).toEqual([
    old, other, expect.objectContaining({name:'合成新项目',amount_minor:912}),
  ])
  w.unmount()
})

it.each(['abc','9.123'])('dismisses an invalid expense amount %j on the first backdrop click without a write', async amount => {
  const request=vi.fn().mockResolvedValue(version([old,other]))
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  try {
    await w.get('button').trigger('click');await flushPromises()
    await w.get('input[maxlength]').setValue('合成未提交草稿')
    await w.get('input[inputmode="decimal"]').setValue(amount)
    await w.get('dialog').trigger('click', {clientX:-1})
    expect(w.find('dialog').exists()).toBe(false)
    expect(request).toHaveBeenCalledTimes(1)
    await w.get('button').trigger('click');await flushPromises()
    expect(w.get<HTMLInputElement>('input[inputmode="decimal"]').element.value).toBe(amount)
  } finally { w.unmount(); draftMemory.clear() }
})

it('restores a closed expense draft with a stale baseline without submitting it', async () => {
  const request=vi.fn().mockResolvedValueOnce(version([old,other]))
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  try {
    await w.vm.edit(month,old);await flushPromises()
    await w.get('input[maxlength]').setValue('合成未提交草稿')
    request.mockRejectedValueOnce(new ApiError(409,'STALE_FINANCIAL_REVISION'))
    await w.get('dialog').trigger('click', {clientX:-1});await flushPromises()
    expect(w.get('dialog').text()).toContain('版本已变更')
    await w.get('dialog').trigger('click', {clientX:-1})
    expect(w.find('dialog').exists()).toBe(false)
    request.mockResolvedValueOnce(version([old,other], 'new-baseline', 4))
    await w.vm.edit(month,old);await flushPromises()
    expect(w.get<HTMLInputElement>('input[maxlength]').element.value).toBe('合成未提交草稿')
    expect(w.get('button[type=submit]').attributes('disabled')).toBeDefined()
    await w.get('form').trigger('submit')
    expect(request).toHaveBeenCalledTimes(3)
  } finally { w.unmount(); draftMemory.clear() }
})

it.each([{ label: 'changed', items: [{...old,amount_minor:900}] }, { label: 'replaced', items: [{...old,id:'replacement'}] }])('refuses the $label listed identity', async ({ items }) => {
  const request=vi.fn().mockResolvedValueOnce(version(items))
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  await w.vm.edit(month, old);await flushPromises()
  expect(w.text()).toContain('该支出已变更')
  expect(w.get('button[type=submit]').attributes('disabled')).toBeDefined()
  await w.get('form').trigger('submit')
  expect(request.mock.calls).toEqual([['/api/v1/finance/state/']])
  w.unmount()
})

it('discards the conflicted draft and refreshes against the latest budget', async () => {
  const request=vi.fn().mockResolvedValueOnce(version([old,other]))
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  await w.vm.edit(month, old);await flushPromises()
  await w.get('input[maxlength]').setValue('过期草稿')
  request.mockRejectedValueOnce(new ApiError(409,'STALE_FINANCIAL_REVISION'))
  await w.get('form').trigger('submit');await flushPromises()
  expect(w.get('button[type=submit]').attributes('disabled')).toBeDefined()
  const updated={...other,amount_minor:500}
  request.mockResolvedValueOnce(version([old,updated], 'new-baseline', 4))
  await w.findAll('button').find(b=>b.text()==='刷新基线')!.trigger('click');await flushPromises()
  expect((w.get('input[maxlength]').element as HTMLInputElement).value).toBe(old.name)
  await w.get('input[maxlength]').setValue('新草稿')
  request.mockImplementationOnce((_path, options) => Promise.resolve({ data: { payload: options.body.payload } }))
  await w.get('form').trigger('submit');await flushPromises()
  expect(request.mock.calls[3]![1].body).toMatchObject({base_revision:'new-baseline',base_generation:4,payload:{
    expense_budget:{month,items:[{...old,name:'新草稿'},updated]},
  }})
  w.unmount()
})

it('does not retarget a conflicted deletion to a replacement with the same name and amount', async () => {
  const request=vi.fn().mockResolvedValueOnce(version([old,other]))
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  await w.vm.edit(month, old);await flushPromises()
  await w.get('button.expense-remove').trigger('click')
  request.mockRejectedValueOnce(new ApiError(409,'STALE_FINANCIAL_REVISION'))
  await w.get('form').trigger('submit');await flushPromises()
  request.mockResolvedValueOnce(version([{...old,id:'replacement'},other], 'new-baseline', 4))
  await w.findAll('button').find(b=>b.text()==='刷新基线')!.trigger('click');await flushPromises()
  expect(w.text()).toContain('该支出已变更')
  expect(w.get('button[type=submit]').attributes('disabled')).toBeDefined()
  await w.get('form').trigger('submit')
  expect(request.mock.calls).toHaveLength(3)
  await w.get('[data-expense-back]').trigger('click')
  await w.get('[data-expense-cancel]').trigger('click')
  expect(w.find('dialog').exists()).toBe(false)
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


it('targets the selected id when two rows share their name and amount', async () => {
  const twin={...old,id:'twin',expense_event_ids:[],calibration_event_id:null,calibrated_paid_minor:0}
  const request=vi.fn().mockResolvedValueOnce(version([old,twin]))
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  await w.vm.edit(month,twin);await flushPromises()
  await w.get('button.expense-remove').trigger('click')
  request.mockImplementationOnce((_path,options)=>Promise.resolve({data:{payload:options.body.payload}}))
  await w.get('form').trigger('submit');await flushPromises()
  expect(request.mock.calls[1]![1].body.payload.expense_budget.items).toEqual([old])
  w.unmount()
})

it('adds an annual USD expense with CFETS conversion and saves an actual CNY payment against its receipt', async () => {
  const fx_rate={pair:'USD/CNY',rate:'6.7075',as_of_date:'2026-11-18',published_at:null,stale:true}
  const request=vi.fn().mockResolvedValueOnce({...version([]),fx_rate})
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  try {
    await w.get('button').trigger('click');await flushPromises()
    await w.get('[data-expense-cadence]').setValue('ANNUAL')
    await w.get('input[maxlength]').setValue('年付美元订阅')
    await w.get('[data-expense-currency]').setValue('USD')
    await w.get('[data-expense-amount]').setValue('20.00')
    expect(w.text()).toContain('CFETS 约合人民币 ¥134.15')
    await w.get('form').trigger('submit')
    expect(request).toHaveBeenCalledTimes(1)
    await w.get('[data-expense-due-month]').setValue('11')
    expect(w.text()).toContain('2026 年付款状态 · 本月到期')
    await w.get('[data-expense-settled]').setValue(true)
    const calibration=w.findAll('details select').find(select=>select.find('option[value="check-1"]').exists())!
    await calibration.setValue('check-1')
    await w.get('[data-expense-paid]').setValue('150.25')
    expect(w.text()).toContain('2026 年付款状态 · 本年已付')
    expect(w.text()).not.toContain('同步更新为后续参考金额')
    request.mockImplementationOnce((_path,options)=>Promise.resolve({data:{payload:options.body.payload}}))
    await w.get('form').trigger('submit');await flushPromises()
    expect(request.mock.calls[1]![1].body.payload.expense_budget.items).toEqual([expect.objectContaining({
      cadence:'ANNUAL',currency:'USD',due_month:11,original_amount_minor:2000,amount_minor:13415,
      settled:true,paid_period:'2026',calibrated_paid_minor:15025,calibration_event_id:'check-1',
    })])
    expect(w.emitted('saved')).toHaveLength(1)
  } finally { w.unmount();draftMemory.clear();unresolvedMutations.clear() }
})

it('carries all rows into the current budget and clears only expired payment periods', async () => {
  const previous=version([old])
  previous.data.payload.expense_budget.month='2026-10'
  const annual={...other,id:'annual',cadence:'ANNUAL' as const,currency:'CNY' as const,original_amount_minor:302,due_month:10,
    settled:true,paid_period:'2026',calibrated_paid_minor:225,calibration_event_id:'check-october'}
  const request=vi.fn().mockResolvedValueOnce({...previous,data:{...previous.data,payload:{...previous.data.payload,
    expense_budget:{month:'2026-10',items:[old,annual,{...annual,id:'prior-year',paid_period:'2025'}]},
  }}})
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  try {
    await w.vm.edit(month,annual);await flushPromises()
    expect(w.get('[data-expense-paid]').element).toHaveProperty('value','2.25')
    expect(w.text()).toContain('已关联的早期余额校对')
    await w.get('[data-expense-paid]').setValue('3.50')
    await w.get('details input[type=checkbox]').setValue(true)
    await w.get('label.expense-check:last-child input').setValue(true)
    request.mockImplementationOnce((_path,options)=>Promise.resolve({data:{payload:options.body.payload}}))
    await w.get('form').trigger('submit');await flushPromises()
    expect(request.mock.calls[1]![1].body.payload.expense_budget).toMatchObject({month,items:[
      {id:'old',paid_period:null,calibrated_paid_minor:0,expense_event_ids:[],calibration_event_id:null,cadence:'MONTHLY'},
      {id:'annual',paid_period:'2026',settled:true,calibrated_paid_minor:350,amount_minor:350,original_amount_minor:350,
        expense_event_ids:annual.expense_event_ids,calibration_event_id:'check-october'},
      {id:'prior-year',paid_period:null,settled:false,calibrated_paid_minor:0,expense_event_ids:[],calibration_event_id:null,cadence:'ANNUAL'},
    ]})
  } finally { w.unmount();draftMemory.clear();unresolvedMutations.clear() }
})

it('shows missing FX and keeps an unpriced new USD item out of the write request', async () => {
  const request=vi.fn().mockResolvedValueOnce(version([]))
  const w=mount(ExpenseBudgetEditor,{props:{transport:{request}}})
  try {
    await w.get('button').trigger('click');await flushPromises()
    await w.get('input[maxlength]').setValue('美元订阅')
    await w.get('[data-expense-currency]').setValue('USD')
    await w.get('[data-expense-amount]').setValue('20.00')
    expect(w.text()).toContain('CFETS 美元中间价尚未采集')
    await w.get('form').trigger('submit')
    expect(w.text()).toContain('暂无法保存新设或变更的美元金额')
    expect(request).toHaveBeenCalledTimes(1)
  } finally { w.unmount();draftMemory.clear();unresolvedMutations.clear() }
})
