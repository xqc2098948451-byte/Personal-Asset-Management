import { mount, flushPromises } from '@vue/test-utils'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import FinancialState from './FinancialState.vue'
import { ApiError, draftMemory, unresolvedMutations } from '../../api/client'
import type { ManualTransport } from '../manual/types'

beforeEach(()=>{draftMemory.clear();unresolvedMutations.clear()})

describe('personal financial assumptions', () => {
  it.each([[10001,'100.01'],['9007199254740993','90071992547409.93']] as const)('previews and saves exact debt principal %s',async(pennies,amount)=>{
    const request=vi.fn().mockResolvedValue({data:null,data_generation:2})
    const w=mount(FinancialState,{props:{transport:{request}}});await flushPromises()
    await w.findAll('button')[0]!.trigger('click')
    const field=(label:string)=>w.findAll('label').find(el=>el.text().startsWith(label))!.get('input')
    await field('名称').setValue('合同试算')
    await field('未偿本金').setValue(amount)
    await w.get('[data-installment-rule]').setValue('INTEREST_ONLY')
    expect(w.get('[data-test="save-finance"]').attributes('disabled')).toBeDefined()
    const date=field('首期应还日期').element.value
    const schedule={version:'MONTHLY_NOMINAL_HALF_UP_V1',rule:'INTEREST_ONLY',opening_principal_minor:pennies,
      annual_rate:'0',rows:[{date,principal_minor:pennies,interest_minor:0}]}
    request.mockResolvedValueOnce({data:schedule})
    await w.get('[data-installment-preview]').trigger('click');await flushPromises()
    expect(request.mock.calls.at(-1)).toMatchObject(['/api/v1/finance/installments/preview/',{body:{opening_principal_minor:pennies,first_due:date}}])
    expect(w.get('.installments table').text()).toContain(amount)
    await field('已核对全部负债').setValue(true)
    await w.get('[data-test="accept-finance"]').setValue(true)
    request.mockImplementationOnce(async(_url,options)=>({data:{id:'saved',content_hash:'h',base_generation:3,payload:options.body.payload},data_generation:3}))
    await w.get('[data-test="save-finance"]').trigger('click');await flushPromises()
    expect(request.mock.calls.at(-1)?.[1].body.payload.liabilities[0].schedule).toEqual(schedule)
    expect(w.text()).toContain('预测设置已保存')
    w.unmount()
  })
  it('rejects an incomplete local date without sending or locking the draft',async()=>{
    const request=vi.fn().mockResolvedValue({data:null,data_generation:2})
    const w=mount(FinancialState,{props:{transport:{request}}});await flushPromises()
    await w.findAll('input[type="date"]')[0]!.setValue('')
    await w.get('[data-test="accept-finance"]').setValue(true)
    await w.get('[data-test="save-finance"]').trigger('click');await flushPromises()
    expect(request).toHaveBeenCalledTimes(1)
    expect(w.get('fieldset').attributes('disabled')).toBeUndefined()
    expect(w.text()).toContain('请检查负债、期数、金额和日期')
    w.unmount()
  })
  it('accepts the server canonical debt order as the same saved intention',async()=>{
    const request=vi.fn().mockResolvedValue({data:null,data_generation:2})
    const w=mount(FinancialState,{props:{transport:{request}}});await flushPromises()
    const spy=vi.spyOn(crypto,'randomUUID').mockReturnValueOnce('ffffffff-ffff-4fff-8fff-ffffffffffff').mockReturnValueOnce('11111111-1111-4111-8111-111111111111')
    await w.findAll('button')[0]!.trigger('click');await w.findAll('button')[0]!.trigger('click')
    request.mockImplementationOnce(async(_url,options)=>({data:{id:'saved',content_hash:'hash',base_generation:3,
      payload:{...options.body.payload,liabilities:[...options.body.payload.liabilities].sort((a,b)=>a.id.localeCompare(b.id))}},data_generation:3}))
    await w.get('[data-test="accept-finance"]').setValue(true)
    await w.get('[data-test="save-finance"]').trigger('click');await flushPromises()
    expect(w.text()).toContain('预测设置已保存')
    spy.mockRestore();w.unmount()
  })
  it('preserves entered debts after an explicit stale-generation rejection',async()=>{
    const request=vi.fn().mockResolvedValue({data:null,data_generation:2})
    const w=mount(FinancialState,{props:{transport:{request}}});await flushPromises()
    await w.findAll('button')[0]!.trigger('click');await w.get('input[maxlength="80"]').setValue('保留草稿')
    request.mockRejectedValueOnce(new ApiError(409,'STALE_GENERATION'))
    await w.get('[data-test="accept-finance"]').setValue(true);await w.get('[data-test="save-finance"]').trigger('click');await flushPromises()
    expect(w.get('input[maxlength="80"]').element).toHaveProperty('value','保留草稿')
    expect(w.find('[data-test="rebase-finance"]').exists()).toBe(true)
    expect(w.get('[data-test="save-finance"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })
  it('keeps unknown distinct from explicitly debt free and never saves on read', async () => {
    const request=vi.fn().mockResolvedValue({ data:null,data_generation:2 })
    const wrapper=mount(FinancialState,{props:{transport:{request}}})
    await flushPromises()
    expect(wrapper.text()).toContain('尚未设置')
    expect(wrapper.find('[data-test="debts-confirmed"]').element).toHaveProperty('checked',false)
    expect(request.mock.calls.every(c=>c[1]===undefined)).toBe(true)
    wrapper.unmount()
  })
  it('retains an unresolved liability request across leaving and only retries its original body and key',async()=>{
    const submitted:Array<{body:unknown;key:string|undefined}>=[]
    const request:ManualTransport['request']=async (_url,options)=>{
      if(options?.method==='POST'){
        submitted.push({body:structuredClone(options.body),key:options.idempotencyKey})
        if(submitted.length===1)throw new Error('response lost')
        return {data:{id:'saved',payload:(options.body as {payload:unknown}).payload,content_hash:'hash',base_generation:3},data_generation:3} as never
      }
      return {data:null,data_generation:2} as never
    }
    const first=mount(FinancialState,{props:{transport:{request}}});await flushPromises()
    await first.get('[data-test="accept-finance"]').setValue(true)
    await first.get('[data-test="save-finance"]').trigger('click');await flushPromises()
    expect(first.find('[data-test="rebase-finance"]').exists()).toBe(false)
    expect(unresolvedMutations.size).toBe(1)
    first.unmount()
    const second=mount(FinancialState,{props:{transport:{request}}});await flushPromises()
    expect(second.get('fieldset').attributes('disabled')).toBeDefined()
    await second.get('[data-test="retry-finance"]').trigger('click');await flushPromises()
    expect(submitted).toHaveLength(2)
    expect(submitted[1]).toEqual(submitted[0])
    expect(unresolvedMutations.size).toBe(0)
    expect(second.text()).toContain('预测设置已保存')
    second.unmount()
  })
  it('does not create cash entries and requires a confirmation before saving assumptions',async()=>{
    const request=vi.fn().mockResolvedValue({data:null,data_generation:2})
    const wrapper=mount(FinancialState,{props:{transport:{request}}})
    await flushPromises()
    expect(wrapper.get('[data-test="save-finance"]').attributes('disabled')).toBeDefined()
    await wrapper.get('[data-test="accept-finance"]').setValue(true)
    request.mockImplementationOnce(async (_url,options)=>({data:{id:'synthetic',payload:options.body.payload,content_hash:'a',base_generation:3},data_generation:3}))
    await wrapper.get('[data-test="save-finance"]').trigger('click')
    await flushPromises()
    expect(request.mock.calls[1]?.[0]).toBe('/api/v1/finance/state/')
    expect(JSON.stringify(request.mock.calls)).not.toContain('cash/commands')
    expect(wrapper.text()).toContain('预测设置已保存')
    wrapper.unmount()
  })
  it('keeps concurrently saved income when rebasing an explicitly confirmed liability draft',async()=>{
    const payload={as_of:'2026-11-09',liabilities_confirmed:false,liabilities:[],include_cash:true,include_bonds:true,
      salary_minor:10000,salary_day:10,salary_in_balance:null,salary_balance_month:null,monthly_dca_minor:null,remaining_dca_minor:null,remaining_dca_month:'2026-11'}
    let reads=0,posts=0
    const submitted:unknown[]=[]
    const request:ManualTransport['request']=async(_url,options)=>{
      if(options?.method==='POST'){
        submitted.push(options.body);if(++posts===1)throw new ApiError(409,'STALE_FINANCIAL_REVISION')
        return {data:{id:'saved',payload:(options.body as {payload:unknown}).payload,content_hash:'h',base_generation:4},data_generation:4} as never
      }
      const later=++reads>1
      return {data:{id:later?'income-saved':'initial',payload:{...payload,salary_minor:later?20000:10000},content_hash:'h',base_generation:later?3:2},data_generation:later?3:2} as never
    }
    const wrapper=mount(FinancialState,{props:{transport:{request}}});await flushPromises()
    await wrapper.get('[data-test="debts-confirmed"]').setValue(true)
    await wrapper.get('[data-test="accept-finance"]').setValue(true)
    await wrapper.get('[data-test="save-finance"]').trigger('click');await flushPromises()
    await wrapper.get('[data-test="rebase-finance"]').trigger('click');await flushPromises()
    await wrapper.get('[data-test="accept-finance"]').setValue(true)
    await wrapper.get('[data-test="save-finance"]').trigger('click');await flushPromises()
    expect(submitted[1]).toMatchObject({payload:{salary_minor:20000,liabilities_confirmed:true},base_revision:'income-saved',base_generation:3})
    wrapper.unmount()
  })
})
