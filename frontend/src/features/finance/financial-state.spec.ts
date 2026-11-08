import { mount, flushPromises } from '@vue/test-utils'
import { describe, it, expect, vi } from 'vitest'
import FinancialState from './FinancialState.vue'
import { ApiError } from '../../api/client'

describe('personal financial assumptions', () => {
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
})
